import sqlite3
import pytest
from sqlalchemy.exc import DatabaseError

from ledger.store import SQLiteLedger


@pytest.fixture
def db_url(tmp_path):
    return f"sqlite:///{tmp_path / 'test.db'}"


def fill(led, n=5):
    for i in range(n):
        led.append("Deposited", {"account": "A", "amount": 100 + i})


def test_update_blocked(db_url):
    led = SQLiteLedger(db_url)
    fill(led)
    with pytest.raises(DatabaseError):
        with led.engine.begin() as conn:
            conn.exec_driver_sql("UPDATE events SET payload='{}' WHERE seq=1")


def test_delete_blocked(db_url):
    led = SQLiteLedger(db_url)
    fill(led)
    with pytest.raises(DatabaseError):
        with led.engine.begin() as conn:
            conn.exec_driver_sql("DELETE FROM events WHERE seq=1")


def test_chain_verifies_after_restart(db_url):
    fill(SQLiteLedger(db_url), 10)
    led2 = SQLiteLedger(db_url)          # simulates a restart
    assert len(led2.all_events()) == 10
    assert led2.verify_chain() is None
    led2.append("Deposited", {"account": "A", "amount": 1})  # keeps chaining
    assert led2.verify_chain() is None


def test_tamper_detected_when_triggers_bypassed(db_url):
    led = SQLiteLedger(db_url)
    fill(led, 6)
    raw = sqlite3.connect(db_url.replace("sqlite:///", ""))
    raw.execute("DROP TRIGGER events_no_update")      # attacker w/ file access
    raw.execute("UPDATE events SET payload='{\"account\": \"A\", \"amount\": 999999}' WHERE seq=3")
    raw.commit()
    raw.close()
    assert SQLiteLedger(db_url).verify_chain() == 3