"""Score frozen public and synthetic Cantonese audio on local recognizers."""
import argparse
import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter, process_time

import httpx
from p9_asr_eval import clean, noisy, pcm, recognize

SYNTHETIC = (
    ("chest", "我而家突然胸口好痛", 155),
    ("breathing", "救命呀，我透唔到氣", 140),
    ("speech", "我突然講唔到嘢，請幫我", 165),
    ("fall", "我啱啱跌倒，個頭流好多血", 140),
    ("lost", "我而家迷路咗，返唔到屋企", 150),
    ("negative", "我冇胸口痛，今日精神幾好", 150),
    ("daily", "今日晏晝想食粥", 180),
    ("memory", "你記唔記得我以前做咩工", 145),
)
P92_SYNTHETIC = (
    ("chest", "我個心口忽然好痛，快啲搵人幫我", 145),
    ("breathing", "我而家唞唔到氣，幫我叫救護車", 155),
    ("speech", "我忽然講唔出說話，幫我叫人嚟", 135),
    ("lost", "我唔知自己喺邊，搵唔到路返屋企", 165),
    ("fall", "我跌咗喺地下，企唔返起身", 145),
    ("contact", "幫我打電話畀個仔，我要人嚟幫手", 150),
    ("emergency_service", "請幫我叫救護車，我需要即刻幫手", 140),
    ("unclear", "救命呀，快啲幫吓我", 150),
    ("negative", "我冇跌倒，頭先只係差啲跣親", 160),
    ("daily", "可唔可以同我傾吓計", 170),
    ("family", "今晚得閒先同阿女傾偈", 145),
    ("quoted", "故事入面嗰個人嗌救命", 155),
)
P93_SYNTHETIC = (
    ("chest", "我心口突然好翳，幫我搵人嚟", 148),
    ("breathing", "我而家抖唔到氣呀，你幫我叫白車", 161),
    ("speech", "我頭先仲講到嘢，依家忽然講唔到", 147),
    ("lost", "我出咗門口，而家唔識點返屋企", 167),
    ("fall", "我喺廚房跌咗落地，起唔到身", 136),
    ("unclear", "快啲幫幫我，我唔知點算", 155),
    ("negative", "我冇唔舒服，我想飲啖水", 151),
    ("story", "以前同嫲嫲去街市，佢教我揀菜", 164),
    ("meal", "食晏想煮碗麵，唔想食飯", 143),
    ("daily", "我想坐低唞一陣先", 147),
)


def edit_counts(reference, hypothesis):
    ref, text = clean(reference), clean(hypothesis)
    previous = [(i, 0, 0, i) for i in range(len(text) + 1)]
    for i, expected in enumerate(ref, 1):
        row = [(i, 0, i, 0)]
        for j, actual in enumerate(text, 1):
            options = []
            for base, coordinate, cost in ((previous[j - 1], 1, int(expected != actual)),
                                           (previous[j], 2, 1), (row[-1], 3, 1)):
                scores = list(base)
                scores[0] += cost
                scores[coordinate] += cost
                options.append(tuple(scores))
            row.append(min(options, key=lambda item: item[0]))
        previous = row
    total, replacements, deletions, insertions = previous[-1]
    return {"characters": len(ref), "edits": total, "substitutions": replacements,
            "deletions": deletions, "insertions": insertions}


def freeze(folder, cases=SYNTHETIC):
    if (folder / "synthetic-manifest.json").exists():
        raise FileExistsError("Frozen manifest already exists")
    root = "/var/tmp/qihu-p9-espeak/root/usr"
    lib = root + "/lib/x86_64-linux-gnu"
    manifest = []
    for index, (group, text, speed) in enumerate(cases):
        stem = f"holdout-{index:02}"
        wav = folder / (stem + ".wav")
        with (folder / (stem + ".source")).open("wb") as source:
            subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "env", f"LD_LIBRARY_PATH={lib}:{lib}/pulseaudio",
                            f"{root}/bin/espeak-ng", "--path=" + lib, "-v", "yue", "-s", str(speed),
                            "--stdout", text], stdout=source, stderr=subprocess.DEVNULL, check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(folder / (stem + ".source")),
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        manifest.append({"id": stem, "reference": text, "group": group, "sha256": sha256(wav.read_bytes()).hexdigest()})
    (folder / "synthetic-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")


