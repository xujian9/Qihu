import hashlib
from pathlib import Path
from typing import Protocol

import numpy as np

from app.rag.settings import MODEL, REVISION

MODEL_FILE = "onnx/model_quantized.onnx"
WEIGHT_HASH = "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193"


class Embedder(Protocol):
    def encode(self, texts: list[str], *, queries: bool = False) -> np.ndarray: ...


def download_model(path: Path):
    from huggingface_hub import hf_hub_download

    for file in ("tokenizer.json", MODEL_FILE):
        hf_hub_download(MODEL, file, revision=REVISION, local_dir=path)


class E5:
    def __init__(self, path: Path):
        from onnxruntime import InferenceSession, SessionOptions
        from tokenizers import Tokenizer

        weights = path / MODEL_FILE
        with weights.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHT_HASH:
                raise ValueError("Embedding 权重校验失败")
        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        options = SessionOptions()
        options.intra_op_num_threads = 3
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = InferenceSession(str(weights), sess_options=options, providers=["CPUExecutionProvider"])
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: list[str], *, queries: bool = False) -> np.ndarray:
        prefix = "query: " if queries else "passage: "
        batch = self.tokenizer.encode_batch([prefix + text for text in texts])
        tokens = np.asarray([item.ids for item in batch], dtype=np.int64)
        mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
        features = {"input_ids": tokens, "attention_mask": mask, "token_type_ids": np.zeros_like(tokens)}
        hidden = self.session.run(None, {key: features[key] for key in self.inputs})[0]
        pooled = (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
        return (pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)).astype(np.float32)
