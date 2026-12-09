from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter

from app.api.experience import clean_image
from app.services.local_vision import LocalVision, quality_issue


def jpeg(image):
    data = BytesIO()
    image.save(data, format="JPEG", quality=92)
    return data.getvalue()


def subject():
    image = Image.new("RGB", (300, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((60, 40, 180, 160), fill=(180, 30, 40))
    return image


def test_quality_gate_rejects_blank_dark_blurred_and_tiny(monkeypatch):
    model = LocalVision()
    monkeypatch.setattr(model, "predict", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("model called")))
    for image, reason in [
        (Image.new("RGB", (300, 200)), "too_dark"),
        (Image.new("RGB", (300, 200), "white"), "no_structure"),
        (subject().filter(ImageFilter.GaussianBlur(24)), "insufficient_detail"),
        (Image.new("RGB", (300, 30)), "too_small"),
    ]:
        result = model.describe(jpeg(image), "有什么？")
        assert result.uncertain and not result.description and result.reason == reason


def test_model_disagreement_and_prose_are_not_delivered(monkeypatch):
    model = LocalVision()
    answers = iter(["Apple.", "Plate.", "I think it is an apple."])
    monkeypatch.setattr(model, "predict", lambda *args, **kwargs: next(answers))
    image = jpeg(subject())
    assert model.describe(image, "有什么？").reason == "model_disagreement"
    assert model.describe(image, "有什么？").reason == "model_uncertain"


def test_two_objects_need_same_evidence_labels_and_can_be_partial(monkeypatch):
    model = LocalVision()
    answers = iter(["Apple, plate.", "Plate and apple.", "Apple.", "Apple."])
    monkeypatch.setattr(model, "predict", lambda *args, **kwargs: next(answers))
    image = jpeg(subject())
    assert "盘子、苹果" in model.describe(image, "有哪些物品？").description
    assert "其他物品看不清" in model.describe(image, "有哪些物品？").description


def test_partial_observation_discloses_only_independently_agreed_object(monkeypatch):
    model = LocalVision()
    answers = iter(["Cup and plate.", "Blue mug and white clock."])
    monkeypatch.setattr(model, "predict", lambda *args, **kwargs: next(answers))
    observation = model.describe(jpeg(subject()), "有哪些物品？")
    assert "杯子" in observation.description and "其他物品看不清" in observation.description
    assert "盘子" not in observation.description and "钟表" not in observation.description


def test_hidden_transparent_pixels_are_not_passed_to_the_model():
    image = Image.new("RGBA", (100, 100), (200, 100, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((10, 10, 90, 90), fill=(0, 220, 10, 0))
    data = BytesIO()
    image.save(data, "PNG")
    pixels, _ = clean_image(data.getvalue(), for_inference=True)
    assert quality_issue(pixels) == "no_structure"
