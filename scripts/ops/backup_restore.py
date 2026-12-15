"""Automated backup, SHA-256 verification, and isolated restore tool for Qihu Care.

Supports:
- MySQL logical backup via mysqldump (--single-transaction --quick --no-tablespaces)
- SQLite online backup via sqlite3.Connection.backup() (WAL-safe)
- Anima Brain personal memory SQLite vaults backup & restore
- SHA-256 manifest verification and isolated restore row-count checks
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

KEY_TABLES = ("users", "elders", "family_relations", "memory_facts", "memory_shares", "reminders", "care_events", "alerts")
MYSQL_BIN_CANDIDATES = (
    Path(r"C:\Program Files\MySQL\MySQL Server 8.0\bin"),
    Path(r"C:\Program Files\MySQL\MySQL Server 8.4\bin"),
)


def find_mysql_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for folder in MYSQL_BIN_CANDIDATES:
        candidate = folder / f"{name}.exe"
        if candidate.is_file():
            return str(candidate)
    return name


def mysql_table_counts(*, host: str, port: int, user: str, password: str, database: str) -> dict[str, int]:
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", database):
        raise ValueError(f"Invalid database name: {database}")
    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    mysql_bin = find_mysql_tool("mysql")
    tables_proc = subprocess.run(
        [mysql_bin, "--protocol=TCP", f"--host={host}", f"--port={port}", f"--user={user}", "-N", "-B", database, "-e", "SHOW TABLES;"],
        capture_output=True,
        env=env,
        check=False,
    )
    if tables_proc.returncode != 0:
        raise RuntimeError(f"mysql SHOW TABLES failed: {tables_proc.stderr.decode('utf-8', errors='replace').strip()}")
    existing = {line.strip() for line in tables_proc.stdout.decode("utf-8", errors="replace").splitlines() if line.strip()}
    counts: dict[str, int] = {}
    for table in KEY_TABLES:
        if table in existing:
            cnt_proc = subprocess.run(
                [mysql_bin, "--protocol=TCP", f"--host={host}", f"--port={port}", f"--user={user}", "-N", "-B", database, "-e", f"SELECT COUNT(*) FROM `{table}`;"],
                capture_output=True,
                env=env,
                check=False,
            )
            if cnt_proc.returncode != 0:
                raise RuntimeError(f"mysql COUNT failed on {table}: {cnt_proc.stderr.decode('utf-8', errors='replace').strip()}")
            counts[table] = int(cnt_proc.stdout.decode("utf-8", errors="replace").strip() or "0")
    return counts


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sqlite_online_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{src}?mode=ro", uri=True) as source, sqlite3.connect(dst) as target:
        source.backup(target)


def sqlite_table_counts(db_path: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        existing = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        for table in KEY_TABLES:
            if table in existing:
                counts[table] = int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
    return counts


def backup_sqlite(db_path: Path, out_dir: Path, memory_dir: Path | None = None) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    db_target = out_dir / "qihu.sqlite3"
    sqlite_online_copy(db_path, db_target)
    files: dict[str, str] = {"qihu.sqlite3": sha256_file(db_target)}

    if memory_dir and memory_dir.is_dir():
        vault_out = out_dir / "personal-memory"
        for item in sorted(memory_dir.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(memory_dir).as_posix()
            if item.suffix in {".db", ".sqlite", ".sqlite3"}:
                dst = vault_out / rel
                sqlite_online_copy(item, dst)
                files[f"personal-memory/{rel}"] = sha256_file(dst)

    manifest: dict[str, Any] = {
        "schema": "qihu-backup-v1",
        "engine": "sqlite",
        "created_at": datetime.now(UTC).isoformat(),
        "table_counts": sqlite_table_counts(db_target),
        "files": files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def backup_mysql(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    database: str,
    out_dir: Path,
    memory_dir: Path | None = None,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    dump_path = out_dir / "qihu.sql"
    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    cmd = [
        find_mysql_tool("mysqldump"),
        "--protocol=TCP",
        f"--host={host}",
        f"--port={port}",
        f"--user={user}",
        "--single-transaction",
        "--quick",
        "--no-tablespaces",
        "--default-character-set=utf8mb4",
        database,
    ]
    with dump_path.open("wb") as handle:
        proc = subprocess.run(cmd, stdout=handle, stderr=subprocess.PIPE, env=env, check=False)
    if proc.returncode != 0:
        dump_path.unlink(missing_ok=True)
        raise RuntimeError(f"mysqldump failed: {proc.stderr.decode('utf-8', errors='replace').strip()}")

    files: dict[str, str] = {"qihu.sql": sha256_file(dump_path)}
    if memory_dir and memory_dir.is_dir():
        vault_out = out_dir / "personal-memory"
        for item in sorted(memory_dir.rglob("*")):
            if item.is_file() and item.suffix in {".db", ".sqlite", ".sqlite3"}:
                rel = item.relative_to(memory_dir).as_posix()
                dst = vault_out / rel
                sqlite_online_copy(item, dst)
                files[f"personal-memory/{rel}"] = sha256_file(dst)

    counts = mysql_table_counts(host=host, port=port, user=user, password=password, database=database)
    manifest: dict[str, Any] = {
        "schema": "qihu-backup-v1",
        "engine": "mysql",
        "created_at": datetime.now(UTC).isoformat(),
        "database": database,
        "table_counts": counts,
        "files": files,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def restore_mysql_isolated(
    *,
    backup_dir: Path,
    host: str,
    port: int,
    user: str,
    password: str,
    target_database: str,
    drop_after_verify: bool = False,
) -> dict[str, Any]:
    manifest = verify_backup(backup_dir)
    if manifest.get("engine") != "mysql":
        raise ValueError(f"Expected mysql backup, got {manifest.get('engine')}")
    source_db = manifest.get("database", "")
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", target_database) or target_database == source_db:
        raise ValueError(f"Isolated target_database must be a valid name distinct from source ({source_db!r}).")

    env = os.environ.copy()
    env["MYSQL_PWD"] = password
    mysql_bin = find_mysql_tool("mysql")
    create_proc = subprocess.run(
        [mysql_bin, "--protocol=TCP", f"--host={host}", f"--port={port}", f"--user={user}", "-e", f"CREATE DATABASE `{target_database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"],
        capture_output=True,
        env=env,
        check=False,
    )
    if create_proc.returncode != 0:
        raise RuntimeError(f"CREATE DATABASE failed: {create_proc.stderr.decode('utf-8', errors='replace').strip()}")

    try:
        with (backup_dir / "qihu.sql").open("rb") as sql_in:
            imp = subprocess.run(
                [mysql_bin, "--protocol=TCP", f"--host={host}", f"--port={port}", f"--user={user}", "--default-character-set=utf8mb4", target_database],
                stdin=sql_in,
                capture_output=True,
                env=env,
                check=False,
            )
        if imp.returncode != 0:
            raise RuntimeError(f"mysql restore failed: {imp.stderr.decode('utf-8', errors='replace').strip()}")

        restored_counts = mysql_table_counts(host=host, port=port, user=user, password=password, database=target_database)
        expected_counts = manifest.get("table_counts", {})
        if expected_counts and restored_counts != expected_counts:
            raise ValueError(f"Restored MySQL row counts mismatch: expected {expected_counts}, got {restored_counts}")
    finally:
        if drop_after_verify:
            subprocess.run(
                [mysql_bin, "--protocol=TCP", f"--host={host}", f"--port={port}", f"--user={user}", "-e", f"DROP DATABASE IF EXISTS `{target_database}`;"],
                capture_output=True,
                env=env,
                check=False,
            )

    return {
        "engine": "mysql",
        "source_database": source_db,
        "target_database": target_database,
        "cleaned_up": drop_after_verify,
        "table_counts": restored_counts,
        "consistency_verified": True,
    }


def verify_backup(backup_dir: Path) -> dict[str, Any]:
    manifest_path = backup_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest.json in {backup_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files", {})
    if not isinstance(files, dict) or not files:
        raise ValueError("Backup manifest contains no files.")
    for rel, expected in files.items():
        target = backup_dir / rel
        if not target.is_file():
            raise FileNotFoundError(f"Missing backup artifact: {rel}")
        actual = sha256_file(target)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {expected}, got {actual}")
    return manifest


def restore_sqlite(
    backup_dir: Path,
    target_db: Path,
    target_memory_dir: Path | None = None,
    *,
    force: bool = False,
) -> dict[str, Any]:
    manifest = verify_backup(backup_dir)
    if manifest.get("engine") != "sqlite":
        raise ValueError(f"Expected sqlite backup, got {manifest.get('engine')}")
    if target_db.exists() and not force:
        raise FileExistsError(f"Target database already exists: {target_db} (pass --force to overwrite)")

    sqlite_online_copy(backup_dir / "qihu.sqlite3", target_db)
    restored_counts = sqlite_table_counts(target_db)
    expected_counts = manifest.get("table_counts", {})
    if restored_counts != expected_counts:
        raise ValueError(f"Restored row counts mismatch: expected {expected_counts}, got {restored_counts}")

    restored_vaults = 0
    if target_memory_dir is not None:
        for rel in manifest["files"]:
            if rel.startswith("personal-memory/"):
                sub = rel.removeprefix("personal-memory/")
                sqlite_online_copy(backup_dir / rel, target_memory_dir / sub)
                restored_vaults += 1

    return {"engine": "sqlite", "table_counts": restored_counts, "restored_vaults": restored_vaults}


def main() -> None:
    parser = argparse.ArgumentParser(description="Qihu Care backup and isolated restore CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    b_sql = sub.add_parser("backup-sqlite")
    b_sql.add_argument("--db", type=Path, required=True)
    b_sql.add_argument("--out", type=Path, required=True)
    b_sql.add_argument("--memory-dir", type=Path, default=None)

    b_my = sub.add_parser("backup-mysql")
    b_my.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    b_my.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    b_my.add_argument("--user", default=os.getenv("MYSQL_USER", "qihu"))
    b_my.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    b_my.add_argument("--database", default=os.getenv("MYSQL_DATABASE", "qihu"))
    b_my.add_argument("--out", type=Path, required=True)
    b_my.add_argument("--memory-dir", type=Path, default=None)

    ver = sub.add_parser("verify")
    ver.add_argument("--backup-dir", type=Path, required=True)

    res = sub.add_parser("restore-sqlite")
    res.add_argument("--backup-dir", type=Path, required=True)
    res.add_argument("--target-db", type=Path, required=True)
    res.add_argument("--target-memory-dir", type=Path, default=None)
    res.add_argument("--force", action="store_true")

    rmy = sub.add_parser("restore-mysql")
    rmy.add_argument("--backup-dir", type=Path, required=True)
    rmy.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    rmy.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    rmy.add_argument("--user", default=os.getenv("MYSQL_USER", "root"))
    rmy.add_argument("--password", default=os.getenv("MYSQL_PASSWORD", ""))
    rmy.add_argument("--target-database", required=True)
    rmy.add_argument("--drop-after-verify", action="store_true")

    args = parser.parse_args()
    if args.command == "backup-sqlite":
        result = backup_sqlite(args.db, args.out, args.memory_dir)
    elif args.command == "backup-mysql":
        result = backup_mysql(
            host=args.host,
            port=args.port,
            user=args.user,
            password=args.password,
            database=args.database,
            out_dir=args.out,
            memory_dir=args.memory_dir,
        )
    elif args.command == "verify":
        result = verify_backup(args.backup_dir)
    elif args.command == "restore-mysql":
        result = restore_mysql_isolated(
            backup_dir=args.backup_dir,
            host=args.host,
            port=args.port,
            user=args.user,
            password=args.password,
            target_database=args.target_database,
            drop_after_verify=args.drop_after_verify,
        )
    else:
        result = restore_sqlite(args.backup_dir, args.target_db, args.target_memory_dir, force=args.force)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
