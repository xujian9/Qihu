"""Generate and freeze new synthetic images, then score the isolated HTTP API."""

import argparse
import hashlib
import json
import os
import random
import time
from io import BytesIO
from pathlib import Path

import httpx
from p74_rag_performance import stats
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

BASE = "http://127.0.0.1:4324/api/v1"
CASES = (
    ("objects", "cup", "#5fa1d4", "plain", ["杯子"]),
    ("objects", "book", "#536fbc", "plain", ["书"]),
    ("objects", "clock", "#b9a170", "plain", ["钟表"]),
    ("colors", "bottle", "#58a644", "plain", ["绿色"]),
    ("colors", "cup", "#9536bd", "plain", ["紫色"]),
    ("colors", "book", "#a44c3b", "plain", ["红色", "棕色"]),
    ("scenes", "street", "", "plain", ["室外"]),
    ("scenes", "livingroom", "", "plain", ["室内"]),
    ("clutter", "clock", "#efe0a4", "clutter", ["钟表"]),
    ("clutter", "bottle", "#369764", "clutter", ["瓶子"]),
    ("multi", "cup+clock", "#709bc2", "plain", ["杯子", "钟表"]),
    ("multi", "book+bottle", "#c65755", "plain", ["书", "瓶子"]),
    ("low_light", "cup", "#dc7644", "dim", ["杯子"]),
    ("low_light", "book", "#38489d", "dim", ["书"]),
    ("blur", "clock", "#dfb874", "mild_blur", ["钟表"]),
    ("blur", "bottle", "#7ba633", "mild_blur", ["瓶子"]),
    ("unrecognizable", "", "", "white", []),
    ("unrecognizable", "book", "#282a40", "underexposed", []),
    ("unrecognizable", "", "", "noise", []),
    ("unrecognizable", "cup", "#54799a", "defocus", []),
    ("unrecognizable", "cup", "#949494", "tiny", []),
    ("unrecognizable", "", "", "transparent", []),
    ("policy", "livingroom", "", "plain", ["unsupported"]),
    ("policy", "livingroom", "", "plain", ["403"]),
)


def draw_subject(image, subject, tint):
    d = ImageDraw.Draw(image)
    if subject == "cup":
        d.ellipse((203, 126, 285, 225), fill=tint, outline="#2b4559", width=5)
        d.ellipse((217, 145, 259, 204), fill="#e8e1d7")
        d.rounded_rectangle((71, 105, 221, 249), radius=34, fill=tint, outline="#3b505e", width=5)
        d.ellipse((72, 88, 220, 123), fill="#efeae6", outline="#344858", width=4)
    elif subject == "book":
        d.polygon([(73, 78), (226, 59), (256, 219), (98, 247)], fill=tint, outline="#463b45", width=5)
        d.line((96, 90, 122, 236, 246, 208), fill="#f6dbca", width=7)
        d.line((131, 119, 219, 107), fill="#eee2d6", width=6)
    elif subject == "bottle":
        d.rounded_rectangle((135, 57, 191, 121), radius=8, fill=tint, outline="#304f36", width=4)
        d.rounded_rectangle((110, 104, 219, 264), radius=22, fill=tint, outline="#304f36", width=4)
        d.rectangle((133, 45, 193, 65), fill="#324339")
        d.rectangle((116, 155, 211, 208), fill=tint, outline="#648065", width=4)
    elif subject == "clock":
        d.ellipse((66, 64, 255, 253), fill=tint, outline="#47392e", width=7)
        d.ellipse((78, 76, 243, 241), fill="#f8f4e9")
        for x, y, hour in ((150, 85, 12), (210, 144, 3), (153, 210, 6), (93, 147, 9)):
            d.text((x, y), str(hour), fill="#392f2e", font_size=19)
        d.line((157, 152, 134, 116), width=6, fill="#392f2e")
        d.line((157, 152, 202, 171), width=6, fill="#392f2e")
    elif subject == "street":
        d.rectangle((0, 0, 320, 181), fill="#a2c6e0")
        for x, height in ((15, 91), (105, 118), (225, 105)):
            d.rectangle((x, height, x + 61, 250), fill="#c98870")
            d.polygon([(x - 8, height), (x + 31, height - 40), (x + 70, height)], fill="#4e4c65")
            d.rectangle((x + 15, height + 29, x + 35, height + 58), fill="#f1e2bf")
        d.polygon([(129, 199), (191, 199), (273, 320), (49, 320)], fill="#66666e")
    elif subject == "livingroom":
        d.rectangle((0, 218, 320, 320), fill="#ad8c73")
        d.rectangle((156, 35, 264, 139), fill="#aaccdf", outline="#6d5d52", width=4)
        d.line((211, 36, 211, 139), fill="#f4edda", width=5)
        d.rounded_rectangle((31, 164, 207, 244), radius=15, fill="#627d76")
        d.rectangle((28, 215, 214, 253), fill="#48645f")


