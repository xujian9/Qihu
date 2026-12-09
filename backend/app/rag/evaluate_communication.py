import argparse
import json
from pathlib import Path

from app.rag.build import publish
from app.rag.corpora import CAREGIVING, COMM_TOPICS, COMMUNICATION, MEDICAL
from app.rag.evaluate_tagged import evaluate_topic_corpus
from app.rag.settings import root


def evaluate(base: Path, fixtures: Path, suite: str):
    return evaluate_topic_corpus(
        base,
        fixtures,
        suite,
        COMMUNICATION,
        (MEDICAL, CAREGIVING, COMMUNICATION),
        COMM_TOPICS,
        {"include_comm": True},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行沟通 RAG 开发题或独立留出题")
    parser.add_argument("--suite", choices=("dev", "holdout"), required=True)
    suite = parser.parse_args().suite
    base = root()
    fixtures = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / f"communication_{suite}.jsonl"
    result = evaluate(base, fixtures, suite)
    publish(base / "eval" / f"communication_p23_{suite}.json", result)
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False))
