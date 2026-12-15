"""Isolated local speech adapters: Windows SAPI TTS, Kokoro-ONNX, and Breeze-TTS 2 (Vulkan streaming)."""

import asyncio
import io
import json
import logging
import os
import subprocess
import wave
from base64 import b64decode
from pathlib import Path
from urllib.parse import urlsplit

import httpx

log = logging.getLogger("uvicorn.error")
MAX_PCM_BYTES = 6_000_000


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Wrap headerless mono signed 16-bit little-endian PCM in a standard RIFF WAV container."""
    if not pcm_bytes or len(pcm_bytes) % 2 != 0:
        raise ValueError("Invalid PCM16 audio buffer")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_bytes)
    return buf.getvalue()


class WindowsSpeech:
    def __init__(self, script: Path):
        self.script = script
        root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
        self.executable = root / "System32/WindowsPowerShell/v1.0/powershell.exe"
        self.slots = asyncio.Semaphore(2)

    def ready(self):
        return os.name == "nt" and self.script.is_file() and self.executable.is_file()

    async def synthesize(self, text: str, language: str, slow: bool) -> bytes:
        payload = json.dumps({"text": text, "language": language, "rate": -2 if slow else 0}, ensure_ascii=True)
        async with asyncio.timeout(12), self.slots:
            process = await asyncio.create_subprocess_exec(
                str(self.executable), "-NoProfile", "-NonInteractive", "-File", str(self.script),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                stdout, _ = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass
                    await process.wait()
            if process.returncode or not stdout or len(stdout) > 3_000_000:
                raise OSError("Local speech unavailable")
            return b64decode(stdout, validate=True)


class KokoroSpeech:
    """Optional local CPU Kokoro-ONNX v1.1-zh adapter with automatic fallback."""

    def __init__(
        self,
        origin: str = "http://127.0.0.1:8010",
        *,
        voice: str = "zf_001",
        voice_b: str | None = "zf_002",
        blend_ratio: float = 0.65,
        timeout_seconds: float = 12.0,
        fallback: WindowsSpeech | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.origin = origin.strip().rstrip("/")
        self.voice = voice.strip() or "zf_001"
        self.voice_b = voice_b.strip() if voice_b else None
        self.blend_ratio = blend_ratio
        self.timeout_seconds = timeout_seconds
        self.fallback = fallback
        self.transport = transport
        self.slots = asyncio.Semaphore(2)

    @property
    def configured(self) -> bool:
        try:
            parsed = urlsplit(self.origin)
        except ValueError:
            return False
        return bool(
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
            and parsed.port is not None
            and not (parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password)
        )

    def ready(self) -> bool:
        return self.configured or bool(self.fallback and self.fallback.ready())

    async def synthesize(self, text: str, language: str, slow: bool) -> bytes:
        if self.configured:
            payload = {
                "text": text,
                "voice": self.voice,
                "voice_b": self.voice_b,
                "blend_ratio": self.blend_ratio if self.voice_b else 1.0,
                "speed": 0.85 if slow else 0.95,
            }
            timeout = httpx.Timeout(self.timeout_seconds, connect=1.0)
            try:
                async with self.slots, httpx.AsyncClient(
                    timeout=timeout, follow_redirects=False, trust_env=False, transport=self.transport
                ) as client:
                    resp = await client.post(f"{self.origin}/api/tts/synthesize", json=payload)
                    resp.raise_for_status()
                    if len(resp.content) < 44 or len(resp.content) > MAX_PCM_BYTES:
                        raise ValueError("Invalid Kokoro WAV response size")
                    return resp.content
            except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
                log.warning("kokoro_tts unavailable, falling back to local speech: %s", type(exc).__name__)
        if self.fallback and self.fallback.ready():
            return await self.fallback.synthesize(text, language, slow)
        raise OSError("Local speech unavailable")


class BreezeSpeech:
    """Adapter for local Breeze-TTS 2 (breeze-server.exe) with true chunked streaming & fallback."""

    def __init__(
        self,
        origin: str = "http://127.0.0.1:8080",
        *,
        voice_id: str = "",
        instruction: str = "一位声音温暖、柔和、吐字清晰的年轻女性，亲切自然地陪伴长辈说话。",
        timeout_seconds: float = 25.0,
        fallback: WindowsSpeech | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.origin = origin.strip().rstrip("/")
        self.voice_id = voice_id.strip()
        self.instruction = instruction.strip()
        self.timeout_seconds = timeout_seconds
        self.fallback = fallback
        self.transport = transport
        self.slots = asyncio.Semaphore(1)

    @property
    def configured(self) -> bool:
        try:
            parsed = urlsplit(self.origin)
        except ValueError:
            return False
        return bool(
            parsed.scheme == "http"
            and parsed.hostname in {"127.0.0.1", "localhost"}
            and parsed.port is not None
            and not (parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password)
        )

    def ready(self) -> bool:
        return self.configured or bool(self.fallback and self.fallback.ready())

    def _build_form(self, text: str, slow: bool) -> dict[str, str]:
        form: dict[str, str] = {"text": text, "cfg_scale": "1", "seed": "42"}
        if self.voice_id:
            form["voice_id"] = self.voice_id
        else:
            direction = self.instruction or "Speak clearly and naturally."
            if slow:
                direction = f"{direction} 语速更慢、停顿更清晰。"
            form["instruction"] = direction
        return form

    async def synthesize_stream(self, text: str, language: str, slow: bool):
        """Yield WAV chunks as soon as Breeze-TTS 2 flushes ~1.0s of PCM, cutting first-audio wait."""
        if self.configured:
            form = self._build_form(text, slow)
            timeout = httpx.Timeout(self.timeout_seconds, connect=1.5)
            yielded_any = False
            try:
                async with self.slots, httpx.AsyncClient(
                    timeout=timeout, follow_redirects=False, trust_env=False, transport=self.transport
                ) as client:
                    for attempt in (1, 2):
                        async with client.stream("POST", f"{self.origin}/v1/audio/speech", data=form) as resp:
                            if resp.status_code == 409 and attempt == 1:
                                await asyncio.sleep(0.35)
                                continue
                            resp.raise_for_status()
                            sr_header = resp.headers.get("X-Sample-Rate", "24000")
                            sample_rate = int(sr_header) if sr_header.isdigit() else 24000
                            # First chunk ~1.0s (48 KB) for snappy start; next chunks ~2.0s for smooth flow
                            first_target = int(sample_rate * 2 * 1.0)
                            next_target = int(sample_rate * 2 * 2.0)
                            buf = bytearray()
                            total_bytes = 0
                            async for chunk in resp.aiter_bytes():
                                buf.extend(chunk)
                                total_bytes += len(chunk)
                                if total_bytes > MAX_PCM_BYTES:
                                    raise ValueError("Breeze-TTS audio stream exceeded safety limit")
                                target = first_target if not yielded_any else next_target
                                if len(buf) >= target:
                                    cut = len(buf) - (len(buf) % 2)
                                    if cut >= 320:
                                        yielded_any = True
                                        yield pcm16_to_wav(bytes(buf[:cut]), sample_rate=sample_rate)
                                        del buf[:cut]
                            rem = len(buf) - (len(buf) % 2)
                            if rem >= 320:
                                yielded_any = True
                                yield pcm16_to_wav(bytes(buf[:rem]), sample_rate=sample_rate)
                            if yielded_any:
                                return
                            raise ValueError("Breeze-TTS returned empty audio")
            except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
                if yielded_any:
                    raise OSError("Breeze-TTS stream interrupted") from exc
                log.warning("breeze_tts stream unavailable, falling back to local speech: %s", type(exc).__name__)
        if self.fallback and self.fallback.ready():
            yield await self.fallback.synthesize(text, language, slow)
            return
        raise OSError("Local speech unavailable")

    async def _call_breeze(self, text: str, slow: bool) -> bytes:
        form = self._build_form(text, slow)
        timeout = httpx.Timeout(self.timeout_seconds, connect=1.5)
        async with self.slots, httpx.AsyncClient(
            timeout=timeout, follow_redirects=False, trust_env=False, transport=self.transport
        ) as client:
            for attempt in (1, 2):
                async with client.stream("POST", f"{self.origin}/v1/audio/speech", data=form) as resp:
                    if resp.status_code == 409 and attempt == 1:
                        await asyncio.sleep(0.35)
                        continue
                    resp.raise_for_status()
                    sr_header = resp.headers.get("X-Sample-Rate", "24000")
                    sample_rate = int(sr_header) if sr_header.isdigit() else 24000
                    pcm = bytearray()
                    async for chunk in resp.aiter_bytes():
                        pcm.extend(chunk)
                        if len(pcm) > MAX_PCM_BYTES:
                            raise ValueError("Breeze-TTS audio stream exceeded safety limit")
                    if len(pcm) < 320:
                        raise ValueError("Breeze-TTS returned empty or truncated audio")
                    return pcm16_to_wav(bytes(pcm), sample_rate=sample_rate)
        raise OSError("Breeze-TTS server busy")

    async def synthesize(self, text: str, language: str, slow: bool) -> bytes:
        if self.configured:
            try:
                return await self._call_breeze(text, slow)
            except (httpx.HTTPError, OSError, ValueError, TimeoutError) as exc:
                log.warning("breeze_tts unavailable, falling back to local speech: %s", type(exc).__name__)
        if self.fallback and self.fallback.ready():
            return await self.fallback.synthesize(text, language, slow)
        raise OSError("Local speech unavailable")