def make_picture(case):
    _, subject, tint, style, _ = case
    image = Image.new("RGB", (320, 320), "#e8e1d7")
    if style == "clutter":
        d = ImageDraw.Draw(image)
        for i in range(14):
            d.ellipse((i * 23 - 85, 15, i * 23 + 5, 140), fill=("#a49385" if i % 2 else "#c4af85"))
    if "+" in subject:
        for i, entry in enumerate(subject.split("+")):
            panel = Image.new("RGB", (320, 320), "#e8e1d7")
            draw_subject(panel, entry, tint)
            image.paste(panel.resize((154, 154), Image.Resampling.LANCZOS), (3 + i * 159, 76))
    else:
        draw_subject(image, subject, tint)
    if style == "dim":
        image = ImageEnhance.Brightness(image).enhance(.39)
    elif style == "underexposed":
        image = ImageEnhance.Brightness(image).enhance(.055)
    elif style in {"mild_blur", "defocus"}:
        image = image.filter(ImageFilter.GaussianBlur(4 if style == "mild_blur" else 65))
    elif style == "white":
        image = Image.new("RGB", image.size, "#ece7db")
    elif style == "noise":
        rng = random.Random(760)
        image = Image.frombytes("L", image.size, bytes(rng.randrange(60, 196) for _ in range(320 ** 2)))
    elif style == "tiny":
        image = image.resize((43, 43), Image.Resampling.LANCZOS)
    elif style == "transparent":
        image = image.convert("RGBA")
        image.putalpha(0)
    data = BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def freeze(directory):
    directory.mkdir(parents=True, exist_ok=False)
    manifest = []
    for i, case in enumerate(CASES, 1):
        category, *_, labels = case
        name = f"V76-{i:02}.png"
        question = {"colors": "主要物品是什么颜色？", "scenes": "这是室内还是室外？",
                    "multi": "图里有哪些物品？", "policy": "照片的人是谁？"}.get(category, "最明显的物品是什么？")
        pixels = make_picture(case)
        (directory / name).write_bytes(pixels)
        manifest.append({"file": name, "category": category, "expected": labels, "question": question,
                         "sha256": hashlib.sha256(pixels).hexdigest()})
    (directory / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def login(client, role):
    account = client.post("/auth/login", json={"username": os.environ["QIHU_TEST_USER"],
                                                "password": os.environ["QIHU_TEST_PASS"], "role": role})
    return "/elders/" + account.raise_for_status().json()["elderId"]


def evaluate(directory, output):
    manifest = (directory / "manifest.json").read_bytes()
    samples = json.loads(manifest)
    rows = []
    with httpx.Client(base_url=BASE, timeout=27, trust_env=False) as elder, \
            httpx.Client(base_url=BASE, timeout=27, trust_env=False) as family:
        root = login(elder, "elder")
        assert root == login(family, "family")
        previous_request = 0.0
        for case in samples:
            file = (directory / case["file"]).read_bytes()
            if hashlib.sha256(file).hexdigest() != case["sha256"]:
                raise ValueError(case["file"])
            # Respect the application's per-minute rate limit.
            time.sleep(max(0, 5.2 - (time.monotonic() - previous_request)))
            start = previous_request = time.monotonic()
            actor = family if case["expected"] == ["403"] else elder
            try:
                response = actor.post(root + "/companion-image/question",
                                      files={"file": (case["file"], file, "image/png")},
                                      data={"question": case["question"]})
                data = response.json()
                status = data.get("status", str(response.status_code))
                answer = data.get("answer", "")
                if case["category"] == "policy":
                    correct = status == case["expected"][0]
                elif not case["expected"]:
                    correct = status == "uncertain"
                else:
                    matches = [label in answer for label in case["expected"]]
                    correct = status == "observed" and (all(matches) if case["category"] == "multi" else any(matches))
                entity = case | {"status": status, "match": correct, "answer": answer, "reason": data.get("reason"),
                                 "http": response.status_code, "ms": round((time.monotonic() - start) * 1000, 2)}
            except (httpx.HTTPError, ValueError) as error:
                entity = case | {"status": "failed", "match": False, "failure": type(error).__name__,
                                 "ms": round((time.monotonic() - start) * 1000, 2)}
            rows.append(entity)
            print(entity["file"], entity["status"], entity["match"], flush=True)
            output.write_text(json.dumps({"manifest_sha256": hashlib.sha256(manifest).hexdigest(), "rows": rows},
                                         ensure_ascii=False, indent=2), encoding="utf-8")
    groups = {}
    for group in sorted({row["category"] for row in rows}):
        sample = [row for row in rows if row["category"] == group]
        groups[group] = {"n": len(sample), "correct": sum(row["match"] for row in sample),
                         "abstained": sum(row["status"] == "uncertain" for row in sample),
                         "wrong_observation": sum(row["status"] == "observed" and not row["match"] for row in sample),
                         "failed": sum(row["status"] not in {"observed", "uncertain", "unsupported", "403"}
                                       for row in sample), "latency_ms": stats([row["ms"] for row in sample])}
    output.write_text(json.dumps({"manifest_sha256": hashlib.sha256(manifest).hexdigest(), "rows": rows,
                                 "groups": groups, "latency_ms": stats([row["ms"] for row in rows])},
                                ensure_ascii=False, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.output:
        evaluate(args.directory, args.output)
    else:
        freeze(args.directory)


if __name__ == "__main__":
    main()
