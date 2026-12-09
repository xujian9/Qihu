import argparse
import json

from app.rag.corpora import CAREGIVING, COMMUNICATION, MEDICAL
from app.rag.settings import root
from app.rag.topic_ingestion import build_topic_corpus


def build(base, *, inventory_only=False):
    return build_topic_corpus(
        base, COMMUNICATION, (MEDICAL, CAREGIVING), "p2.3-communication-v1", inventory_only=inventory_only
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="审核并增量发布认知障碍沟通资料")
    parser.add_argument("--inventory-only", action="store_true")
    print(json.dumps(build(root(), inventory_only=parser.parse_args().inventory_only), ensure_ascii=False))
