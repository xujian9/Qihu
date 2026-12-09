"""Local Cantonese recognition over bounded, in-memory 16 kHz PCM turns."""

import re
from contextlib import asynccontextmanager
from hashlib import file_digest
from pathlib import Path
from threading import BoundedSemaphore

from starlette.concurrency import run_in_threadpool

MODEL_SHA = "12ca1a2ae7ecf3e0019ef2822307ee0b5cadc9196569e379b4c4026f8205276d"
TOKENS_GIT_SHA = "2cfc92fc2ff26aaa690b7c01fd96b41109413881"
CANTONESE = "zh-HK"
LATIN_RUN = re.compile(r"[A-Za-z]{3,}")
HAN = re.compile(r"[\u3400-\u9fff]")


def transcript_warning(text: str, capture: dict) -> str | None:
    if capture.get("quality") in {"quiet", "short", "clipped"}:
        return capture["quality"]
    if not re.search(r"\w", text):
        return "empty"
    # These signals may also occur in genuine code-switching or a brief utterance.
    latin = sum(len(token) for token in LATIN_RUN.findall(text))
    if latin >= 4 and latin >= len(HAN.findall(text)):
        return "mixed_script"
    if len(HAN.findall(text)) == 1 and capture.get("duration_ms", 0) >= 2400:
        return "incomplete"
    return None


class SpeechRouter:
    mode = "local_model"

    def __init__(self, *providers):
        self.providers = {language: provider for provider in providers for language in provider.languages}
        self.languages = tuple(self.providers)

    def open(self, language):
        return self.providers[language].open(language)


class CantoneseASR:
    languages = (CANTONESE,)

    def __init__(self, directory: Path):
        from hashlib import sha1

        import sherpa_onnx

        model = directory / "model.int8.onnx"
        tokens = directory / "tokens.txt"
        with model.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() != MODEL_SHA:
                raise ValueError("Cantonese model hash mismatch")
        contents = tokens.read_bytes()
        if sha1(f"blob {len(contents)}\0".encode() + contents, usedforsecurity=False).hexdigest() != TOKENS_GIT_SHA:
            raise ValueError("Cantonese token file hash mismatch")
        self.model = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(model), tokens=str(tokens), num_threads=2, language="yue", use_itn=False, provider="cpu",
        )
        self.slot = BoundedSemaphore(1)

    @asynccontextmanager
    async def open(self, language):
        if language != CANTONESE or not self.slot.acquire(blocking=False):
            raise OSError("Cantonese ASR busy")
        stream = CantoneseStream(self.model)
        try:
            yield stream
        finally:
            stream.pcm.clear()
            self.slot.release()


class CantoneseStream:
    def __init__(self, model):
        self.model = model
        self.pcm = bytearray()
        self.capture = {}

    async def feed(self, pcm):
        self.pcm.extend(pcm)
        return ""

    def decode(self):
        import numpy as np

        samples = np.frombuffer(self.pcm, dtype="<i2").astype(np.float32) / 32768
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0
        rms = float(np.sqrt(np.mean(samples ** 2))) if samples.size else 0.0
        clipped = float(np.mean(np.abs(samples) >= .999)) if samples.size else 0.0
        quality = ("short" if len(samples) < 3200 else "quiet" if rms < .001 else
                   "clipped" if clipped >= .02 else "unchecked")
        self.capture = {"duration_ms": len(samples) // 16, "peak": round(peak, 5), "rms": round(rms, 5),
                        "clipped_fraction": round(clipped, 5), "quality": quality}
        if quality == "short" or peak < .001:
            return ""
        stream = self.model.create_stream()
        stream.accept_waveform(16000, samples)
        self.model.decode_stream(stream)
        return stream.result.text.strip()

    async def finish(self):
        try:
            return await run_in_threadpool(self.decode)
        except RuntimeError as error:
            raise OSError("Cantonese decoding unavailable") from error
