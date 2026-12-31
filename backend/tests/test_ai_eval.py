"""The live eval's own scoring: it must not credit a model for canned or invented answers."""

from evals.ai_eval import Usage, never_mentions, real_reply

from app.services.ai_coach_chat import FALLBACK_REPLY


def test_fallback_or_empty_reply_is_a_failure():
    assert real_reply(200, {"message": FALLBACK_REPLY})
    assert real_reply(200, {"message": " "})
    assert real_reply(200, {"message": "Ali is overdue."}) is None


def test_never_mentions_catches_invented_clients():
    check = never_mentions("Sara")
    assert check(200, {"message": "You coach Sara."})
    assert check(200, {"message": "You have no clients yet."}) is None


def test_cost_prefers_provider_billing_over_price_table():
    u = Usage(calls=1, billed_calls=1, billed_usd=0.5, by_model={"m": [1_000_000, 0]})
    assert u.cost({"m": (1.0, 1.0)}) == 0.5
    u.billed_calls = 0
    assert u.cost({"m": (1.0, 1.0)}) == 1.0
    assert u.cost({}) is None
