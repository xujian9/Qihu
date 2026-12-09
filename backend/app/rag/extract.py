import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from pypdf import PdfReader

WORDS = re.compile(r"[A-Za-z0-9\u3400-\u9fff]")


@dataclass
class Parsed:
    title: str = ""
    pages: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)
    scanned: list[int] = field(default_factory=list)
    blank: list[int] = field(default_factory=list)
    error: str = ""


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text.replace("\u00ad", "").replace("\u200b", ""))
    return "\n".join(re.sub(r"[^\S\n]+", " ", ln).strip() for ln in text.splitlines())


def signature(text: str) -> str:
    return "".join(WORDS.findall(text)).lower()


def pdf(path: Path) -> Parsed:
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ValueError("PDF 加密")
    info = reader.metadata
    result = Parsed(title=str(info.title or "") if info else "")
    for number, page in enumerate(reader.pages, 1):
        text = clean(page.extract_text() or "")
        result.pages.append(text)
        if len(signature(text)) < 32:
            if page.images:
                result.scanned.append(number)
            elif not signature(text):
                result.blank.append(number)
        for reference in page.get("/Annots", []):
            annotation = reference.get_object()
            action = annotation.get("/A")
            if action and action.get("/URI"):
                result.urls.append(str(action["/URI"]))
    return result


def docx(path: Path) -> Parsed:
    doc = Document(path)
    text = []
    for block in doc.iter_inner_content():
        if hasattr(block, "text"):
            text.append(block.text)
        else:
            text.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
    links = [str(rel.target_ref) for rel in doc.part.rels.values() if rel.is_external]
    result = Parsed(title=doc.core_properties.title, pages=[clean("\n\n".join(text))], urls=links)
    if not signature(result.pages[0]):
        (result.scanned if doc.inline_shapes else result.blank).append(1)
    return result


def parse(path: Path) -> Parsed:
    parser = {".pdf": pdf, ".docx": docx}.get(path.suffix.lower())
    if not parser:
        return Parsed(error="不支持的文件格式")
    try:
        result = parser(path)
        result.urls = list(dict.fromkeys(u for u in result.urls if u.startswith("https://")))
        return result
    except Exception as exc:
        return Parsed(error=f"{type(exc).__name__}: {str(exc)[:180]}")
