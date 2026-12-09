import argparse
import csv
import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from app.rag.embedding import E5, download_model
from app.rag.extract import Parsed, parse, sha256, signature
from app.rag.review import POLICY_CATEGORY, REUSE_ALLOWED, describe_review
from app.rag.settings import MODEL, REVISION, root

VERSION = "p2-medical-v2"
NIA = "National Institute on Aging, National Institutes of Health"
NIA_POLICY = "https://www.nia.nih.gov/about/policies#reuse"
ALZ_POLICY = "https://www.alz.org/about/terms-of-use"
WHO_POLICY = "https://www.who.int/about/policies/terms-of-use"
CATEGORIES = ("疾病基础", "痴呆类型", "症状", "诊断", "发展阶段", "治疗科普", "风险降低", "医学指南", POLICY_CATEGORY)
SENTENCE = re.compile(r"(?<=[。！？!?；;])\s*|(?<=[.])\s+(?=[A-Z0-9])|\n\s*\n")
ALZ_TOPICS = {
    "Donanemab": "treatments/donanemab",
    "Lecanemab": "treatments/lecanemab-leqembi",
    "亚裔美国人": "how-alzheimers-impacts-different-groups/asian-americans-pacific-islanders",
    "亨廷顿舞蹈症": "what-is-dementia/types-of-dementia/huntington-s-disease",
    "克雅氏病": "what-is-dementia/types-of-dementia/creutzfeldt-jakob-disease",
    "后皮层萎缩": "what-is-dementia/types-of-dementia/posterior-cortical-atrophy",
    "唐氏综合征": "what-is-dementia/types-of-dementia/down-syndrome",
    "处理他人记忆问题": "10-steps",
    "帕金森病": "what-is-dementia/types-of-dementia/parkinson-s-disease-dementia",
    "应对治疗方案": "treatments/navigating-treatment-options",
    "正常压力脑积水": "what-is-dementia/types-of-dementia/normal-pressure-hydrocephalus",
    "混合性痴呆症": "what-is-dementia/types-of-dementia/mixed-dementia",
    "痴呆症与阿尔茨海默病": "difference-between-dementia-and-alzheimer-s",
    "睡眠变化": "treatments/for-sleep-changes",
    "科萨科夫综合征": "what-is-dementia/types-of-dementia/korsakoff-syndrome",
    "血管性痴呆": "what-is-dementia/types-of-dementia/vascular-dementia",
    "行为治疗": "treatments/treatments-for-behavior",
    "记忆、认知": "treatments/medications-for-memory",
    "阿尔茨海默病与痴呆症的10个": "10_signs",
    "阿尔茨海默病与痴呆症诊断": "diagnosis/medical_tests",
    "阿尔茨海默病阶段": "stages",
    "阿杜卡努单抗": "treatments/aducanumab",
    "额颞叶痴呆": "what-is-dementia/types-of-dementia/frontotemporal-dementia",
}


def publish(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    partial.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)


def canonical_share(item: Parsed, host: str):
    for link in item.urls:
        args = parse_qs(urlsplit(link).query)
        for value in [*args.get("u", []), *args.get("url", [])]:
            parsed = urlsplit(value)
            if parsed.scheme == "https" and parsed.hostname == host:
                return f"https://{host}{parsed.path}"
    return ""


def classification(text: str):
    title = text.casefold()
    for category, terms in (
        ("医学指南", ("标准", "行动计划", "指南")),
        ("发展阶段", ("阶段", "stages")),
        ("治疗科普", ("治疗", "treated", "药物", "获批")),
        ("诊断", ("诊断", "diagnosed", "医学检测")),
        ("风险降低", ("causes alzheimer", "风险", "岛民")),
        ("症状", ("早期迹象", "轻度认知障碍", "记忆问题")),
        ("痴呆类型", ("血管性痴呆", "额颞叶痴呆", "路易体痴呆")),
    ):
        if any(term in title for term in terms):
            return category
    return "疾病基础"


def language(text: str):
    size = len(signature(text))
    zh = len(re.findall(r"[\u3400-\u9fff]", text))
    return "zh-CN" if zh > size * 0.12 else "en" if size > 25 else "und"


