"""Measure local ASR on licensed fixtures already present in the isolated runtime."""

import json
import os
import sys
import unicodedata
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter, process_time
from wave import open as open_wav

import httpx
import numpy as np
from websockets.sync.client import connect


def clean(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value).lower() if char.isalnum())


def edits(reference, text):
    prev = list(range(len(text) + 1))
    for index, expected in enumerate(reference, 1):
        row = [index]
        for column, actual in enumerate(text, 1):
            row.append(min(row[-1] + 1, prev[column] + 1, prev[column - 1] + (expected != actual)))
        prev = row
    return prev[-1]


def pcm(path):
    with open_wav(str(path), "rb") as source:
        assert (source.getnchannels(), source.getsampwidth(), source.getframerate()) == (1, 2, 16000)
        return source.readframes(source.getnframes())


def noisy(data, seed):
    rng = np.random.default_rng(seed)
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32)
    noise = rng.normal(0, np.sqrt(np.mean(samples ** 2)) / 10 ** (10 / 20), len(samples))
    return np.clip(samples + noise, -32768, 32767).astype("<i2").tobytes()


def recognize(ws_url, cookie, language, data):
    started = perf_counter()
    with connect(ws_url + "?language=" + language, origin="http://127.0.0.1:4324",
                 additional_headers={"Cookie": cookie}, proxy=None) as socket:
        assert json.loads(socket.recv(8))["type"] == "ready"
        for pos in range(0, len(data), 6400):
            socket.send(data[pos:pos + 6400])
        socket.send("end")
        while True:
            row = json.loads(socket.recv(15))
            if row["type"] == "final":
                return row | {"socket_ms": round((perf_counter() - started) * 1000, 2)}


def summarize(rows):
    elapsed = [row["socket_ms"] for row in rows]
    characters = sum(row["characters"] for row in rows)
    return {"n": len(rows), "cer": sum(row["edits"] for row in rows) / characters, "reference_chars": characters,
            "socket_p50_ms": median(elapsed), "socket_p95_ms": quantiles(elapsed, n=20, method="inclusive")[-1]
            if len(rows) > 1 else elapsed[0]}


def main():
    runtime = Path(sys.argv[1])
    fixtures = json.loads((runtime / "p9/cantonese_daily-rows.json").read_bytes())["rows"]
    with httpx.Client(base_url="http://127.0.0.1:8024/api/v1", timeout=15, trust_env=False) as client:
        login = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
            "password": os.environ["QIHU_TEST_PASS"], "role": "elder"})
        login.raise_for_status()
        endpoint = f"/elders/{login.json()['elderId']}"
        cookie = "qihu_session=" + client.cookies.get("qihu_session")
        ws = "ws://127.0.0.1:8024/api/v1" + endpoint + "/companion-media/asr-stream"
        assert set(client.get(endpoint + "/companion-media").json()["asr_languages"]) >= {"zh-HK", "zh-CN"}
        rows = []
        for fixture in fixtures:
            index = fixture["row_idx"]
            ref = fixture["row"]["sentence"]
            data = pcm(runtime / f"p9/daily-{index}.wav")
            outcome = recognize(ws, cookie, "zh-HK", data)
            assert outcome.get("needs_confirmation")
            rows.append(outcome | {"id": index, "reference": ref, "audio_seconds": len(data) / 32000,
                                   "characters": len(clean(ref)), "edits": edits(clean(ref), clean(outcome["text"]))})
        baseline = recognize(ws, cookie, "zh-CN", pcm(runtime / "p73/mandarin.wav"))
        ref = "我今天很开心"
        baseline |= {"reference": ref, "edits": edits(clean(ref), clean(baseline["text"])), "characters": len(clean(ref))}

    # Run the noise comparison directly on the same Provider to exclude transport and rate limiting.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    sys.path.append(str(runtime / "p9/deps"))
    from app.services.dialect_asr import CantoneseASR, CantoneseStream

    start = perf_counter()
    provider = CantoneseASR(runtime / "p9")
    loading_ms = (perf_counter() - start) * 1000
    noise_rows = []
    for item in rows:
        stream = CantoneseStream(provider.model)
        stream.pcm.extend(noisy(pcm(runtime / f"p9/daily-{item['id']}.wav"), item["id"]))
        start, processor = perf_counter(), process_time()
        text = stream.decode()
        noise_rows.append({"id": item["id"], "text": text, "characters": item["characters"],
                           "edits": edits(clean(item["reference"]), clean(text)),
                           "decode_ms": (perf_counter() - start) * 1000, "cpu_ms": (process_time() - processor) * 1000})
    report = {"rows": rows, "summary": summarize(rows), "noise_rows": noise_rows, "mandarin": baseline,
              "noise_cer": sum(row["edits"] for row in noise_rows) / sum(row["characters"] for row in noise_rows),
              "model_load_ms": loading_ms, "gpu": "CPU provider only"}
    (runtime / "p9/asr-evaluation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if not key.endswith("rows")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
