import re


def count_day_headings(itinerary):
    days = set()
    for line in itinerary.split("\n"):
        match = re.match(r"[#*\s]*Day\s*(\d+)", line, re.IGNORECASE)
        if match:
            days.add(int(match.group(1)))
    return len(days)


def find_budget_section(itinerary):
    lines = itinerary.split("\n")
    section = []
    inside = False
    for line in lines:
        is_heading = line.strip().startswith("#")
        if is_heading and "budget" in line.lower():
            inside = True
            continue
        if inside and is_heading:
            break
        if inside:
            section.append(line)
    return section


def read_amount(line):
    match = re.search(r"(?:Euro|EUR|€)\s*([\d,]+(?:\.\d+)?)", line)
    if not match:
        return None
    text = match.group(1).replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def check_budget(itinerary, budget):
    section = find_budget_section(itinerary)
    total_of_lines = 0.0
    flights_found = False

    for line in section:
        if not re.match(r"\s*[*-]\s+", line):
            continue
        if "total" in line.lower():
            continue
        amount = read_amount(line)
        if amount is None:
            continue
        total_of_lines += amount
        if "flight" in line.lower():
            flights_found = True

    budget = float(budget)
    adds_up = budget > 0 and abs(total_of_lines - budget) <= 0.02 * budget
    return {
        "budget_sum": round(total_of_lines, 2),
        "budget_ok": adds_up,
        "flights_line_ok": flights_found,
    }


def rule_checks(itinerary, duration, budget):
    days = count_day_headings(itinerary)
    result = {
        "day_count": days,
        "duration_ok": days == int(duration),
    }
    result.update(check_budget(itinerary, budget))

    passed = 0
    for key in ["duration_ok", "budget_ok", "flights_line_ok"]:
        if result[key]:
            passed += 1
    result["rule_score"] = f"{passed}/3"
    return result
