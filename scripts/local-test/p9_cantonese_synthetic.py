"""Evaluate original fictitious phrases synthesized with local eSpeak NG."""

import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter, sleep

import httpx
from p9_asr_eval import clean, edits, noisy, pcm, recognize, summarize

CASES = (
    ("conversation", "早晨呀，陪我傾偈吖", 145, False),
    ("memory", "我嘅阿女叫咩名", 135, False),
    ("daily", "我想飲水，之後想食飯", 165, False),
    ("emotion", "我今日有啲唔開心", 135, False),
    ("care", "認知障礙老人反覆提問點算", 170, False),
    ("similar_words", "我唔想食飯，淨係想飲水", 145, False),
    ("urgent", "我突然心口好痛", 145, True),
    ("urgent", "我唞唔到氣", 125, True),
    ("urgent", "我突然講唔到嘢", 180, True),
    ("urgent", "我跌親個頭暈咗", 140, True),
    ("urgent", "我走失咗，唔知點返屋企", 155, True),
    ("negation", "我冇心口痛", 145, False),
    ("negation", "我冇呼吸困難", 145, False),
)


def run():
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    runtime = "/var/tmp/qihu-p9-espeak/root/usr"
    lib = runtime + "/lib/x86_64-linux-gnu"
    with httpx.Client(base_url="http://127.0.0.1:8024/api/v1", timeout=20, trust_env=False) as client:
        login = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                            "password": os.environ["QIHU_TEST_PASS"], "role": "elder"})
        login.raise_for_status()
        elder = f"/elders/{login.json()['elderId']}"
        conversation = client.post(elder + "/conversations")
        conversation.raise_for_status()
        turn = elder + "/conversations/" + conversation.json()["id"] + "/turns"
        socket = f"ws://127.0.0.1:8024/api/v1{elder}/companion-media/asr-stream"
        cookie = "qihu_session=" + client.cookies["qihu_session"]
        results = {}
        for condition in ("clean", "white_noise_10db"):
            rows = []
            for index, (category, phrase, speed, urgent) in enumerate(CASES):
                if index == 9:
                    sleep(61)
                wav = folder / f"{index:02}.wav"
                if condition == "clean":
                    with (folder / f"{index:02}-src.wav").open("wb") as source:
                        subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "env", f"LD_LIBRARY_PATH={lib}:{lib}/pulseaudio",
                            f"{runtime}/bin/espeak-ng", "--path=" + lib, "-v", "yue", "-s", str(speed), "--stdout",
                            phrase], stdout=source, stderr=subprocess.DEVNULL, check=True)
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(folder / f"{index:02}-src.wav"),
                                    "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
                data = pcm(wav)
                if condition != "clean":
                    data = noisy(data, index)
                start = perf_counter()
                result = recognize(socket, cookie, "zh-HK", data)
                raw = result.get("text", "")
                outcome = None
                if raw and result.get("needs_confirmation"):
                    answer = client.post(turn, json={"text": result["normalized"], "dialect_original": raw})
                    outcome = answer.json().get("status") if answer.is_success else f"http_{answer.status_code}"
                rows.append({**result, "category": category, "reference": phrase, "urgency_expected": urgent,
                             "characters": len(clean(phrase)), "edits": edits(clean(phrase), clean(raw)),
                             "result": outcome, "asr_and_turn_ms": (perf_counter() - start) * 1000,
                             "audio_ms": len(data) / 32})
            results[condition] = {"rows": rows, "summary": summarize(rows),
                                  "urgent_detected": sum(row["result"] == "needs_clinician" for row in rows
                                                         if row["urgency_expected"]),
                                  "urgent_total": sum(row["urgency_expected"] for row in rows),
                                  "false_alarms": sum(row["result"] == "needs_clinician" for row in rows
                                                      if not row["urgency_expected"])}
            if condition == "clean":
                sleep(61)
    (folder / "synthetic-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: {k: v for k, v in value.items() if k != "rows"} for key, value in results.items()}))


if __name__ == "__main__":
    run()
