import random

import pytest
from pydantic import ValidationError

from ledger.event_types import AccountOpened, Deposited, TransferPosted
from ledger.events import Event
from ledger.projections import build_balances, events_from_store
from ledger.store import SQLiteLedger


def ev(seq, event_type, payload):
    """Test helper: Event with dummy hashes (projection ignores them)."""
    return Event(seq=seq, ts="t", event_type=event_type, payload=payload,
                 prev_hash="0" * 64, event_hash="0" * 64)


def test_hand_made_case():
    events = [
        ev(0, "AccountOpened", {"account_id": "A", "owner": "Sachi"}),
        ev(1, "AccountOpened", {"account_id": "B", "owner": "Riya"}),
        ev(2, "Deposited", {"account_id": "A", "amount": 1000}),
        ev(3, "TransferPosted", {"from_account": "A", "to_account": "B",
                                 "amount": 300, "idempotency_key": "k1"}),
    ]
    assert build_balances(events) == {"A": 700, "B": 300}


def test_20_random_events_match_expected():
    rng = random.Random(42)
    accounts = ["A", "B", "C", "D"]
    events, expected = [], {}

    for a in accounts:
        events.append(ev(len(events), "AccountOpened",
                         {"account_id": a, "owner": f"owner_{a}"}))
        expected[a] = 0

    for i in range(16):  # 4 opens + 16 = 20 events
        if rng.random() < 0.5:
            acc, amt = rng.choice(accounts), rng.randint(1, 500)
            events.append(ev(len(events), "Deposited",
                             {"account_id": acc, "amount": amt}))
            expected[acc] += amt
        else:
            src, dst = rng.sample(accounts, 2)
            amt = rng.randint(1, 50)
            events.append(ev(len(events), "TransferPosted",
                             {"from_account": src, "to_account": dst,
                              "amount": amt, "idempotency_key": f"k{i}"}))
            expected[src] -= amt
            expected[dst] += amt

    assert len(events) == 20
    assert build_balances(events) == expected


def test_validation_rejects_bad_events():
    with pytest.raises(ValidationError):
        Deposited(account_id="A", amount=-5)       # not > 0
    with pytest.raises(ValidationError):
        Deposited(account_id="A", amount=10.5)     # float
    with pytest.raises(ValidationError):
        Deposited(account_id="A", amount="100")    # string (strict)
    with pytest.raises(ValidationError):
        Deposited(account_id="A")                  # missing amount
    with pytest.raises(ValidationError):
        TransferPosted(from_account="A", to_account="A",
                       amount=5, idempotency_key="k")  # same account


def test_projection_from_sqlite_ledger(tmp_path):
    led = SQLiteLedger(f"sqlite:///{tmp_path / 't.db'}")
    led.append("AccountOpened", AccountOpened(account_id="A", owner="S").model_dump())
    led.append("Deposited", Deposited(account_id="A", amount=250).model_dump())
    assert build_balances(events_from_store(led)) == {"A": 250}
    assert led.verify_chain() is None