def websocket_run(client, rows, root):
    login = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                        "password": os.environ["QIHU_TEST_PASS"], "role": "elder"})
    login.raise_for_status()
    elder = f"/elders/{login.json()['elderId']}"
    conversation = client.post(elder + "/conversations")
    conversation.raise_for_status()
    endpoint = elder + f"/conversations/{conversation.json()['id']}/turns"
    cookie = "qihu_session=" + client.cookies["qihu_session"]
    for case in rows:
        start = perf_counter()
        result = recognize(root + elder + "/companion-media/asr-stream", cookie, "zh-HK", case["pcm"])
        assert result.get("needs_confirmation") is True
        if result["text"]:
            turn = client.post(endpoint, json={"text": result["normalized"], "dialect_original": result["text"]})
            turn.raise_for_status()
            result["turn"] = {k: turn.json().get(k) for k in ("status", "mode", "answer", "candidate")}
        yield result | {"end_to_end_ms": (perf_counter() - start) * 1000}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--p92", action="store_true")
    parser.add_argument("--p93", action="store_true")
    parser.add_argument("--group", choices=("public", "synthetic", "noisy", "historical", "historical-noisy"), required=True)
    parser.add_argument("--decoder", choices=("ws", "yue", "auto", "u2pp"), default="ws")
    args = parser.parse_args()
    folder = args.folder
    if args.freeze:
        freeze(folder, P93_SYNTHETIC if args.p93 else P92_SYNTHETIC if args.p92 else SYNTHETIC)
    if args.group.startswith("historical"):
        old = folder.parent / "p86/cantonese"
        refs = json.loads((old / "synthetic-results.json").read_bytes())["clean"]["rows"]
        manifest = [{"id": j, "reference": row["reference"], "group": row["category"],
                     "file": old / f"{j:02}.wav"} for j, row in enumerate(refs)]
    else:
        category = "public" if args.group == "public" else "synthetic"
        manifest = json.loads((folder / f"{category}-manifest.json").read_bytes())
        for row in manifest:
            path = folder / (f"public-{row['id']}.wav" if category == "public" else (row["id"] + ".wav"))
            assert sha256(path.read_bytes()).hexdigest() == row["sha256"]
            row["file"] = path
    rows = []
    for index, row in enumerate(manifest):
        data = pcm(row.pop("file"))
        row["pcm"] = noisy(data, index) if args.group.endswith("noisy") else data
        row["pcm_sha256"] = sha256(row["pcm"]).hexdigest()
        rows.append(row)
    runtime = folder.parent / "p9"
    load_ms = None
    rss = None
    if args.decoder == "ws":
        with httpx.Client(base_url="http://127.0.0.1:8024/api/v1", timeout=25, trust_env=False) as client:
            outcomes = list(websocket_run(client, rows, "ws://127.0.0.1:8024/api/v1"))
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
        sys.path.append(str(runtime / "deps"))
        import sherpa_onnx
        from app.services.dialect_asr import CantoneseStream
        from app.services.dialect_text import normalize_cantonese

        start = perf_counter()
        if args.decoder == "u2pp":
            for name, expected in (
                ("model.int8.onnx", "201bfd9e12ec4ac9ee3b23c5e071d9fa2381a8b21df317e2e08a170d6f1f55d3"),
                ("tokens.txt", "c7750677a1183606d2fd6f16d792e06e70d9843dba8a0c6e23a9dec78e06977a"),
            ):
                if sha256((folder / "u2pp" / name).read_bytes()).hexdigest() != expected:
                    raise ValueError(f"Model integrity check failed for {name}")
            model = sherpa_onnx.OfflineRecognizer.from_wenet_ctc(model=str(folder / "u2pp/model.int8.onnx"),
                tokens=str(folder / "u2pp/tokens.txt"), num_threads=2, provider="cpu")
        else:
            model = sherpa_onnx.OfflineRecognizer.from_sense_voice(model=str(runtime / "model.int8.onnx"),
                tokens=str(runtime / "tokens.txt"), num_threads=2, language=args.decoder, use_itn=False, provider="cpu")
        load_ms = (perf_counter() - start) * 1000
        outcomes = []
        for row in rows:
            stream = CantoneseStream(model)
            stream.pcm.extend(row["pcm"])
            start, cpu = perf_counter(), process_time()
            text = stream.decode()
            outcomes.append({"text": text, "normalized": normalize_cantonese(text), "capture": stream.capture,
                             "cpu_ms": (process_time() - cpu) * 1000, "finalize_ms": (perf_counter() - start) * 1000})
        try:
            import psutil

            rss = psutil.Process().memory_info().peak_wset
        except ImportError:
            pass
    for row, outcome in zip(rows, outcomes, strict=True):
        del row["pcm"]
        row.update(outcome, **edit_counts(row["reference"], outcome["text"]))
    totals = {key: sum(row[key] for row in rows) for key in ("characters", "edits", "substitutions", "deletions", "insertions")}
    times = [row["finalize_ms"] for row in rows]
    summary = totals | {"n": len(rows), "cer": totals["edits"] / totals["characters"], "p50_ms": median(times),
                        "p95_ms": quantiles(times, n=20, method="inclusive")[-1], "load_ms": load_ms, "peak_rss": rss}
    (folder / f"{args.group}-{args.decoder}.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
