import argparse
import csv
import hashlib
import json
import logging
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.rag.build import publish, reuse_vectors
from app.rag.corpora import CARE_TOPICS, CAREGIVING
from app.rag.embedding import E5
from app.rag.extract import Parsed, parse, sha256, signature
from app.rag.retrieve import read_manifest
from app.rag.settings import MODEL, REVISION, root

APPROVALS = Path(__file__).with_name("caregiving_approvals.json")
REVIEW_DATE = "2026-11-24"
REFERENCE_OVERRIDES = {
    "OLD-12": "https://www.alz.org/help-support/caregiving/daily-care/food-eating",
    "OLD-19": "https://www.alz.org/help-support/caregiving/daily-care/art-music",
}
LANGUAGE_CODES = {"英文": "en", "中文（简体）": "zh-Hans", "中文（繁体）": "zh-Hant"}


def read_body(file: Path):
    if file.suffix.lower() in {".txt", ".md"}:
        text = file.read_text(encoding="utf-8-sig").strip()
        # The acquisition snapshot includes the provenance header before the article.
        if re.search(r"(?m)^(?:Source URL|Publisher|原始网址|发布机构)[：:]", text.partition("\n\n")[0]):
            text = text.partition("\n\n")[2]
        elif file.suffix.lower() == ".txt" and "https://" in text.partition("\n\n")[0]:
            text = text.partition("\n\n")[2]
        return Parsed(pages=[s for s in re.split(r"\n[ \t]*\n", text) if s.strip()]), "paragraph"
    return parse(file), "paragraph" if file.suffix.lower() == ".docx" else "page"


def source_record(relative: str, source: dict, unit: str, item: Parsed, digest: str):
    key = source.get("ID", "")
    tags = [tag for tag in source.get("知识分类", "").split("、") if tag in CARE_TOPICS]
    recorded_date = source.get("发布时间或审核日期", "")
    language = source.get("语言", "")
    record = dict(
        id="care-" + hashlib.sha256(relative.encode()).hexdigest()[:20],
        catalog_id=key,
        corpus=CAREGIVING,
        title=source.get("文档名称") or Path(relative).stem,
        file=relative,
        source_url=REFERENCE_OVERRIDES.get(key, source.get("原始网址或对应官方页", "")),
        publisher=source.get("发布机构", ""),
        date=recorded_date if recorded_date != "未核实" else "",
        date_kind=source.get("日期类型或说明", ""),
        document_version=source.get("版本", ""),
        language=LANGUAGE_CODES.get(language, language),
        license=source.get("许可证与复用状态", ""),
        license_url=source.get("许可依据", ""),
        category=tags[0] if tags else "待分类",
        topics=tags,
        authority="authoritative" if key else "unverified",
        source_verification="official_reference" if key.startswith("OLD") else "verified" if key else "unverified",
        freshness="version_unverified",
        integrity="blank_pages" if item.blank else "readable_unverified",
        reuse_status="pending",
        review="pending",
        reviewed_on=REVIEW_DATE if key else "",
        locator_unit=unit,
        pages=len(item.pages) if unit == "page" else 0,
        paragraphs=len(item.pages) if unit == "paragraph" else 0,
        characters=sum(len(signature(s)) for s in item.pages),
        potential_scan_pages=item.scanned,
        blank_pages=item.blank,
        parse_error=item.error,
        sha256=digest,
        chunks=0,
        admitted_pages=[],
        admitted_locators=[],
        duplicate_chunks=0,
        note=source.get("范围补充", ""),
        source_check_note=(
            "对应机构官方原文页面。网页打印副本的语言版本与正文仍需单独核验。"
            if key.startswith("OLD-")
            else "来源台账已记录机构原始发布入口。"
            if key
            else ""
        ),
        document_quality_note=(
            f"可提取 {len(item.pages)} 个{'物理页' if unit == 'page' else '原文段落'}，"
            f"其中空白 {len(item.blank)}、疑似扫描 {len(item.scanned)}。"
        ),
        admission_reason="当前文件缺少与实际版本绑定的通过审核片段。",
        admission_requirements="核对正文和时效、明确可引用的许可范围，再登记片段边界。",
    )
    if key.startswith("OLD-") and key != "OLD-01":
        restricted = "alz.org" in record["license_url"]
        record.update(
            reuse_status="permission_required" if restricted else "pending",
            review="restricted" if restricted else "pending",
            admission_reason=(
                "协会官网可追溯。当前是中文网页打印件，版权方复用许可及译本权属未核实。"
                if restricted
                else "NIA 对自有原文的复用许可有明确政策。当前是中文网页打印件，翻译者与译本版本未核实。"
            ),
            admission_requirements=(
                "取得涵盖向量索引和原文片段展示的书面许可，核实中文译本并核对正文边界。"
                if restricted
                else "确认中文翻译的来源、许可及准确性，或取得官网原文后按其版本重新审核。"
            ),
        )
    return record


