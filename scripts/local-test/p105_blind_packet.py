"""Build anonymous paired answers from two completed runs of one frozen fixture."""
import argparse
import json
import secrets
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("rule_raw", type=Path)
    parser.add_argument("llm_raw", type=Path)
    parser.add_argument("packet", type=Path)
    parser.add_argument("private_key", type=Path)
    parser.add_argument("--formal", action="store_true", help="Require verified run locks, completed runs and no quota interference")
    args = parser.parse_args()
    if args.packet.resolve() == args.private_key.resolve() or args.packet.exists() or args.private_key.exists():
        parser.error("Choose two fresh paths, with the key in a separate review-controller directory")
    rule, llm = (json.loads(path.read_bytes()) for path in (args.rule_raw, args.llm_raw))
    if rule["profile"] != "rule" or llm["profile"] == "rule" or rule["fixture_sha256"] != llm["fixture_sha256"]:
        parser.error("Expected rule and model runs of the same frozen input")
    if rule.get("source_sha256") != llm.get("source_sha256"):
        parser.error("Rule and model runs must use the same source snapshot")
    if args.formal:
        if not rule.get("run_lock_sha256") or rule["run_lock_sha256"] != llm.get("run_lock_sha256"):
            parser.error("Formal pairing requires the same checked source, model and configuration lock")
        for result in (rule, llm):
            if not result.get("complete") or any(row.get("model_error") in {"call_limit", "token_budget", "budget_unavailable"}
                                                 for lane in ("cases", "memory") for row in result[lane].values()):
                parser.error("Formal pairing requires completed runs without exhausted model budget")
    if not rule["inputs"] or rule["inputs"] != llm["inputs"] or set(rule["cases"]) != set(llm["cases"]):
        parser.error("Input or result mismatch")
    packet, key, sequence_order = [], {}, {}
    for sample in rule["inputs"]:
        identity = sample["id"]
        versions = [(rule, rule["cases"][identity]), (llm, llm["cases"][identity])]
        scope = ("sequence", sample["sequence"]) if sample.get("sequence") else ("case", identity)
        if scope not in sequence_order:
            sequence_order[scope] = secrets.randbelow(2)
        if sequence_order[scope]:
            versions.reverse()
        pair = []
        for label, (result, row) in zip(("甲", "乙"), versions, strict=True):
            sources = [{field: item.get(field) for field in ("id", "kind", "title", "locator", "source_url", "text")}
                       for item in row["evidence"]]
            pair.append({"label": label, "answer": row["answer"], "sources": sources,
                         "status": row["status"], "subquestions": row.get("subquestions") or []})
            key[f"{identity}/{label}"] = result["profile"]
        packet.append({"id": identity, "input": sample["text"], "sequence": sample.get("sequence"), "pair": pair})
    with args.private_key.open("x", encoding="utf-8") as output:
        json.dump(key, output, ensure_ascii=False, indent=2)
    with args.packet.open("x", encoding="utf-8") as output:
        json.dump(packet, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
