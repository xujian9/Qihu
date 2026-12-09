from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import Problem

UPLOAD_LIMIT = 8 * 1024 * 1024
MIME_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


def normalize_photo(payload: bytes, content_type: str | None) -> bytes:
    if len(payload) > UPLOAD_LIMIT:
        raise Problem(413, "photo_too_large", "照片大小不能超过 8 MB。")
    expected = MIME_TYPES.get(content_type or "")
    if not expected:
        raise Problem(415, "photo_type", "照片格式应为 JPEG、PNG 或 WebP。")
    try:
        with Image.open(BytesIO(payload), formats=[expected]) as image:
            if image.width * image.height > 24_000_000 or getattr(image, "is_animated", False):
                raise Problem(422, "photo_dimensions", "请选择低于 2400 万像素的静态照片。")
            corrected = ImageOps.exif_transpose(image)
            corrected.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            clean = Image.new("RGB", corrected.size, "white")
            if corrected.mode in {"RGBA", "LA"} or "transparency" in corrected.info:
                rgba = corrected.convert("RGBA")
                clean.paste(rgba, mask=rgba.getchannel("A"))
            else:
                clean.paste(corrected.convert("RGB"))
            output = BytesIO()
            clean.save(output, format="JPEG", quality=87, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise Problem(415, "invalid_photo", "无法读取照片，文件内容与声明格式不一致或已损坏。") from exc