def identify(path: Path, item: Parsed, manual: dict):
    filename = path.stem
    text = "\n".join(item.pages)
    title = (item.title if item.title and item.title != "(anonymous)" else filename).split("|")[0].strip()
    source = canonical_share(item, "www.nia.nih.gov") or canonical_share(item, "www.alz.org")
    region = language(text)
    date = re.search(r"(?:Content reviewed|内容审查|内容审阅)[：:]\s*([^\n]+)", text, re.I)
    row = dict(
        title=title,
        file=path.name,
        language=region,
        category=classification(filename),
        source_url=source,
        publisher="",
        date=date[1][:90].strip() if date else "",
        date_kind="内容审核日期" if date else "",
        license="未确认",
        license_url="",
        review="pending",
        note="来源或许可尚待核对",
    )
    if "alz.org" in filename or "阿尔茨海默病协会-alz.org" in filename:
        topic = next((topic for prefix, topic in ALZ_TOPICS.items() if filename.startswith(prefix)), "")
        row.update(
            publisher="Alzheimer’s Association",
            license="受版权保护，须额外授权",
            license_url=ALZ_POLICY,
            review="restricted",
            source_url=source or (f"https://www.alz.org/alzheimers-dementia/{topic}" if topic else ""),
            note="链接为机构官网对应英文主题页。中文副本的版本、翻译来源及全文使用授权待核。",
        )
        if row["category"] == "治疗科普" and "症状与治疗" in filename:
            row["category"] = "痴呆类型"
    elif source.startswith("https://www.nia.nih.gov/"):
        row.update(publisher=NIA, license_url=NIA_POLICY, note="已定位原文。当前文件的版本及译文复用范围须单独核对")
    elif filename.startswith("世界卫生组织"):
        row.update(
            publisher="世界卫生组织（WHO）",
            license="网站条款仅明确部分摘录用途",
            license_url=WHO_POLICY,
            review="restricted",
            note="目前保留整份网页副本，未取得完整索引范围的确认",
        )
    elif "非官方" in filename:
        row.update(note="文件自述为非官方概述，作者、原始引用及医学审校需复核")
    proof = manual.get(path.name, {})
    row.update(
        {
            k: v
            for k, v in proof.items()
            if k not in {"sha256", "start", "end", "page_from", "page_to", "audit", "sections"}
        }
    )
    return row


def scan(base: Path):
    manual_file = Path(__file__).with_name("medical_sources.json")
    manual = json.loads(manual_file.read_text(encoding="utf-8"))
    raw = base / "raw" / "medical_knowledge"
    if not raw.is_dir():
        raise FileNotFoundError(raw)
    rows, parsed = [], {}
    hashes, texts = {}, {}
    for path in sorted(raw.rglob("*")):
        if not path.is_file() or path.name == ".gitkeep":
            continue
        relative = path.relative_to(raw).as_posix()
        item = (
            parse(path)
            if not path.is_symlink() and path.is_relative_to(raw) and path.resolve().is_relative_to(raw.resolve())
            else Parsed(error="禁止读取目录外链接")
        )
        content = signature("".join(item.pages))
        ascii_chars = len(content)
        digest = (
            sha256(path)
            if not item.error or not path.is_symlink() and path.resolve().is_relative_to(raw.resolve())
            else ""
        )
        doc_id = "med-" + digest[:20] if digest else "med-" + uuid4().hex[:20]
        row = identify(path, item, manual)
        proof = manual.get(path.name, {})
        row.update(describe_review(row, "\n".join(item.pages), proof))
        if row["review"] == "approved" and (
            digest != proof.get("sha256")
            or relative != path.name
            or row["authority"] != "authoritative"
            or row["source_verification"] != "verified"
            or row["freshness"] not in {"fit_for_scope", "in_effect"}
            or row["reuse_status"] not in REUSE_ALLOWED
        ):
            row.update(
                review="pending",
                admission_reason="文件指纹或审核维度未满足准入规则。",
                admission_requirements="重新核实原始版本、正文质量和许可范围，然后更新绑定的审核记录。",
            )
        if not ascii_chars or item.error or item.scanned:
            issue = item.error or ("含疑似扫描页，待 OCR 和人工复核" if item.scanned else "无可提取正文")
            row.update(
                review="quarantine",
                admission_reason=issue,
                admission_requirements="从原始发布源获取完整正文或修复提取结果，重新审核。",
            )
        repeated = hashes.get(digest) or texts.get(content)
        if digest and repeated:
            row.update(
                review="duplicate",
                admission_reason="与审计文件的原始或规范化正文完全重复。",
                admission_requirements="使用已登记的主文档，当前副本保留为审计记录。",
                duplicate_of=repeated,
            )
            doc_id += "-copy-" + str(len(rows))
        if digest:
            hashes.setdefault(digest, relative)
        if content:
            texts.setdefault(content, relative)
        row.update(
            id=doc_id,
            file=relative,
            sha256=digest,
            pages=len(item.pages),
            characters=ascii_chars,
            potential_scan_pages=item.scanned,
            blank_pages=item.blank,
            parse_error=item.error,
            chunks=0,
            integrity="extraction_issue"
            if not ascii_chars or item.error or item.scanned
            else (
                "blank_pages"
                if item.blank
                else row.get(
                    "integrity", "approved_ranges_verified" if row["review"] == "approved" else "readable_unverified"
                )
            ),
            locator_unit="paragraph" if path.suffix.lower() == ".docx" else "page",
            admitted_pages=[],
            duplicate_chunks=0,
        )
        rows.append(row)
        if row["review"] == "approved":
            parsed[doc_id] = (item, proof)
    return rows, parsed


