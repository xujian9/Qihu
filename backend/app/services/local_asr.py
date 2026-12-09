"""Offline Mandarin recognition for the isolated site's PCM WebSocket."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore

from starlette.concurrency import run_in_threadpool


class MandarinASR:
    languages = ("zh-CN",)
    mode = "local_model"

    def __init__(self, model_dir: Path):
        from vosk import KaldiRecognizer, Model, SetLogLevel

        SetLogLevel(-1)
        self.model = Model(str(model_dir))
        self.recognizer = KaldiRecognizer
        self.slots = BoundedSemaphore(2)

    @asynccontextmanager
    async def open(self, language: str):
        if language not in self.languages or not self.slots.acquire(blocking=False):
            raise OSError("Local Mandarin ASR unavailable")
        try:
            native = await run_in_threadpool(self.recognizer, self.model, 16000)
            yield MandarinStream(native)
        finally:
            self.slots.release()


class MandarinStream:
    def __init__(self, native):
        self.native = native
        self.endpoint_text = ""

    @staticmethod
    def text(result: str, field: str) -> str:
        # Vosk separates Mandarin tokens with spaces.
        return "".join(json.loads(result).get(field, "").split())

    def feed_chunk(self, pcm: bytes) -> str:
        if self.native.AcceptWaveform(pcm):
            self.endpoint_text = self.text(self.native.Result(), "text")
            return self.endpoint_text
        return self.text(self.native.PartialResult(), "partial")

    async def feed(self, pcm: bytes) -> str:
        return await run_in_threadpool(self.feed_chunk, pcm)

    async def finish(self) -> str:
        return self.endpoint_text or self.text(await run_in_threadpool(self.native.FinalResult), "text")
