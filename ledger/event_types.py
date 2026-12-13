from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Event(BaseModel):
    # frozen = immutable after creation, extra="forbid" = reject unknown fields
    model_config = ConfigDict(frozen=True, extra="forbid")


class AccountOpened(_Event):
    account_id: str = Field(min_length=1)
    owner: str = Field(min_length=1)


class Deposited(_Event):
    account_id: str = Field(min_length=1)
    amount: int = Field(gt=0, strict=True)  # paise; strict rejects 10.0 and "10"


class TransferPosted(_Event):
    from_account: str = Field(min_length=1)
    to_account: str = Field(min_length=1)
    amount: int = Field(gt=0, strict=True)
    idempotency_key: str = Field(min_length=1)

    @model_validator(mode="after")
    def _different_accounts(self):
        if self.from_account == self.to_account:
            raise ValueError("from_account and to_account must differ")
        return self


EVENT_MODELS = {
    "AccountOpened": AccountOpened,
    "Deposited": Deposited,
    "TransferPosted": TransferPosted,
}


def parse_event(event_type: str, payload: dict) -> _Event:
    """Validate a payload against its event type. Raises ValidationError / KeyError."""
    return EVENT_MODELS[event_type].model_validate(payload)