def source_chunks(item: Parsed, spec: dict):
    started = not spec.get("start")
    stopped = False
    repeated = set()
    output = []
    for i, page in enumerate(item.pages, 1):
        if not spec.get("page_from", 1) <= i <= spec.get("page_to", len(item.pages)):
            continue
        if not started:
            offset = page.find(spec["start"])
            if offset < 0:
                continue
            page, started = page[offset:], True
        if spec.get("end") and spec["end"] in page:
            page, stopped = page.split(spec["end"], 1)[0], True
        lines = [
            line
            for line in page.splitlines()
            if not re.search(
                r"^\s*(?:\d{1,3}|Share:.*|MENU.*|Table of Contents|Visit the NIH National Institute on Aging.*|"
                r"FRONTOTEMPORAL DISORDERS|NATIONAL INSTITUTES OF HEALTH|[▼▲↑]+)\s*$",
                line,
                re.I,
            )
        ]
        page = re.sub(r"(?<=[\u3400-\u9fff])\s*\n\s*(?=[\u3400-\u9fff])", "", "\n".join(lines))
        if spec.get("compact_han"):
            page = re.sub(r"(?<=[\u3400-\u9fff])[ \n]+(?=[\u3400-\u9fff])", "", page)
        segments = [re.sub(r"\s+", " ", part).strip() for part in SENTENCE.split(page)]
        pending = ""
        for part in segments:
            while part:
                cut = len(part)
                if cut > 690:
                    boundary = part.rfind(" ", 520, 690)
                    cut = boundary if boundary != -1 else 690
                piece, part = part[:cut], part[cut:].lstrip()
                if len(pending) + len(piece) >= 710 and pending:
                    output.append((i, pending))
                    pending = ""
                pending = (pending + " " + piece).strip()
        if pending:
            output.append((i, pending))
        if stopped:
            break
    if not started or spec.get("end") and not stopped:
        raise ValueError("资料正文锚点与已审核版本不符")
    for page, text in output:
        sign = signature(text)
        if len(sign) >= 37 and sign not in repeated:
            repeated.add(sign)
            yield page, text


def approved_chunks(item: Parsed, proof: dict):
    ranges = proof.get("sections")
    if ranges:
        for section in ranges:
            yield from source_chunks(item, section | {"compact_han": True})
    else:
        yield from source_chunks(item, proof)


def collect_chunks(rows, parsed):
    chunks, seen = [], set()
    for row in rows:
        if row["review"] != "approved":
            continue
        try:
            approved = list(approved_chunks(*parsed[row["id"]]))
        except ValueError as error:
            row.update(
                review="quarantine",
                integrity="extraction_issue",
                admission_reason=str(error),
                admission_requirements="更新正文锚点并核对来源后重新发布。",
            )
            continue
        for page, text in approved:
            key = signature(text)
            if key in seen:
                row["duplicate_chunks"] += 1
                continue
            seen.add(key)
            row["chunks"] += 1
            row["admitted_pages"].append(page)
            order = row["chunks"]
            chunks.append(
                dict(
                    id=f"{row['id']}:{order}",
                    document_id=row["id"],
                    order=order,
                    page=page,
                    category=row["category"],
                    text=text,
                )
            )
        row["admitted_pages"] = sorted(set(row["admitted_pages"]))
        if not row["chunks"]:
            row.update(
                review="duplicate" if approved else "quarantine",
                admission_reason="批准范围内没有可添加的独立片段。",
                admission_requirements="核对分块范围并使用已有等同证据，或审核有独立知识的补充正文。",
            )
    return chunks


