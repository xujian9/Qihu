import os
from pathlib import Path


def root() -> Path:
    return Path(os.getenv("QIHU_RAG_DIR") or Path(__file__).resolve().parents[3] / "data" / "rag").resolve()


MODEL = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
