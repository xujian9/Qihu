import argparse
import json
from pathlib import Path

from app.rag.build import publish
from app.rag.corpora import CAREGIVING, COMMUNICATION, MEDICAL, SAFETY, SAFETY_TOPICS
from app.rag.evaluate_tagged import evaluate_topic_corpus
from app.rag.settings import root

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行安全照护开发题或独立留出题")
    parser.add_argument("--suite", choices=("dev", "holdout"), required=True)
    suite = parser.parse_args().suite
    base = root()
    fixtures = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / f"safety_{suite}.jsonl"
    libraries = (MEDICAL, CAREGIVING, COMMUNICATION, SAFETY)
    result = evaluate_topic_corpus(base, fixtures, suite, SAFETY, libraries, SAFETY_TOPICS, {"include_safety": True})
    publish(base / "eval" / f"safety_p24_{suite}.json", result)
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False))
