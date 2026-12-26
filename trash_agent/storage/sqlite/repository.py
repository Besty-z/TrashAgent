import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ...core.events import EventType
from ...core.records import StoredEvent


class SqliteEventRepository:
    """SQLite 事件仓储。

    同步 SQLite 调用放入线程，避免阻塞事件循环；仓储协议保持稳定，
    后续 MySQL 只需实现同一组方法，不改变 services 或 agents。
    """

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    async def initialize(self) -> None:
        await asyncio.to_thread(self._initialize)

    def _initialize(self) -> None:
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._database_path)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS event_records (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    correlation_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    document TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_event_records_correlation
                ON event_records(correlation_id, occurred_at);
                """
            )
            connection.commit()

    async def add(self, item: StoredEvent) -> StoredEvent:
        return await asyncio.to_thread(self._add, item)

    def _add(self, item: StoredEvent) -> StoredEvent:
        document = json.dumps(item.document, ensure_ascii=False, separators=(",", ":"))
        with closing(sqlite3.connect(self._database_path)) as connection:
            with connection:
                # 事件重放可能产生重复 ID，幂等写入避免重复记录。
                connection.execute(
                    """
                    INSERT OR IGNORE INTO event_records
                    (event_id, event_type, correlation_id, occurred_at, document)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        str(item.event_id),
                        item.event_type.value,
                        str(item.correlation_id),
                        item.occurred_at.isoformat(),
                        document,
                    ),
                )
        return item

    async def get(self, item_id: UUID) -> StoredEvent | None:
        row = await asyncio.to_thread(self._get, item_id)
        return self._to_record(row)

    def _get(self, item_id: UUID) -> sqlite3.Row | None:
        with closing(sqlite3.connect(self._database_path)) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(
                "SELECT * FROM event_records WHERE event_id = ?",
                (str(item_id),),
            ).fetchone()

    async def list_by_correlation(
        self,
        correlation_id: UUID,
        *,
        limit: int = 100,
    ) -> list[StoredEvent]:
        if limit <= 0:
            return []
        rows = await asyncio.to_thread(
            self._list_by_correlation,
            correlation_id,
            limit,
        )
        return [self._to_record(row) for row in rows]

    def _list_by_correlation(
        self,
        correlation_id: UUID,
        limit: int,
    ) -> list[sqlite3.Row]:
        with closing(sqlite3.connect(self._database_path)) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(
                """
                SELECT * FROM event_records
                WHERE correlation_id = ?
                ORDER BY occurred_at, rowid
                LIMIT ?
                """,
                (str(correlation_id), limit),
            ).fetchall()

    @staticmethod
    def _to_record(row: sqlite3.Row | None) -> StoredEvent | None:
        if row is None:
            return None
        return StoredEvent(
            event_id=UUID(row["event_id"]),
            event_type=EventType(row["event_type"]),
            correlation_id=UUID(row["correlation_id"]),
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
            document=json.loads(row["document"]),
        )
