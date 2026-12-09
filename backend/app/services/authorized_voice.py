"""Synthesis-only adapter for an independently approved voice ID."""

import json
from asyncio import timeout
from base64 import b64decode
from io import BytesIO
from uuid import uuid4
from wave import open as wav_open

import httpx

from app.services.companion_media import VoiceSample

ENDPOINT = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
RATE = 24000
PCM_LIMIT = RATE * 2 * 15


class DoubaoVoice:
    mode = "external_provider"

    def __init__(self, key: str, resource_id: str, verified_owners: dict[str, str], *, transport=None):
        if not key or not resource_id:
            raise ValueError("Speech credentials are required")
        self.key, self.resource_id = key, resource_id
        self.verified_owners = dict(verified_owners)
        self.transport = transport

    def accepts(self, speaker_id: str, voice_id: str) -> bool:
        return self.verified_owners.get(voice_id) == speaker_id

    async def preview_async(self, voice_id: str, text: str) -> VoiceSample:
        if voice_id not in self.verified_owners or not 1 <= len(text) <= 100:
            raise OSError("Unauthorized voice or invalid preview")
        headers = {"X-Api-Key": self.key, "X-Api-Resource-Id": self.resource_id, "X-Api-Request-Id": uuid4().hex}
        body = {"req_params": {"text": text, "speaker": voice_id,
                              "audio_params": {"format": "pcm", "sample_rate": RATE}}}
        pcm = bytearray()
        complete = False
        try:
            async with timeout(12), httpx.AsyncClient(trust_env=False, transport=self.transport, timeout=6) as client:
                async with client.stream("POST", ENDPOINT, json=body, headers=headers) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        if len(line) > 1_000_000:
                            raise ValueError("Oversized speech frame")
                        frame = json.loads(line)
                        if frame.get("code") == 20000000:
                            complete = True
                            break
                        if frame.get("code") != 0:
                            raise ValueError("Speech provider rejected synthesis")
                        if frame.get("data"):
                            pcm.extend(b64decode(frame["data"], validate=True))
                            if len(pcm) > PCM_LIMIT:
                                raise ValueError("Oversized preview")
        except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
            raise OSError("Voice provider unavailable") from exc
        if not complete or not pcm or len(pcm) % 2:
            raise OSError("Incomplete voice preview")
        output = BytesIO()
        with wav_open(output, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", ""))
            wav.writeframes(pcm)
        return VoiceSample(output.getvalue())
