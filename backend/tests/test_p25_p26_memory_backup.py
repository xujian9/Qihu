"""P2-5 & P2-6 verification: long-term memory candidate extraction/isolation + automated backup & isolated restore."""

import importlib.util
import sqlite3
from pathlib import Path

import pytest
from test_p1 import request
from test_p31_memory import world  # noqa: F401 - pytest fixture

from app.services.personal_memory import extract


def load_backup_module():
    script = Path(__file__).resolve().parents[2] / "scripts/ops/backup_restore.py"
    spec = importlib.util.spec_from_file_location("qihu_backup_restore", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_safe_memory_candidate_extraction_and_privacy_filters():
    assert extract("我老伴叫陈明。", "elder") == ("家庭成员", "老伴", "老伴叫陈明")
    assert extract("我早上习惯喝温水。", "elder") == ("生活习惯", "日常习惯", "老人早上习惯喝温水")
    # Sensitive / uncertain / negated / question forms must NEVER become candidates
    assert extract("我老伴电话是13800138000。", "elder") is None
    assert extract("我早上习惯吃降压药剂量两片。", "elder") is None
    assert extract("我老伴叫什么名字？", "elder") is None
    assert extract("别帮我记我老伴叫陈明。", "elder") is None


def test_long_term_memory_extract_confirm_share_revoke_lifecycle(world):  # noqa: F811
    _, _, _, family_client, elder_client, path = world
    # 1. Elder submits candidate from conversation phrasing -> family cannot confirm it
    cand = request(
        elder_client, "POST", path + "/memory-candidates", 201,
        json={"title": "老伴", "category": "家庭成员", "content": "老伴叫陈明"},
    ).json()
    request(family_client, "POST", f"{path}/memory-candidates/{cand['id']}/confirm", 403)

    # 2. Elder confirms candidate -> still invisible to family before explicit sharing
    fact = request(elder_client, "POST", f"{path}/memory-candidates/{cand['id']}/confirm", 200).json()
    fam_before = request(family_client, "GET", path + "/memory-facts", 200).json()["items"]
    assert all(item["id"] != fact["id"] for item in fam_before)

    # 3. Elder shares fact with family owner -> family can now read it
    relatives = request(elder_client, "GET", path + "/family", 200).json()["items"]
    owner_rel = next(item["id"] for item in relatives if item["linked"] and item["permission"] == "owner")
    request(
        elder_client, "POST", f"{path}/memory-facts/{fact['id']}/shares", 204,
        json={"relation_id": owner_rel, "allow_model": True},
    )
    fam_after = request(family_client, "GET", path + "/memory-facts", 200).json()["items"]
    assert any(item["id"] == fact["id"] for item in fam_after)

    # 4. Elder revokes fact -> family visibility immediately disappears
    request(elder_client, "POST", f"{path}/memory-facts/{fact['id']}/revoke", 200)
    fam_revoked = request(family_client, "GET", path + "/memory-facts", 200).json()["items"]
    assert all(item["id"] != fact["id"] for item in fam_revoked)


def test_backup_verify_tamper_detection_and_isolated_restore(tmp_path):
    mod = load_backup_module()
    live_db = tmp_path / "live.sqlite3"
    mem_dir = tmp_path / "personal-memory"
    mem_dir.mkdir()
    vault = mem_dir / "elder-1.sqlite3"

    # Seed realistic SQLite DB and personal memory vault
    with sqlite3.connect(live_db) as conn:
        conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT)")
        conn.execute("CREATE TABLE memory_facts (id TEXT PRIMARY KEY, content TEXT)")
        conn.execute("INSERT INTO users VALUES ('u1', 'elder-a'), ('u2', 'family-a')")
        conn.execute("INSERT INTO memory_facts VALUES ('f1', '喜欢听京剧')")
        conn.commit()
    with sqlite3.connect(vault) as vconn:
        vconn.execute("CREATE TABLE chunks (id TEXT PRIMARY KEY, body TEXT)")
        vconn.execute("INSERT INTO chunks VALUES ('c1', '老伴叫陈明')")
        vconn.commit()

    # 1. Create backup and verify SHA-256 manifest
    backup_dir = tmp_path / "backup-01"
    manifest = mod.backup_sqlite(live_db, backup_dir, mem_dir)
    assert manifest["table_counts"] == {"users": 2, "memory_facts": 1}
    assert "qihu.sqlite3" in manifest["files"]
    assert "personal-memory/elder-1.sqlite3" in manifest["files"]
    assert mod.verify_backup(backup_dir)["schema"] == "qihu-backup-v1"

    # 2. Isolated restore into fresh target verifies row counts & vaults
    restored_db = tmp_path / "restored.sqlite3"
    restored_mem = tmp_path / "restored-memory"
    result = mod.restore_sqlite(backup_dir, restored_db, restored_mem)
    assert result["table_counts"] == {"users": 2, "memory_facts": 1}
    assert result["restored_vaults"] == 1
    assert (restored_mem / "elder-1.sqlite3").is_file()

    # 3. Tamper detection: corrupting backup file must fail verification and block restore
    (backup_dir / "qihu.sqlite3").write_bytes(b"corrupted-bytes")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        mod.verify_backup(backup_dir)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        mod.restore_sqlite(backup_dir, tmp_path / "blocked.sqlite3")
