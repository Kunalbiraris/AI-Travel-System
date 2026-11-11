import json
import os
import re
import sys
import logging
import tempfile
from datetime import datetime
from crewai import Agent, Task, Crew, Process
from langchain_google_genai import ChatGoogleGenerativeAI
from dotenv import load_dotenv
import PyPDF2

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MEMORY_CAP = 50
MAX_RETRIES = 2


class DocumentProcessor:
    def __init__(self):
        self.memory_file = os.path.join(os.path.dirname(__file__), "memory.json")
        self.memory = self.load_memory()

        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash-lite",
            google_api_key=os.getenv("GOOGLE_API_KEY"),
            temperature=0.1,
            max_output_tokens=8192,
        )

        self.extraction_agent = self.create_extraction_agent()
        self.validation_agent = self.create_validation_agent()
        self.reflection_agent = self.create_reflection_agent()

    def load_memory(self):
        if os.path.exists(self.memory_file):
            with open(self.memory_file, 'r') as f:
                return json.load(f).get('learnings', [])
        return []

    def save_memory(self):
        tmp_fd, tmp_path = tempfile.mkstemp(
            dir=os.path.dirname(self.memory_file), suffix=".tmp"
        )
        try:
            with os.fdopen(tmp_fd, 'w') as f:
                json.dump({'learnings': self.memory}, f, indent=2)
            os.replace(tmp_path, self.memory_file)
        except Exception:
            os.unlink(tmp_path)
            raise

    def format_memory_for_context(self):
        if not self.memory:
            return "No previous learnings available."
        memory_text = "LEARNED PATTERNS:\n"
        for learning in self.memory[-3:]:
            memory_text += f"- {learning['correction']}\n"
        return memory_text

    def create_extraction_agent(self):
        return Agent(
            role='Paystub Data Extractor',
            goal='Extract structured key information from paystub documents with high accuracy',
            backstory='Expert at reading paystubs and learning from mistakes',
            llm=self.llm,
            verbose=True,
        )

    def create_validation_agent(self):
        return Agent(
            role='Data Validator',
            goal='Validate extracted data for errors',
            backstory='Meticulous validator who catches inconsistencies',
            llm=self.llm,
            verbose=True,
        )

    def create_reflection_agent(self):
        return Agent(
            role='Learning Analyst',
            goal='Analyze mistakes and update learning rules',
            backstory='Self-reflection expert who learns from errors',
            llm=self.llm,
            verbose=True,
        )

    def create_extraction_task(self, document_text, correction_hint=""):
        memory_context = self.format_memory_for_context()
        correction_note = f"\nCORRECTION NEEDED: {correction_hint}" if correction_hint else ""
        return Task(
            description=f"""Extract paystub data from this document:
{memory_context}{correction_note}

DOCUMENT:
{document_text}

Return ONLY valid JSON:
{{
    "employee_name": "string",
    "pay_period_start": "YYYY-MM-DD",
    "pay_period_end": "YYYY-MM-DD",
    "pay_date": "YYYY-MM-DD",
    "gross_pay": number,
    "net_pay": number,
    "total_deductions": number,
    "ytd_gross": number,
    "confidence": float between 0.0 and 1.0
}}

Look for explicit values like "Pay Date", "Gross Pay", "Net Pay".""",
            agent=self.extraction_agent,
            expected_output="Structured JSON with only the required fields"
        )

    def create_validation_task(self, extraction_task):
        return Task(
            description="""Validate the paystub data extracted by the previous task.

Check:
1. pay_date >= pay_period_start
2. pay_date >= pay_period_end
3. gross_pay >= net_pay
4. gross_pay = net_pay + total_deductions (within rounding tolerance of 0.02)
5. All dates are valid YYYY-MM-DD format
6. All numbers are positive
7. Employee name is not empty
8. All required fields present

Return JSON:
{
    "is_valid": true or false,
    "errors": [{"field": "name", "message": "error description"}]
}""",
            agent=self.validation_agent,
            context=[extraction_task],
            expected_output="JSON validation report"
        )

    def create_reflection_task(self, errors_summary):
        return Task(
            description=f"""Analyze these paystub extraction errors and produce a correction rule:

ERRORS: {errors_summary}

Return JSON:
{{
    "mistake_description": "what went wrong",
    "correction_rule": "specific rule to prevent this next time",
    "confidence": float between 0.0 and 1.0
}}""",
            agent=self.reflection_agent,
            expected_output="JSON learning analysis"
        )

    @staticmethod
    def _parse_json_result(result) -> dict:
        result_str = str(result).strip()
        match = re.search(r'```(?:json)?\s*([\s\S]*?)```', result_str)
        if match:
            result_str = match.group(1).strip()
        return json.loads(result_str)

    def extract_text_from_pdf(self, pdf_path):
        try:
            with open(pdf_path, 'rb') as file:
                reader = PyPDF2.PdfReader(file)
                text = ""
                for page in reader.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            return text
        except PyPDF2.errors.PdfReadError as e:
            raise ValueError(f"Could not read PDF: {e}") from e
        except Exception as e:
            raise ValueError(f"Failed to extract text from PDF: {e}") from e

    def process_document(self, pdf_path):
        logger.info("Processing: %s", pdf_path)

        if not os.path.exists(pdf_path):
            logger.error("File not found: %s", pdf_path)
            return None

        try:
            document_text = self.extract_text_from_pdf(pdf_path)
        except ValueError as e:
            logger.error("%s", e)
            return None

        logger.info("Extracted %d characters from PDF", len(document_text))

        extraction_data = None
        validation_data = None
        reflection_data = None
        correction_hint = ""

        for attempt in range(MAX_RETRIES + 1):
            logger.info("Extraction attempt %d", attempt + 1)

            extraction_task = self.create_extraction_task(document_text, correction_hint)
            validation_task = self.create_validation_task(extraction_task)

            crew = Crew(
                agents=[self.extraction_agent, self.validation_agent],
                tasks=[extraction_task, validation_task],
                process=Process.sequential,
                verbose=False,
            )
            crew.kickoff()

            try:
                extraction_data = self._parse_json_result(extraction_task.output)
            except Exception as e:
                logger.error("Failed to parse extraction result: %s", e)
                return None

            try:
                validation_data = self._parse_json_result(validation_task.output)
            except Exception as e:
                logger.error("Failed to parse validation result: %s", e)
                return {'extraction': extraction_data}

            if validation_data.get("is_valid") is not False:
                logger.info("Validation passed on attempt %d.", attempt + 1)
                break

            if attempt >= MAX_RETRIES:
                logger.warning("Max retries reached.")
                break

            logger.info("Validation failed — running self-reflection...")
            errors_summary = str(validation_data.get("errors", []))

            reflection_task = self.create_reflection_task(errors_summary)
            reflection_crew = Crew(
                agents=[self.reflection_agent],
                tasks=[reflection_task],
                process=Process.sequential,
                verbose=False,
            )
            reflection_crew.kickoff()

            try:
                reflection_data = self._parse_json_result(reflection_task.output)
            except Exception as e:
                logger.error("Reflection parsing failed: %s", e)
                break

            new_correction = reflection_data.get("correction_rule", "")
            already_known = any(
                m['correction'].strip().lower() == new_correction.strip().lower()
                for m in self.memory
            )

            if not already_known and new_correction:
                learning = {
                    "id": f"L{len(self.memory) + 1:03d}",
                    "timestamp": datetime.now().isoformat(),
                    "mistake": reflection_data.get("mistake_description", ""),
                    "correction": new_correction,
                    "confidence": reflection_data.get("confidence", 0.0),
                }
                self.memory.append(learning)
                if len(self.memory) > MEMORY_CAP:
                    self.memory = self.memory[-MEMORY_CAP:]
                self.save_memory()
                logger.info("Learned: %s", learning['correction'])
            else:
                logger.info("Correction already in memory.")

            correction_hint = new_correction

        return {
            "extraction":   extraction_data,
            "validation":   validation_data,
            "reflection":   reflection_data,
            "memory_count": len(self.memory),
            "attempts":     attempt + 1,
        }


def main():
    pdf_path = sys.argv[1] if len(sys.argv) > 1 else "file.pdf"
    processor = DocumentProcessor()
    result = processor.process_document(pdf_path)

    if result:
        print("\nFINAL RESULT:")
        print(f"    Confidence      : {result['extraction'].get('confidence', 0.0)}")
        print(f"    Valid           : {result['validation'].get('is_valid', False)}")
        print(f"    Attempts        : {result.get('attempts', 1)}")
        print(f"    Learned patterns: {result['memory_count']}")
        errors = result['validation'].get('errors')
        if errors:
            print(f"    Errors          : {len(errors)}")
        if processor.memory:
            print("    Recent Learnings:")
            for learning in processor.memory[-2:]:
                print(f"      - {learning['correction']}")


if __name__ == "__main__":
    main()