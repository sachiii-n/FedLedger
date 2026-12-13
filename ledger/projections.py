import json

from .event_types import EVENT_MODELS, parse_event
from .events import Event


def apply_event(balances: dict, event: Event) -> None:
    """Apply ONE event to the balances dict (in place)."""
    if event.event_type not in EVENT_MODELS:
        return  # later event types (FraudScored, ModelUpdated) don't affect balances

    ev = parse_event(event.event_type, event.payload)

    if event.event_type == "AccountOpened":
        if ev.account_id in balances:
            raise ValueError(f"account {ev.account_id} already exists")
        balances[ev.account_id] = 0

    elif event.event_type == "Deposited":
        if ev.account_id not in balances:
            raise ValueError(f"unknown account {ev.account_id}")
        balances[ev.account_id] += ev.amount

    elif event.event_type == "TransferPosted":
        for acc in (ev.from_account, ev.to_account):
            if acc not in balances:
                raise ValueError(f"unknown account {acc}")
        # Funds check comes on Day 6. Day 5 just folds correctly.
        balances[ev.from_account] -= ev.amount
        balances[ev.to_account] += ev.amount


def build_balances(events) -> dict:
    """Fold over Event objects, in order, starting from empty."""
    balances: dict = {}
    for event in events:
        apply_event(balances, event)
    return balances


def events_from_store(ledger) -> list:
    """Adapter: turn SQLiteLedger rows into Event dataclass objects."""
    return [
        Event(
            seq=r.seq,
            ts=r.ts,
            event_type=r.type,  # DB column is named `type`
            payload=json.loads(r.payload),
            prev_hash=r.prev_hash,
            event_hash=r.event_hash,
        )
        for r in ledger.all_events()
    ]