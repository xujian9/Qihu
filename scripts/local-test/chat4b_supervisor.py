"""Keep the local chat worker available without replaying requests."""

import ctypes as ct
import logging
import os
import subprocess
from pathlib import Path
from sys import argv
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from p54_windows_job import own_worker

log = logging.getLogger(__name__)


def available_memory():
    status = (ct.c_uint64 * 8)()
    status[0] = ct.sizeof(status)
    if not ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status)):
        raise ct.WinError()
    return status[2]


def run(command):
    secret = os.environ.pop("QIHU_LOCAL_CHAT_KEY")
    delay = 1
    while True:
        if available_memory() < 6 * 2**30:
            log.warning("local_4b restart waiting for physical memory")
            sleep(10)
            continue
        started = monotonic()
        with TemporaryDirectory(prefix="qihu-chat-worker-") as directory:
            key = Path(directory) / "key"
            key.write_text(secret + "\n", encoding="ascii")
            worker = subprocess.Popen([*command, "--api-key-file", str(key)], creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                release = own_worker(worker)
            except OSError:
                worker.terminate()
                worker.wait()
                raise
            try:
                log.info("local_4b started pid=%s", worker.pid)
                code = worker.wait()
            finally:
                release()
        delay = 1 if monotonic() - started >= 60 else min(15, delay * 2)
        log.warning("local_4b exited code=%s; restart in %ss", code, delay)
        sleep(delay)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run(argv[1:])
