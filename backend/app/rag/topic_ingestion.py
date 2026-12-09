import hashlib
import json
from datetime import date
from pathlib import Path

from app.rag.build import publish
from app.rag.caregiver_support import POLICY_REGIONS
from app.rag.caregiving import approved_passages, publish_topic_corpus, read_body
from app.rag.corpora import CAREGIVER_RIGHTS, CAREGIVER_SUPPORT, CHUNK_STEMS, DOCUMENT_PREFIXES, TAGGED_TOPICS
from app.rag.extract import Parsed, sha256, signature
from app.rag.retrieve import read_manifest

REVIEWED_ON = "2026-11-24"
REUSE_ALLOWED = {
    "public_domain",
    "open_licence",
    "noncommercial_attribution",
    "cc_by_nc_sa",
    "official_administrative_text",
}


def policy_metadata(spec, passages):
    region = spec.get("jurisdiction")
    has_policy = any(CAREGIVER_RIGHTS in topics for _, _, _, topics in passages)
    if not region and not has_policy:
        return {}
    if region not in POLICY_REGIONS or not all(CAREGIVER_RIGHTS in topics for _, _, _, topics in passages):
        raise ValueError("地区政策须标注审核过的适用范围，且每个片段都须带地区政策标签")
    effective = date.fromisoformat(spec.get("effective_date") or "")
    expires = date.fromisoformat(spec["expires_on"]) if spec.get("expires_on") else None
    if expires and expires < effective:
        raise ValueError("地区政策失效日早于生效日")
    return dict(
        jurisdiction=region,
        effective_date=effective.isoformat(),
        expires_on=expires.isoformat() if expires else "",
        policy_status="verified",
    )


def cross_references(base: Path, corpora):
    by_digest, by_name = {}, {}
    for corpus in corpora:
        for path in sorted((base / "raw" / corpus).rglob("*")):
            if path.is_file() and not path.is_symlink() and path.name != ".gitkeep":
                by_digest.setdefault(sha256(path), path)
                by_name.setdefault(path.name, []).append(path)
    return by_digest, by_name


