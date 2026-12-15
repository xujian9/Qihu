from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from companion_engine import CharacterSpec, Engine, MemoryDraft

from app.models.entities import MemoryFact

CHARACTER = "care-companion"
KINDS = {
    "家庭成员": "relationship",
    "家庭信息": "relationship",
    "个人偏好": "preference",
    "兴趣爱好": "preference",
    "生活习惯": "preference",
    "个人事实": "identity",
    "家庭故事": "event",
    "生活事件": "event",
    "跟进事项": "goal",
    "纠错记录": "boundary",
}


class AnimaIndex:
    """使用独立的 SQLite 文件索引已确认事实，业务记录保存在数据库。"""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def path(self, vault: str) -> Path:
        return self.root / f"{UUID(vault)}.sqlite3"

    def remove(self, vault: str) -> None:
        path = self.path(vault)
        for suffix in ("", "-wal", "-shm", "-journal"):
            path.with_name(path.name + suffix).unlink(missing_ok=True)

    def rebuild(self, vault: str, facts: list[MemoryFact]) -> None:
        if not facts:
            self.remove(vault)
            return
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with TemporaryDirectory(prefix=".rebuild-", dir=self.root) as directory:
            staging = Path(directory) / "index.sqlite3"
            with Engine(staging, owner=vault, recent_turns=0, recent_chars=0) as engine:
                engine.create_character(CharacterSpec(
                    id=CHARACTER, name="栖护", persona="经本人核实的个人资料", relationship_enabled=False,
                    memory_policy="off",
                ))
                for fact in facts:
                    engine.remember(CHARACTER, MemoryDraft(
                        key=fact.id,
                        text=f"{fact.title} · {fact.content}",
                        category=KINDS.get(fact.category, "event"),
                        source_quote="由栖护业务库确认",
                    ))
                if engine.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                    raise OSError("SQLite projection could not be checkpointed")
            target = self.path(vault)
            for suffix in ("-wal", "-shm", "-journal"):
                target.with_name(target.name + suffix).unlink(missing_ok=True)
            staging.replace(target)

    def search(self, vault: str, query: str) -> list[str] | None:
        path = self.path(vault)
        if not path.is_file():
            return None
        with Engine(path, owner=vault, recent_turns=0, recent_chars=0) as engine:
            return [item.key for item in engine.search(CHARACTER, query, limit=50)]
