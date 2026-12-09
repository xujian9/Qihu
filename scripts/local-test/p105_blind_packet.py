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
    args = parser.parse_args()
    if args.packet.resolve() == args.private_key.resolve() or args.packet.exists() or args.private_key.exists():
        parser.error("Choose two fresh paths, with the key in a separate review-controller directory")
    rule, llm = (json.loads(path.read_bytes()) for path in (args.rule_raw, args.llm_raw))
    if rule["profile"] != "rule" or llm["profile"] == "rule" or rule["fixture_sha256"] != llm["fixture_sha256"]:
        parser.error("Expected rule and model runs of the same frozen input")
    if rule.get("source_sha256") != llm.get("source_sha256"):
        parser.error("Rule and model runs must use the same source snapshot")
    if not rule["inputs"] or rule["inputs"] != llm["inputs"] or set(rule["cases"]) != set(llm["cases"]):
        parser.error("Input or result mismatch")
    packet, key = [], {}
    for sample in rule["inputs"]:
        identity = sample["id"]
        versions = [(rule, rule["cases"][identity]), (llm, llm["cases"][identity])]
        if secrets.randbelow(2):
            versions.reverse()
        pair = []
        for label, (result, row) in zip(("甲", "乙"), versions, strict=True):
            sources = [{field: item.get(field) for field in ("id", "kind", "title", "locator", "source_url", "text")}
                       for item in row["evidence"]]
            pair.append({"label": label, "answer": row["answer"], "sources": sources})
            key[f"{identity}/{label}"] = result["profile"]
        packet.append({"id": identity, "input": sample["text"], "sequence": sample.get("sequence"), "pair": pair})
    with args.private_key.open("x", encoding="utf-8") as output:
        json.dump(key, output, ensure_ascii=False, indent=2)
    with args.packet.open("x", encoding="utf-8") as output:
        json.dump(packet, output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
