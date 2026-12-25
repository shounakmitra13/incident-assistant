from fastapi.testclient import TestClient

from agent.graph import MIN_SCORE, mask, route, verify
from app.main import app

client = TestClient(app)


def make_state(result):
    return {
        "matches": [{"score": 0.8, "incident": {"id": 1, "title": "Test incident"}}],
        "result": result,
    }


# ---- masking ----
def test_mask_removes_email_ip_and_password():
    out = mask({"raw_log": "user a.b@corp.com password=hunter2 from 10.2.3.4"})["log"]
    assert "a.b@corp.com" not in out
    assert "hunter2" not in out
    assert "10.2.3.4" not in out
    assert "[EMAIL]" in out and "[IP]" in out and "[SECRET]" in out


def test_mask_removes_bearer_token():
    out = mask({"raw_log": "Authorization: Bearer abc.def-123"})["log"]
    assert "abc.def-123" not in out


def test_mask_removes_long_tokens():
    out = mask({"raw_log": "key " + "x" * 40})["log"]
    assert "x" * 40 not in out


# ---- routing: weak matches must not reach the LLM ----
def test_route_refuses_weak_match():
    assert route({"top_score": MIN_SCORE - 0.01}) == "unsure"


def test_route_answers_strong_match():
    assert route({"top_score": MIN_SCORE + 0.05}) == "analyze"


# ---- verification: answers must cite real evidence ----
def test_verify_rejects_made_up_evidence():
    out = verify(make_state({"evidence_ids": [99], "confidence": "high"}))
    assert out["result"]["status"] == "not_sure"


def test_verify_rejects_low_confidence():
    out = verify(make_state({"evidence_ids": [1], "confidence": "low"}))
    assert out["result"]["status"] == "not_sure"


def test_verify_accepts_valid_evidence():
    out = verify(make_state({"evidence_ids": [1], "confidence": "high"}))
    assert out["result"]["status"] == "answered"


# ---- API input checks ----
def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_analyze_rejects_empty_log():
    assert client.post("/analyze", json={"log": ""}).status_code == 422


def test_analyze_rejects_huge_log():
    assert client.post("/analyze", json={"log": "x" * 6000}).status_code == 422


def test_feedback_requires_all_fields():
    assert client.post("/feedback", json={"log": "x"}).status_code == 422