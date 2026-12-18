def calculate_metrics(results):
    total = len(results)
    correct = 0
    true_positives = 0
    false_positives = 0
    false_negatives = 0
    true_negatives = 0

    for result in results:
        expected = result["expected"]
        actual = result["actual"]

        if expected == actual:
            correct += 1

        if expected == "INVALID" and actual == "INVALID":
            true_positives += 1
        elif expected == "VALID" and actual == "INVALID":
            false_positives += 1
        elif expected == "INVALID" and actual == "VALID":
            false_negatives += 1
        elif expected == "VALID" and actual == "VALID":
            true_negatives += 1

    accuracy = 0
    if total:
        accuracy = round(correct / total * 100, 1)

    precision = 0
    if true_positives + false_positives:
        precision = round(true_positives / (true_positives + false_positives) * 100, 1)

    recall = 0
    if true_positives + false_negatives:
        recall = round(true_positives / (true_positives + false_negatives) * 100, 1)

    f1 = 0
    if precision + recall:
        f1 = round(2 * precision * recall / (precision + recall), 1)

    return {
        "total": total,
        "correct": correct,
        "accuracy": accuracy,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tp": true_positives,
        "fp": false_positives,
        "fn": false_negatives,
        "tn": true_negatives,
    }