def scan_topic_corpus(base: Path, corpus: str, previous_chunks, cross_corpora):
    topics_allowed = TAGGED_TOPICS[corpus]
    catalog = json.loads((base / f"{corpus}_sources.json").read_text(encoding="utf-8"))
    by_file = {row["file"]: row for row in catalog if row.get("file")}
    raw_root = base / "raw"
    raw = raw_root / corpus
    paths = {p.relative_to(raw).as_posix(): p for p in raw.rglob("*") if p.is_file() and p.name != ".gitkeep"}
    if missing := set(by_file) - set(paths):
        raise ValueError(f"台账引用了不存在的原件：{sorted(missing)}")
    cross_digest, cross_name = cross_references(base, cross_corpora)
    # A reviewed cross-library reference points to an existing original without copying it.
    for spec in catalog:
        original = spec.get("original")
        if not original:
            continue
        ref = Path(original)
        if ref.is_absolute() or ".." in ref.parts or not ref.parts or ref.parts[0] not in cross_corpora:
            raise ValueError(f"跨分类原件路径无效：{original}")
        path = raw_root / ref
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(raw_root.resolve()):
            raise ValueError(f"跨分类原件不可读取：{original}")
        if original in paths:
            raise ValueError(f"原件路径重复：{original}")
        paths[original] = path
        by_file[original] = spec
    prefix = next(key for key, value in DOCUMENT_PREFIXES.items() if value == corpus)
    known_passages = {signature(c["text"]): c["id"] for c in previous_chunks}
    seen_files, seen_texts = {}, {}
    rows, chunks = [], []
    for relative, path in sorted(paths.items(), key=lambda item: (item[0] not in by_file, item[0])):
        spec = by_file.get(relative, {})
        if path.is_symlink() or not path.resolve().is_relative_to(
            (raw_root if spec.get("original") else raw).resolve()
        ):
            item, unit, digest = Parsed(error="原件超出目录"), "page", ""
        else:
            digest = sha256(path)
            try:
                item, unit = read_body(path)
            except (OSError, UnicodeError) as error:
                item, unit = Parsed(error=type(error).__name__), "paragraph"
        body = signature("".join(item.pages))
        row = {
            "id": f"{prefix}-" + hashlib.sha256(relative.encode()).hexdigest()[:20],
            "catalog_id": spec.get("id", ""),
            "corpus": corpus,
            "title": spec.get("title") or path.stem,
            "file": relative,
            "source_url": spec.get("url", ""),
            "source_check_note": spec.get("verification_note", ""),
            "publisher": spec.get("publisher", ""),
            "date": spec.get("date", ""),
            "date_kind": spec.get("date_kind", ""),
            "document_version": spec.get("version", ""),
            "language": spec.get("language", "und"),
            "license": spec.get("license", ""),
            "license_url": spec.get("license_url", ""),
            "attribution": spec.get("attribution", ""),
            "reuse_status": spec.get("reuse", "pending"),
            "topics": spec.get("topics", []),
            "category": next(iter(spec.get("topics", [])), "待分类"),
            "authority": "authoritative" if spec else "unverified",
            "source_verification": "verified"
            if spec.get("sections")
            else "official_reference"
            if spec
            else "unverified",
            "freshness": "fit_for_scope" if spec.get("sections") else "version_unverified",
            "integrity": "blank_pages" if item.blank else "readable_unverified",
            "review": "restricted" if spec.get("reuse") == "permission_required" else "pending",
            "reviewed_on": REVIEWED_ON if spec else "",
            "sha256": digest,
            "characters": len(body),
            "parse_error": item.error,
            "pages": len(item.pages) if unit == "page" else 0,
            "paragraphs": len(item.pages) if unit == "paragraph" else 0,
            "potential_scan_pages": item.scanned,
            "blank_pages": item.blank,
            "locator_unit": unit,
            "note": spec.get("note", ""),
            "admission_reason": spec.get("reason", "当前原件尚待来源和使用范围复核。"),
            "admission_requirements": spec.get("requirements", ""),
            "chunks": 0,
            "admitted_pages": [],
            "admitted_locators": [],
            "duplicate_chunks": 0,
            "overlaps": [],
        }
        if spec.get("original"):
            row["original_corpus"] = Path(spec["original"]).parts[0]
        rows.append(row)
        duplicate = cross_digest.get(digest) or seen_files.get(digest) or seen_texts.get(body)
        if body and not duplicate:
            for peer in cross_name.get(path.name, []):
                peer_body, _ = read_body(peer)
                if signature("".join(peer_body.pages)) == body:
                    duplicate = peer
                    break
        if digest:
            seen_files.setdefault(digest, path)
        if body:
            seen_texts.setdefault(body, path)
        if item.error or not body:
            row.update(review="quarantine", integrity="extraction_issue")
            continue
        if duplicate:
            row["duplicate_of"] = duplicate.relative_to(base / "raw").as_posix()
            if not spec.get("sections") or duplicate.is_relative_to(raw):
                row.update(review="duplicate", admission_reason=f"原件或规范化正文重复。{row['admission_reason']}")
                continue
            row["note"] = f"另一分类保留同一原件 {row['duplicate_of']}。只发布基线未收录的审核范围。"
        if not spec.get("sections"):
            continue
        if spec.get("sha256") != digest or row["reuse_status"] not in REUSE_ALLOWED:
            row.update(review="pending", admission_reason="文件摘要或使用范围与审核台账不匹配。")
            continue
        try:
            passages = list(approved_passages(item, unit, spec, topics_allowed, min_chars=24))
            policy = policy_metadata(spec, passages) if corpus == CAREGIVER_SUPPORT else {}
            if any(page in (item.scanned + item.blank) for page, _, _, _ in passages if page is not None):
                raise ValueError("批准范围包含空白或疑似图像页")
        except (ValueError, KeyError, IndexError) as error:
            row.update(review="quarantine", integrity="extraction_issue", admission_reason=str(error))
            continue
        row.update(policy)
        indexed_topics = set()
        for page, locator, excerpt, topics in passages:
            sign = signature(excerpt)
            match = known_passages.get(sign) or next(
                (
                    ref
                    for key, ref in known_passages.items()
                    if min(len(sign), len(key)) >= 80
                    and min(len(sign), len(key)) / max(len(sign), len(key)) >= 0.70
                    and (sign in key or key in sign)
                ),
                None,
            )
            if match:
                row["duplicate_chunks"] += 1
                row["overlaps"].append({"locator": locator, "existing_chunk": match})
                continue
            chunk_id = f"{row['id']}:{hashlib.sha256(sign.encode()).hexdigest()[:16]}"
            known_passages[sign] = chunk_id
            row["chunks"] += 1
            row["admitted_locators"].append(locator)
            if page is not None:
                row["admitted_pages"].append(page)
            indexed_topics.update(topics)
            chunks.append(
                dict(
                    id=chunk_id,
                    document_id=row["id"],
                    text=excerpt,
                    order=row["chunks"],
                    page=page,
                    locator=locator,
                    category=topics[0],
                    topics=topics,
                )
                | (
                    {"jurisdiction": "", **policy, "source_url": row["source_url"]}
                    if corpus == CAREGIVER_SUPPORT
                    else {}
                )
            )
        if row["chunks"]:
            row.update(review="approved", integrity="approved_ranges_verified")
            row["admitted_pages"] = sorted(set(row["admitted_pages"]))
            row["topics"] = [topic for topic in topics_allowed if topic in indexed_topics]
            row["category"] = row["topics"][0]
        else:
            row.update(review="duplicate", admission_reason="批准范围内的片段已在索引中覆盖。")
    return rows, chunks


def build_topic_corpus(base, corpus, baselines, version, *, inventory_only=False):
    manifests = {key: read_manifest(base, key) for key in baselines}
    baseline_chunks = []
    for key, manifest in manifests.items():
        release = manifest["release"]
        items = json.loads((base / "chunks" / f"{CHUNK_STEMS[key]}{release}.json").read_text(encoding="utf-8"))
        if len(items) != manifest["chunks"]:
            raise ValueError("基线片段清单数量异常")
        baseline_chunks.extend(items)
    rows, chunks = scan_topic_corpus(base, corpus, baseline_chunks, baselines)
    publish(base / "processed" / f"{corpus}_audit.json", rows)
    counts = dict(
        scanned=len(rows),
        reviewed=sum(bool(row["reviewed_on"]) for row in rows),
        approved=sum(row["review"] == "approved" for row in rows),
        chunks=len(chunks),
    )
    if inventory_only:
        return counts
    stem = CHUNK_STEMS[corpus].removesuffix("_")
    return publish_topic_corpus(
        base,
        corpus,
        f"{stem}_p2",
        stem,
        version,
        rows,
        chunks,
        counts,
        {"baselines": {key: manifest["release"] for key, manifest in manifests.items()}},
    )
