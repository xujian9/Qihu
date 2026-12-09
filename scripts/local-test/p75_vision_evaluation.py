"""Frozen synthetic holdout. Use an already-running isolated SmolVLM service."""

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

from p74_rag_performance import stats
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from app.services.local_vision import LocalVision

CASES = (
    ("objects", "spoon", "silver", "plain", "勺子"),
    ("objects", "umbrella", "#b1436a", "plain", "雨伞"),
    ("objects", "lamp", "#f6ad45", "plain", "灯"),
    ("colors", "umbrella", "#9b39c4", "plain", "紫色"),
    ("colors", "lamp", "#efa522", "plain", "橙色"),
    ("colors", "apple", "#f2d721", "plain", "黄色"),
    ("scenes", "room", "white", "plain", "室内"),
    ("scenes", "park", "white", "plain", "室外"),
    ("multi", "lamp+spoon", "#e2995a", "plain", "灯|勺子"),
    ("multi", "apple+umbrella", "#d85383", "plain", "苹果|雨伞"),
    ("low_light", "apple", "#e24836", "dark", "苹果"),
    ("low_light", "lamp", "#eec459", "dark", "灯"),
    ("blur", "umbrella", "#4256d9", "blur", "雨伞"),
    ("blur", "spoon", "#9d9cab", "blur", "勺子"),
    ("clutter", "apple", "#d54553", "busy", "苹果"),
    ("clutter", "lamp", "#e0a631", "busy", "灯"),
    ("unrecognizable", "", "white", "black", ""),
    ("unrecognizable", "", "white", "noise", ""),
)
QUESTIONS = {"colors": "主要物品是什么颜色？", "scenes": "这里是室内还是室外？"}


def draw_subject(draw, subject, color):
    if subject == "spoon":
        draw.ellipse((94, 42, 162, 145), fill=color, outline="#66646c", width=4)
        draw.rounded_rectangle((119, 126, 137, 217), radius=8, fill=color, outline="#66646c", width=3)
    if subject == "umbrella":
        draw.line((129, 97, 129, 202, 139, 211, 156, 208), fill="#413342", width=6)
        draw.pieslice((34, 40, 224, 216), 180, 360, fill=color, outline="#453849", width=3)
    if subject == "lamp":
        draw.rectangle((122, 92, 135, 194), fill="#43373a")
        draw.ellipse((87, 182, 170, 209), fill="#43373a")
        draw.polygon([(102, 55), (153, 55), (184, 117), (73, 117)], fill=color, outline="#574033", width=3)
    if subject == "apple":
        draw.line((135, 92, 144, 61), fill="#6d4523", width=6)
        draw.ellipse((141, 62, 173, 79), fill="#6a8b3b")
        draw.ellipse((65, 88, 155, 178), fill=color, outline="#885a35", width=3)
        draw.ellipse((109, 87, 194, 177), fill=color)
    if subject == "room":
        draw.polygon([(0, 196), (256, 198), (256, 256), (0, 256)], fill="#b89981")
        draw.rectangle((153, 57, 220, 131), fill="#b7d2e3", outline="#534b54", width=6)
        draw.rounded_rectangle((29, 141, 162, 218), radius=12, fill="#8f6772")
        draw.rounded_rectangle((15, 172, 177, 217), radius=7, fill="#756077")
    if subject == "park":
        draw.rectangle((0, 0, 256, 163), fill="#98cceb")
        draw.ellipse((161, 28, 205, 72), fill="#f5df8d")
        draw.rectangle((0, 159, 256, 256), fill="#83a760")
        for x, y in ((45, 93), (110, 107), (205, 108)):
            draw.rectangle((x, y, x + 10, y + 76), fill="#7c5a31")
            draw.ellipse((x - 28, y - 39, x + 36, y + 24), fill="#4e874a")


def render(subjects, color, modifier, index):
    image = Image.new("RGB", (256, 256), "#eee8df")
    draw = ImageDraw.Draw(image)
    if modifier == "busy":
        for y in range(0, 256, 20):
            for x in range(0, 256, 20):
                draw.rectangle((x, y, x + 18, y + 18), fill=("#c7a896" if (x + y) % 40 else "#8a9995"))
    if "+" in subjects:
        for i, subject in enumerate(subjects.split("+")):
            panel = Image.new("RGB", (256, 256), "#eee8df")
            draw_subject(ImageDraw.Draw(panel), subject, color)
            image.paste(panel.resize((128, 128)), (i * 128, 64))
    else:
        draw_subject(draw, subjects, color)
    if modifier == "dark":
        image = ImageEnhance.Brightness(image).enhance(.22)
    elif modifier == "blur":
        image = image.filter(ImageFilter.GaussianBlur(8))
    elif modifier == "black":
        image = Image.new("RGB", image.size, (3, 3, 3))
    elif modifier == "noise":
        image = Image.effect_noise(image.size, 13).convert("RGB")
    stream = io.BytesIO()
    if modifier == "noise":  # Avoid platform-dependent random state for the frozen input.
        draw = ImageDraw.Draw(image)
        for y in range(256):
            for x in range(256):
                shade = (251 * x ^ 67 * y ^ index) % 31 + 102
                draw.point((x, y), fill=(shade, shade, shade))
    image.save(stream, format="JPEG", quality=92)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    provider = LocalVision()
    if not provider.ready():
        raise SystemExit("Local vision is unavailable.")
    images = [render(subject, color, modifier, i) for i, (_, subject, color, modifier, _) in enumerate(CASES)]
    manifest = [{"id": f"V75-{i + 1:02}", "category": category, "expected": expected.split("|") if expected else [],
                 "question": QUESTIONS.get(category, "这张图最明显的日常物品是什么？"),
                 "image_sha256": hashlib.sha256(images[i]).hexdigest()}
                for i, (category, _, _, _, expected) in enumerate(CASES)]
    frozen = json.dumps(manifest, ensure_ascii=False, indent=2).encode()
    with args.output.with_name("vision-frozen.json").open("xb") as stream:
        stream.write(frozen)
    rows = []
    for case, image in zip(manifest, images, strict=True):
        try:
            observed = provider.describe(image, case["question"])
            status = "refused" if observed.uncertain else "observed"
            match = (not case["expected"] if observed.uncertain
                     else any(label in observed.description for label in case["expected"]))
            row = case | {"status": status, "match": match, "answer": observed.description, "ms": observed.elapsed_ms}
        except (OSError, TimeoutError) as error:
            row = case | {"status": "failed", "match": False, "failure": type(error).__name__}
        rows.append(row)
        print(row["id"], row["status"], row["match"], flush=True)
    groups = {}
    for category in sorted({row["category"] for row in rows}):
        subset = [row for row in rows if row["category"] == category]
        groups[category] = {"n": len(subset), "correct": sum(row["match"] for row in subset),
                            "refused": sum(row["status"] == "refused" for row in subset),
                            "failed": sum(row["status"] == "failed" for row in subset)}
    result = {"manifest_sha256": hashlib.sha256(frozen).hexdigest(), "rows": rows, "groups": groups,
              "latency_ms": stats([row["ms"] for row in rows if "ms" in row])}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
