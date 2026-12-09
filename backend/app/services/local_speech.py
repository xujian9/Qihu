"""Isolated Windows speech adapter. One bounded synthesis process per text segment."""

import asyncio
import json
import os
import subprocess
from base64 import b64decode
from pathlib import Path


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
