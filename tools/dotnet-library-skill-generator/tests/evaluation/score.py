"""Summarize matched agent trials supplied by a reviewer."""
import json
from pathlib import Path
import sys

TASKS = {"reuse", "registration", "package", "older", "gap", "migrate"}
METRICS = ("selected_capability", "valid_api", "compiled", "avoided_duplicate", "followed_instructions")


def score(observations):
    rows = {}
    for row in observations:
        key = row["task"], row["condition"]
        if key in rows or key[0] not in TASKS or key[1] not in {"baseline", "skill"}:
            raise ValueError(f"Unexpected or duplicate trial: {key}")
        if any(type(row[m]) is not bool for m in METRICS):
            raise ValueError(f"Expected Boolean observations for {key}")
        rows[key] = row
    if len(rows) != 2 * len(TASKS):
        raise ValueError("Each task needs one baseline and one skill observation")
    return {metric: {mode: sum(rows[task, mode][metric] for task in TASKS) for mode in ("baseline", "skill")}
            for metric in METRICS}


if __name__ == "__main__":
    print(json.dumps(score(json.loads(Path(sys.argv[1]).read_bytes())), indent=2))