def approved_passages(item: Parsed, unit: str, spec: dict, allowed_topics=CARE_TOPICS, *, min_chars=32):
    for section in spec["sections"]:
        topics = section["topics"]
        if not set(topics).issubset(allowed_topics) or not topics:
            raise ValueError("片段缺少有效主题")
        if unit == "paragraph":
            first, last = section["range"]
            if not 1 <= first <= last <= len(item.pages):
                raise ValueError("已审核的段落范围超出正文")
            passage = "\n\n".join(item.pages[first - 1 : last])
            if "start" in section:
                passage = passage[passage.index(section["start"]) :]
            if "end" in section:
                end = passage.index(section["end"]) + (len(section["end"]) if section.get("include_end") else 0)
                passage = passage[:end].rstrip()
            locator = f"第 {first} 段" if first == last else f"第 {first}–{last} 段"
            page = None
        else:
            page = section["page"]
            normalized = " ".join(item.pages[page - 1].split())
            start = normalized.index(section["start"])
            end = normalized.index(section["end"], start + len(section["start"]))
            passage = normalized[start:end].strip(" \t")
            locator = f"PDF 第 {page} 页"
        if not min_chars <= len(signature(passage)) or len(passage) > 1300:
            raise ValueError("已审核范围的片段长度无效")
        yield page, locator, passage, topics


def scan(base: Path, existing: list[dict]):
    raw = base / "raw" / CAREGIVING
    with (base / "caregiving_guides_sources.csv").open(encoding="utf-8-sig", newline="") as handle:
        catalog = {
            row["文件位置"].split(f"/{CAREGIVING}/", 1)[1]: row
            for row in csv.DictReader(handle)
            if f"/{CAREGIVING}/" in row["文件位置"]
        }
    approvals = json.loads(APPROVALS.read_text(encoding="utf-8"))
    duplicates = defaultdict(list)
    hashes = {}
    for other in (base / "raw" / "communication").rglob("沟通*.pdf"):
        other_body = parse(other)
        if not other_body.error and (key := signature("".join(other_body.pages))):
            duplicates[key].append(other.relative_to(base / "raw").as_posix())
    medical_signatures = {signature(chunk["text"]) for chunk in existing}
    seen = set(medical_signatures)
    rows, chunks = [], []
    for file in sorted(raw.rglob("*")):
        if not file.is_file() or file.name == ".gitkeep":
            continue
        relative = file.relative_to(raw).as_posix()
        if file.is_symlink() or not file.resolve().is_relative_to(raw.resolve()):
            item, unit, digest = Parsed(error="目录外链接未读取"), "page", ""
        else:
            digest = sha256(file)
            try:
                item, unit = read_body(file)
            except (OSError, UnicodeError) as error:
                item, unit = Parsed(error=f"解析失败：{type(error).__name__}"), "paragraph"
        row = source_record(relative, catalog.get(relative, {}), unit, item, digest)
        rows.append(row)
        content_key = signature("".join(item.pages))
        previous = hashes.get(digest)
        matching = duplicates.get(content_key, [])
        proof = approvals.get(row["catalog_id"])
        if item.error or item.scanned or not row["characters"]:
            row.update(
                review="quarantine",
                integrity="extraction_issue",
                admission_reason=item.error or "存在疑似扫描页或正文为空，待人工核对。",
            )
        elif previous or matching:
            row.update(
                review="duplicate",
                duplicate_of=previous or matching[0],
                admission_reason=f"规范化正文或文件哈希重复。{row['admission_reason']}",
                admission_requirements="保留各原件。核实许可后只通过确定的主文档发布。",
            )
        elif proof and digest == proof["sha256"] == catalog[relative]["SHA-256"]:
            try:
                passages = list(approved_passages(item, unit, proof))
            except (ValueError, KeyError, IndexError) as error:
                row.update(review="quarantine", integrity="extraction_issue", admission_reason=str(error))
                continue
            row.update(proof.get("metadata", {}))
            row.update(
                review="approved",
                source_verification="verified",
                source_check_note="已对照官方发布版本或来源快照，并用本地原件指纹绑定收录范围。",
                freshness="fit_for_scope",
                integrity="approved_ranges_verified",
                reuse_status=proof["reuse"],
                admission_reason=proof["scope"],
                admission_requirements="",
            )
            for page, locator, passage, topics in passages:
                sign = signature(passage)
                if sign in seen:
                    row["duplicate_chunks"] += 1
                    continue
                seen.add(sign)
                row["chunks"] += 1
                row["admitted_locators"].append(locator)
                if page:
                    row["admitted_pages"].append(page)
                chunks.append(
                    dict(
                        id=f"{row['id']}:{hashlib.sha256(sign.encode()).hexdigest()[:16]}",
                        document_id=row["id"],
                        order=row["chunks"],
                        page=page,
                        locator=locator,
                        category=topics[0],
                        topics=topics,
                        text=passage,
                    )
                )
            if row["chunks"]:
                row["admitted_pages"] = sorted(set(row["admitted_pages"]))
                row["topics"] = [
                    topic
                    for topic in CARE_TOPICS
                    if any(topic in entry["topics"] for entry in chunks if entry["document_id"] == row["id"])
                ]
                row["category"] = row["topics"][0]
            else:
                row.update(review="duplicate", admission_reason="批准范围内的片段与已有知识重复。")
        elif proof:
            row.update(admission_reason="文件 SHA-256 与已审核版本或来源台账不匹配。")
        if digest:
            hashes.setdefault(digest, f"{CAREGIVING}/{relative}")
        if content_key and not matching:
            duplicates[content_key].append(f"{CAREGIVING}/{relative}")
    if absent := set(catalog) - {row["file"] for row in rows}:
        raise ValueError(f"来源台账存在未扫描的原件：{sorted(absent)}")
    return rows, chunks


