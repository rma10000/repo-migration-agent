from models import PaymentEvent, serialize_event

def test_serialize_event():
    evt = PaymentEvent(event_id="evt_123", amount_gbp=49.99)
    assert serialize_event(evt) == {"event_id": "evt_123", "amount_gbp": 49.99}
