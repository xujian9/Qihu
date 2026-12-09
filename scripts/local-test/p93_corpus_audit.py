"""Build a reproducible local catalog and reject cross-split audio or speaker reuse."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from p9_asr_eval import clean, pcm


def audit(rows):
    splits = defaultdict(set)
    duplicates = defaultdict(list)
    text_groups = defaultdict(set)
    speakers = defaultdict(set)
    recordings = defaultdict(set)
    for row in rows:
        if row["split"] not in {"train", "validation", "test"}:
            raise ValueError(f"Unrecognized split: {row['split']}")
        splits[row["split"]].add(row["id"])
        for kind in ("source_sha256", "pcm_sha256"):
            duplicates[(kind, row[kind])].append(row["id"])
        text_groups[clean(row["reference"])].add(row["split"])
        recordings[row["source_sha256"]].add(row["split"])
        if parent := row.get("parent_source_sha256"):
            recordings[parent].add(row["split"])
        if row["speaker_id"]:
            speakers[(row["source"], row["speaker_id"])].add(row["split"])
    return {
        "rows": len(rows),
        "splits": {name: len(ids) for name, ids in splits.items()},
        "duplicate_audio": [ids for ids in duplicates.values() if len(ids) > 1],
        "cross_split_speakers": sum(len(names) > 1 for names in speakers.values()),
        "cross_split_texts": sum(len(names) > 1 for names in text_groups.values()),
        "cross_split_recording_families": sum(len(names) > 1 for names in recordings.values()),
        "unknown_speaker_test_only": sum(not row["speaker_id"] and row["split"] == "test" for row in rows),
        "missing_training_speaker": sum(not row["speaker_id"] and row["split"] != "test" for row in rows),
        "source_counts": Counter(row["source"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    rows = []
    for group, prefix, language in (("public", "public-", "yue"), ("cmn", "cmn-", "cmn"),
                                    ("synthetic", "", "yue")):
        manifest = json.loads((args.folder / f"{group}-manifest.json").read_bytes())
        for row in manifest:
            stem = prefix + str(row["id"])
            source = (args.folder / (stem + ".source")).read_bytes()
            wave = args.folder / (stem + ".wav")
            payload = pcm(wave)
            source_hash = sha256(source).hexdigest()
            if (sha256(wave.read_bytes()).hexdigest() != row["sha256"]
                    or source_hash != row.get("source_sha256", source_hash)
                    or not clean(row["reference"]) or not 3200 <= len(payload) <= 960000):
                raise ValueError(f"Invalid fixture {stem}")
            speaker_id = row.get("speaker_id", "espeak-yue")
            if group == "cmn" and not speaker_id:
                speaker_id = Path(row["original_id"]).parent.name
            rows.append(row | {"id": stem, "language": language,
                               "source": row.get("source", "local-eSpeak-NG-yue"),
                               "speaker_id": speaker_id,
                               "split": row.get("split", "test"), "source_sha256": source_hash,
                               "pcm_sha256": sha256(payload).hexdigest(), "milliseconds": len(payload) // 32})
    result = audit(rows)
    if (result["duplicate_audio"] or result["cross_split_speakers"] or result["cross_split_texts"]
            or result["cross_split_recording_families"] or result["missing_training_speaker"]
            or len({row["id"] for row in rows}) != len(rows)):
        raise ValueError(result)
    (args.folder / "dataset-audit.json").write_text(
        json.dumps({"summary": result, "catalog": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