def build(base: Path, *, inventory_only=False):
    medical = read_manifest(base)
    medical_chunks = json.loads((base / "chunks" / f"{medical['release']}.json").read_text(encoding="utf-8"))
    if len(medical_chunks) != medical["chunks"]:
        raise ValueError("医学基线片段清单数量异常")
    rows, chunks = scan(base, medical_chunks)
    publish(base / "processed" / "caregiving_guides_audit.json", rows)
    counts = dict(
        scanned=len(rows),
        reviewed=sum(bool(r["reviewed_on"]) for r in rows),
        approved=sum(r["review"] == "approved" for r in rows),
        chunks=len(chunks),
    )
    if inventory_only:
        return counts
    return publish_topic_corpus(
        base,
        CAREGIVING,
        "caregiving_p2",
        "caregiving",
        "p2.2-caregiving-v1",
        rows,
        chunks,
        counts,
        {"medical_baseline": medical["release"]},
    )


def publish_topic_corpus(base, corpus, collection_name, stem, version, rows, chunks, counts, provenance):
    if not chunks:
        raise ValueError("审核未产生任何可发布片段")
    import chromadb
    from chromadb.config import Settings

    settings = Settings(anonymized_telemetry=False)
    previous = read_manifest(base, corpus)
    titles = {row["id"]: row["title"] for row in rows}
    vectors = reuse_vectors(base, previous, chunks, titles, chromadb, settings)
    pending = [chunk for chunk in chunks if chunk["id"] not in vectors]
    if pending:
        embedder = E5(base / "indexes" / "models")
        for offset in range(0, len(pending), 16):
            batch = pending[offset : offset + 16]
            prepared = [titles[c["document_id"]] + "\n" + " ".join(c["topics"]) + "\n" + c["text"] for c in batch]
            vectors.update(zip((c["id"] for c in batch), embedder.encode(prepared).tolist(), strict=True))
    release = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
    client = chromadb.PersistentClient(path=str(base / "indexes" / "snapshots" / release), settings=settings)
    collection = client.create_collection(
        collection_name,
        embedding_function=None,
        configuration={"hnsw": {"space": "cosine"}},
    )
    for offset in range(0, len(chunks), 32):
        batch = chunks[offset : offset + 32]
        collection.add(
            ids=[row["id"] for row in batch],
            documents=[row["text"] for row in batch],
            embeddings=[vectors[row["id"]] for row in batch],
            metadatas=[
                {k: row[k] for k in ("document_id", "order", "category", "locator", "page") if row[k] is not None}
                | {f"topic_{topic}": True for topic in row["topics"]}
                | {key: row[key] for key in ("jurisdiction", "effective_date", "expires_on", "source_url") if key in row}
                for row in batch
            ],
        )
    if collection.count() != len(chunks):
        raise RuntimeError("索引片段数量校验失败")
    publish(base / "chunks" / f"{stem}_{release}.json", chunks)
    publish(
        base / "indexes" / f"{stem}_active.json",
        counts
        | provenance
        | dict(
            version=version,
            corpus=corpus,
            collection=collection_name,
            release=release,
            built_at=datetime.now(UTC).isoformat(),
            model=MODEL,
            model_revision=REVISION,
            documents=rows,
            parent_release=previous.get("release"),
            vectors_created=len(pending),
            vectors_reused=len(chunks) - len(pending),
        ),
    )
    return counts | dict(release=release, vectors_created=len(pending), vectors_reused=len(chunks) - len(pending))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description="审核并增量发布日常照护资料")
    parser.add_argument("--inventory-only", action="store_true")
    print(json.dumps(build(root(), inventory_only=parser.parse_args().inventory_only), ensure_ascii=False))
