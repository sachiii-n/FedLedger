import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import Integer, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

GENESIS_HASH = "0" * 64


class Base(DeclarativeBase):
    pass


class EventRow(Base):
    __tablename__ = "events"
    seq: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[str] = mapped_column(String)
    type: Mapped[str] = mapped_column(String)
    payload: Mapped[str] = mapped_column(String)  # JSON text
    prev_hash: Mapped[str] = mapped_column(String)
    event_hash: Mapped[str] = mapped_column(String)


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def compute_hash(seq: int, ts: str, type_: str, payload: dict, prev_hash: str) -> str:
    body = canonical(
        {"seq": seq, "ts": ts, "type": type_, "payload": payload, "prev_hash": prev_hash}
    )
    return hashlib.sha256(body.encode()).hexdigest()


TRIGGERS = [
    "CREATE TRIGGER IF NOT EXISTS no_update_events BEFORE UPDATE ON events "
    "BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;",
    "CREATE TRIGGER IF NOT EXISTS no_delete_events BEFORE DELETE ON events "
    "BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;",
]


class SQLiteLedger:
    def __init__(self, url: str = "sqlite:///ledger.db"):
        self.engine = create_engine(url)
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as conn:
            for sql in TRIGGERS:
                conn.exec_driver_sql(sql)

    def append(self, event_type: str, payload: dict, ts: str | None = None) -> EventRow:
        ts = ts or datetime.now(timezone.utc).isoformat()
        with Session(self.engine, expire_on_commit=False) as session:
            with session.begin():
                last = session.scalars(
                    select(EventRow).order_by(EventRow.seq.desc()).limit(1)
                ).first()
                seq = 1 if last is None else last.seq + 1
                prev_hash = GENESIS_HASH if last is None else last.event_hash
                row = EventRow(
                    seq=seq,
                    ts=ts,
                    type=event_type,
                    payload=canonical(payload),
                    prev_hash=prev_hash,
                    event_hash=compute_hash(seq, ts, event_type, payload, prev_hash),
                )
                session.add(row)
            return row

    def all_events(self) -> list[EventRow]:
        with Session(self.engine, expire_on_commit=False) as session:
            return list(session.scalars(select(EventRow).order_by(EventRow.seq)))

    def verify_chain(self) -> bool:
        expected_prev = GENESIS_HASH
        for r in self.all_events():
            if r.prev_hash != expected_prev:
                return False
            if r.event_hash != compute_hash(
                r.seq, r.ts, r.type, json.loads(r.payload), r.prev_hash
            ):
                return False
            expected_prev = r.event_hash
        return True