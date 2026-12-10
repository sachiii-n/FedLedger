import json

from sqlalchemy import insert, select

from .db import EventRow, make_engine, init_db
from .hashing import canonical_json, compute_hash, GENESIS_HASH, utc_now_iso


class SQLiteLedger:
    def __init__(self, url: str = "sqlite:///fedledger.db"):
        self.engine = make_engine(url)
        init_db(self.engine)

    def append(self, type: str, payload: dict) -> dict:
        ts = utc_now_iso()
        # One transaction: read tip + insert. Commits on exit, rolls back on error.
        with self.engine.begin() as conn:
            tip = conn.execute(
                select(EventRow.seq, EventRow.event_hash)
                .order_by(EventRow.seq.desc())
                .limit(1)
            ).first()
            seq = 0 if tip is None else tip.seq + 1
            prev_hash = GENESIS_HASH if tip is None else tip.event_hash

            event_hash = compute_hash(seq, prev_hash, type, payload, ts)

            conn.execute(
                insert(EventRow).values(
                    seq=seq,
                    ts=ts,
                    type=type,
                    payload=canonical_json(payload),
                    prev_hash=prev_hash,
                    event_hash=event_hash,
                )
            )
        return {
            "seq": seq,
            "ts": ts,
            "type": type,
            "payload": payload,
            "prev_hash": prev_hash,
            "event_hash": event_hash,
        }

    def all_events(self) -> list:
        with self.engine.connect() as conn:
            return conn.execute(select(EventRow).order_by(EventRow.seq)).all()

    def verify_chain(self):
        """Return None if the chain is valid, else the first bad seq."""
        prev = GENESIS_HASH
        for row in self.all_events():
            expected = compute_hash(
                row.seq, prev, row.type, json.loads(row.payload), row.ts
            )
            if row.prev_hash != prev or row.event_hash != expected:
                return row.seq
            prev = row.event_hash
        return None