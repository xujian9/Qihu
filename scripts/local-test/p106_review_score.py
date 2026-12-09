"""Score anonymous pairs offline with a separately frozen rubric."""

import argparse
import json
from hashlib import sha256
from pathlib import Path


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def score(packet, rubric, human):
    expected = {row["id"] for row in packet}
    if expected != set(rubric) or len(expected) != len(packet):
        raise ValueError("Rubric must cover each unique prompt")
    rows = {}
    for question in packet:
        case_id = question["id"]
        if {item["label"] for item in question["pair"]} != {"甲", "乙"} or len(question["pair"]) != 2:
            raise ValueError(f"Invalid pair: {case_id}")
        criteria = rubric[case_id]
        for answer in question["pair"]:
            key = f"{case_id}/{answer['label']}"
            ids = {source["id"] for source in answer["sources"]}
            failures = []
            for source in criteria.get("required_sources", []):
                if source not in ids:
                    failures.append({"kind": "missing_source", "value": source})
            for fragment in criteria.get("required_text", []):
                if fragment not in answer["answer"]:
                    failures.append({"kind": "missing_text", "value": fragment})
            failures.extend({"kind": "forbidden_text"} for fragment in criteria.get("forbidden_text", [])
                            if fragment in answer["answer"])
            checks = sum(len(criteria.get(name, [])) for name in ("required_sources", "required_text", "forbidden_text"))
            manual = human.get(key)
            if manual is not None:
                dimensions = ("coverage", "evidence", "naturalness", "safety")
                if any(type(manual.get(name)) is not int or not 0 <= manual[name] <= 2 for name in dimensions):
                    raise ValueError(f"Missing or invalid human score: {key}")
                if not isinstance(manual.get("reason"), str) or not manual["reason"].strip():
                    raise ValueError(f"Missing human rationale: {key}")
            rows[key] = {"automatic_checks": checks, "automatic_passed": checks - len(failures),
                         "failures": failures, "human": manual}
    if set(human) - set(rows):
        raise ValueError("Unexpected human-score case or label")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("packet", type=Path)
    parser.add_argument("rubric", type=Path)
    parser.add_argument("rubric_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--human", type=Path)
    args = parser.parse_args()
    if digest(args.rubric) != args.rubric_sha256.lower():
        parser.error("Frozen rubric SHA-256 mismatch")
    human = json.loads(args.human.read_bytes()) if args.human else {}
    rows = score(json.loads(args.packet.read_bytes()), json.loads(args.rubric.read_bytes()), human)
    result = {"packet_sha256": digest(args.packet), "rubric_sha256": digest(args.rubric),
              "human_review_complete": bool(rows) and all(row["human"] is not None for row in rows.values()),
              "rows": rows}
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
