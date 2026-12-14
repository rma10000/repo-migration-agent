from pydantic import BaseModel, validator

class PaymentEvent(BaseModel):
    event_id: str
    amount_gbp: float

    @validator("amount_gbp")
    def amount_must_be_positive(cls, v):
        if v <= 0:
            raise ValueError("amount_gbp must be positive")
        return v

def serialize_event(event: PaymentEvent) -> dict:
    return event.dict(by_alias=True)