def reuse_vectors(base: Path, previous: dict, chunks: list, titles: dict, chromadb, settings):
    if previous.get("model") != MODEL or previous.get("model_revision") != REVISION:
        return {}
    release = previous["release"]
    if not re.fullmatch(r"\d{8}T\d{6}-[a-f0-9]{8}", release):
        raise ValueError("上一版本标识无效")
    path = base / "indexes" / "snapshots" / release
    if not (path / "chroma.sqlite3").is_file():
        return {}
    old_titles = {row["id"]: row["title"] for row in previous["documents"] if row["review"] == "approved"}
    eligible = {c["id"]: c for c in chunks if old_titles.get(c["document_id"]) == titles[c["document_id"]]}
    if not eligible:
        return {}
    client = chromadb.PersistentClient(path=str(path), settings=settings)
    collection = client.get_collection(previous.get("collection", "medical_p2"), embedding_function=None)
    vectors = {}
    for start in range(0, len(eligible), 128):
        batch = collection.get(
            ids=list(eligible)[start : start + 128], include=["documents", "embeddings", "metadatas"]
        )
        for key, text, vector, meta in zip(
            batch["ids"], batch["documents"], batch["embeddings"], batch["metadatas"], strict=True
        ):
            chunk = eligible[key]
            if (
                text == chunk["text"]
                and meta["document_id"] == chunk["document_id"]
                and all(meta.get(f"topic_{topic}") for topic in chunk.get("topics", []))
            ):
                vectors[key] = vector.tolist()
    return vectors


def build(base: Path, *, inventory_only=False):
    rows, parsed = scan(base)
    chunks = collect_chunks(rows, parsed)
    publish(base / "processed" / "medical_knowledge_audit.json", rows)
    with (base / "processed" / "medical_knowledge_audit.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        fields = (
            "file",
            "title",
            "source_url",
            "publisher",
            "date",
            "date_kind",
            "language",
            "license",
            "license_url",
            "category",
            "review",
            "note",
            "pages",
            "characters",
            "potential_scan_pages",
            "blank_pages",
            "parse_error",
            "duplicate_of",
            "sha256",
            "chunks",
            "authority",
            "source_verification",
            "source_check_note",
            "reference_url",
            "references_in_text",
            "integrity",
            "document_quality_note",
            "locator_unit",
            "freshness",
            "document_version",
            "publication_date",
            "source_page_date",
            "effective_date",
            "reuse_status",
            "admission_reason",
            "admission_requirements",
            "admitted_pages",
            "duplicate_chunks",
            "reviewed_on",
        )
        writer = csv.DictWriter(handle, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    if inventory_only:
        return {"scanned": len(rows), "approved": sum(row["chunks"] > 0 for row in rows), "chunks": len(chunks)}
    if not chunks:
        raise ValueError("没有通过审核且含有效正文的可索引片段")

    import chromadb
    from chromadb.config import Settings

    release = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
    active = base / "indexes" / "active.json"
    previous = json.loads(active.read_text(encoding="utf-8")) if active.exists() else {}
    settings = Settings(anonymized_telemetry=False)
    titles = {row["id"]: row["title"] for row in rows}
    reused = reuse_vectors(base, previous, chunks, titles, chromadb, settings)
    pending = [chunk for chunk in chunks if chunk["id"] not in reused]
    vectors = dict(reused)
    if pending:
        engine = E5(base / "indexes" / "models")
        for start in range(0, len(pending), 16):
            batch = pending[start : start + 16]
            result = engine.encode([titles[item["document_id"]] + "\n" + item["text"] for item in batch]).tolist()
            vectors.update((item["id"], vector) for item, vector in zip(batch, result, strict=True))
    client = chromadb.PersistentClient(path=str(base / "indexes" / "snapshots" / release), settings=settings)
    collection = client.create_collection(
        "medical_p2", embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
    )
    for start in range(0, len(chunks), 16):
        batch = chunks[start : start + 16]
        collection.add(
            ids=[item["id"] for item in batch],
            embeddings=[vectors[item["id"]] for item in batch],
            documents=[item["text"] for item in batch],
            metadatas=[{k: item[k] for k in ("document_id", "order", "page", "category")} for item in batch],
        )
    if collection.count() != len(chunks):
        raise RuntimeError("索引片段数量校验失败")
    publish(base / "chunks" / f"{release}.json", chunks)
    meta = dict(
        version=VERSION,
        release=release,
        built_at=datetime.now(UTC).isoformat(),
        model=MODEL,
        model_revision=REVISION,
        documents=rows,
        chunks=len(chunks),
        parent_release=previous.get("release"),
        vectors_reused=len(reused),
        vectors_created=len(pending),
    )
    if previous:
        publish(base / "indexes" / "releases" / f"{previous['release']}.json", previous)
    publish(base / "indexes" / "releases" / f"{release}.json", meta)
    publish(active, meta)
    return {k: v for k, v in meta.items() if k != "documents"}


if __name__ == "__main__":
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    args = argparse.ArgumentParser()
    args.add_argument("mode", choices=("scan", "model", "build"))
    mode = args.parse_args().mode
    if mode == "model":
        download_model(root() / "indexes" / "models")
    else:
        print(json.dumps(build(root(), inventory_only=mode == "scan"), ensure_ascii=False))
