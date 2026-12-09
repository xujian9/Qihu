import argparse
import json
from pathlib import Path

from app.rag.build import publish
from app.rag.corpora import CAREGIVER_SUPPORT, LIBRARIES, NUTRITION_SLEEP, NUTRITION_SLEEP_TOPICS
from app.rag.evaluate_tagged import evaluate_topic_corpus
from app.rag.settings import root

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行营养与睡眠开发题或独立留出题")
    parser.add_argument("--suite", choices=("dev", "holdout", "development_regression", "validation"), required=True)
    suite = parser.parse_args().suite
    base = root()
    fixture_suite = "holdout" if suite == "development_regression" else suite
    fixtures = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / f"nutrition_sleep_{fixture_suite}.jsonl"
    libraries = tuple(name for name in LIBRARIES if name != CAREGIVER_SUPPORT)
    result = evaluate_topic_corpus(
        base, fixtures, suite, NUTRITION_SLEEP, libraries, NUTRITION_SLEEP_TOPICS, {"include_nutrition": True}
    )
    publish(base / "eval" / f"nutrition_sleep_p25_{suite}.json", result)
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False))
