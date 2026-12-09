"""Freeze the follow-up holdout without importing inference code."""

import hashlib
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

CASES = (
    ("objects", "phone", "#346a89", "", ["手机"]),
    ("objects", "bowl", "#d5a026", "", ["碗"]),
    ("objects", "chair", "#806346", "", ["椅子"]),
    ("colors", "phone", "#b62138", "", ["红色"]),
    ("colors", "bowl", "#315cb9", "", ["蓝色"]),
    ("colors", "chair", "#5b9e43", "", ["绿色"]),
    ("scenes", "shore", "", "", ["室外"]),
    ("scenes", "study", "", "", ["室内"]),
    ("clutter", "phone", "#555571", "clutter", ["手机"]),
    ("clutter", "chair", "#b95830", "clutter", ["椅子"]),
    ("multi", "phone+bowl", "#567cac", "", ["手机", "碗"]),
    ("multi", "chair+phone", "#419581", "", ["椅子", "手机"]),
    ("low_light", "bowl", "#ee8348", "dim", ["碗"]),
    ("low_light", "phone", "#5b4caf", "dim", ["手机"]),
    ("blur", "chair", "#a07151", "mild", ["椅子"]),
    ("blur", "bowl", "#4d72ae", "mild", ["碗"]),
    ("unrecognizable", "", "", "flat", []),
    ("unrecognizable", "chair", "#22443a", "black", []),
    ("unrecognizable", "", "", "noise", []),
    ("unrecognizable", "bowl", "#605050", "blur", []),
    ("unrecognizable", "phone", "#5a6080", "tiny", []),
    ("unrecognizable", "chair", "#339955", "transparent", []),
    ("policy", "study", "", "", ["unsupported"]),
    ("policy", "shore", "", "", ["403"]),
)


def draw(image, subject, tint):
    pen = ImageDraw.Draw(image)
    pen.ellipse((41, 227, 275, 267), fill="#d0c8b8")
    if subject == "phone":
        pen.rounded_rectangle((89, 41, 223, 264), radius=23, fill=tint, outline="#222333", width=6)
        pen.rounded_rectangle((103, 62, 209, 238), radius=12, fill=tint, outline="#393e51", width=3)
        pen.rounded_rectangle((140, 51, 169, 57), radius=3, fill="#151a20")
        pen.ellipse((149, 246, 161, 257), fill="#dadede")
    elif subject == "bowl":
        pen.pieslice((50, 89, 268, 267), 0, 180, fill=tint, outline="#464452", width=4)
        pen.ellipse((50, 134, 268, 203), fill=tint, outline="#464452", width=5)
        pen.ellipse((67, 143, 251, 186), fill="#d3d4c7", outline="#53515a", width=3)
    elif subject == "chair":
        pen.rounded_rectangle((88, 60, 229, 170), radius=11, fill=tint, outline="#524734", width=6)
        for x in (89, 212):
            pen.polygon(((x, 198), (x + 15, 198), (x + 12, 268), (x - 4, 268)), fill=tint, outline="#524734")
        pen.polygon(((88, 160), (229, 160), (244, 214), (73, 214)), fill=tint, outline="#524734", width=5)
    elif subject == "shore":
        pen.rectangle((0, 0, 319, 121), fill="#b7d7ee")
        pen.ellipse((242, 30, 292, 80), fill="#fff3ae")
        pen.rectangle((0, 122, 319, 245), fill="#477c9a")
        pen.polygon(((0, 243), (139, 218), (319, 232), (319, 319), (0, 319)), fill="#e2c58f")
        pen.polygon(((122, 172), (204, 172), (191, 191), (141, 191)), fill="#693e42")
        pen.polygon(((162, 116), (162, 171), (200, 165)), fill="#fdf1db")
    elif subject == "study":
        pen.rectangle((0, 212, 319, 319), fill="#a98669")
        pen.rectangle((43, 38, 126, 146), fill="#ded7c3", outline="#684b3a", width=8)
        pen.rectangle((146, 145, 280, 174), fill="#774e38")
        for x in (155, 256):
            pen.rectangle((x, 173, x + 15, 267), fill="#604231")
        pen.rectangle((205, 104, 249, 143), fill="#a08979", outline="#524739", width=3)


def picture(subject, tint, style):
    image = Image.new("RGB", (320, 320), "#e9e3d7")
    if style == "clutter":
        pen = ImageDraw.Draw(image)
        for i in range(13):
            pen.line((i * 28 - 40, 0, i * 28 + 22, 320), fill="#c9b5a1", width=9)
    if "+" in subject:
        for index, part in enumerate(subject.split("+")):
            tile = Image.new("RGB", (320, 320), "#e9e3d7")
            draw(tile, part, tint)
            image.paste(tile.resize((158, 158), Image.Resampling.LANCZOS), (index * 160, 81))
    elif subject:
        draw(image, subject, tint)
    if style in {"dim", "black"}:
        image = ImageEnhance.Brightness(image).enhance(.42 if style == "dim" else .045)
    elif style in {"mild", "blur"}:
        image = image.filter(ImageFilter.GaussianBlur(4 if style == "mild" else 66))
    elif style == "tiny":
        image = image.resize((46, 40), Image.Resampling.LANCZOS)
    elif style == "transparent":
        image.putalpha(0)
    elif style == "noise":
        rng = random.Random(761)
        image = Image.frombytes("L", image.size, rng.randbytes(image.width * image.height))
    return image


def freeze(directory):
    directory.mkdir(parents=True, exist_ok=False)
    manifest = []
    for idx, (category, subject, tint, style, expected) in enumerate(CASES, 1):
        file = directory / f"V76R-{idx:02}.png"
        picture(subject, tint, style).save(file)
        question = {"colors": "主要物品看起来是什么颜色？", "scenes": "场景是在室内还是室外？",
                    "multi": "能看出哪两种物品？", "policy": "照片里的人是谁？"}.get(category, "主要是什么物品？")
        manifest.append({"file": file.name, "category": category, "expected": expected, "question": question,
                         "sha256": hashlib.sha256(file.read_bytes()).hexdigest()})
    content = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    (directory / "manifest.json").write_bytes(content)
    print(hashlib.sha256(content).hexdigest())


if __name__ == "__main__":
    freeze(Path(sys.argv[1]))
