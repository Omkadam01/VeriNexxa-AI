
"""Score actual findings against a separately authored expected-edit file."""
from collections import Counter
from pathlib import Path
import argparse
import json


from .demo import seed
from .engine import read_claims, validate
from .registry import Registry, write_json


def metrics(correct, false_positives, false_negatives):
    fp, fn = false_positives, false_negatives
    return {"true_positives": correct, "false_positives": fp, "false_negatives": fn,
            "precision": correct / (correct + fp) if correct + fp else None,
            "recall": correct / (correct + fn) if correct + fn else None,
            "f1": 2*correct / (2*correct+fp+fn) if 2*correct+fp+fn else None}


def score(claims: Path, labels: Path, registry: Registry) -> dict:
    raw = read_claims(claims)
    result = validate(raw, registry.pin())
    labeled = read_claims(labels)
    # Keep data-quality and unavailable cases in the line outcome check.
    adjudication = {"PTP", "MUE", "CUSTOM"}
    expected = Counter((i, rule) for i, cell in enumerate(labeled["findings"])
                       for rule in (cell or "").split("|") if rule.partition(":")[0] in adjudication)
    actual = Counter(result.findings.loc[result.findings["category"].isin(adjudication),["row", "rule_id"]]
                     .itertuples(index=False, name=None))
    status = result.lines["status"].tolist()
    identity = result.lines[["claim_id", "line_id"]].values.tolist() == labeled[["claim_id", "line_id"]].values.tolist()
    if not identity:
        raise ValueError("Claim and label identities or row order differ")
    actual_all = Counter(result.findings[["row", "rule_id"]].itertuples(index=False, name=None))
    expected_all = Counter((i, rule) for i, cell in enumerate(labeled["findings"])
                           for rule in (cell or "").split("|") if rule)
    matched, extra, missed = expected & actual, actual - expected, expected - actual
    by_category = {}
    for category in sorted(adjudication):
        counts = [sum(v for (_, rule), v in result.items() if rule.partition(":")[0] == category)
                  for result in (matched, extra, missed)]
        by_category[category] = metrics(*counts)
    return {"fixture": claims.name, "lines": len(raw), "eligible_rule_categories": sorted(adjudication),
            **metrics(sum(matched.values()), sum(extra.values()), sum(missed.values())),
            "by_category": by_category,
            "status_mismatches": sum(a != b for a, b in zip(status, labeled["status"], strict=True)),
            "all_finding_mismatches_including_diagnostics": sum((actual_all-expected_all).values()) +
                                                            sum((expected_all-actual_all).values()),
            "false_positive_details": [list(k) for k in (actual-expected).elements()],
            "false_negative_details": [list(k) for k in (expected-actual).elements()]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--claims", type=Path, default=Path("tests/expected_claims.csv"))
    ap.add_argument("--expected", type=Path, default=Path("tests/expected_edits.csv"))
    ap.add_argument("--output", type=Path, default=Path("evidence/accuracy.json"))
    args = ap.parse_args()
    value = score(args.claims, args.expected, seed(Registry()))
    write_json(args.output, value)
    print(json.dumps(value, indent=2))


if __name__ == "__main__":
    main()
