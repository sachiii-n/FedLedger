from sqlalchemy import Column, Integer, String, Text, create_engine, event
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class EventRow(Base):
    __tablename__ = "events"
    seq = Column(Integer, primary_key=True, autoincrement=False)  # we assign it
    ts = Column(String, nullable=False)
    type = Column(String, nullable=False)
    payload = Column(Text, nullable=False)          # canonical JSON string
    prev_hash = Column(String(64), nullable=False)
    event_hash = Column(String(64), nullable=False, unique=True)


TRIGGERS = [
    """
    CREATE TRIGGER IF NOT EXISTS events_no_update
    BEFORE UPDATE ON events
    BEGIN
        SELECT RAISE(ABORT, 'events is append-only: UPDATE blocked');
    END;
    """,
    """
    CREATE TRIGGER IF NOT EXISTS events_no_delete
    BEFORE DELETE ON events
    BEGIN
        SELECT RAISE(ABORT, 'events is append-only: DELETE blocked');
    END;
    """,
]


def make_engine(url: str = "sqlite:///fedledger.db"):
    engine = create_engine(url)

    # Take manual control of transactions so BEGIN IMMEDIATE works.
    # IMMEDIATE grabs the write lock at the start, so two appends
    # can never read the same prev_hash/seq (gotcha #4 in the plan).
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _record):
        dbapi_conn.isolation_level = None

    @event.listens_for(engine, "begin")
    def _on_begin(conn):
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def init_db(engine):
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        for ddl in TRIGGERS:
            conn.exec_driver_sql(ddl)