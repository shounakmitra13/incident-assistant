import json
import os
import re
from typing import TypedDict

from dotenv import load_dotenv
from google.genai import types
from langgraph.graph import END, START, StateGraph
from qdrant_client import QdrantClient

from retrieval.index import COLLECTION, build_index, gemini, search
load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
MIN_SCORE = 0.70  # below this, we say "not sure" (tune this later with evals)

_client = None


def qdrant():
    global _client
    if _client is None:
        _client = QdrantClient(path="qdrant_data")
        if not _client.collection_exists(COLLECTION):
            build_index(_client)
    return _client

class State(TypedDict, total=False):
    raw_log: str
    log: str
    matches: list
    top_score: float
    result: dict


MASKS = [
    (r"[\w.+-]+@[\w-]+\.[\w.-]+", "[EMAIL]"),
    (r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[IP]"),
    (r"(?i)bearer\s+[\w.\-]+", "Bearer [TOKEN]"),
    (r"(?i)(password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S+", r"\1=[SECRET]"),
    (r"\b[A-Za-z0-9_\-]{32,}\b", "[LONG_TOKEN]"),
]


def mask(state: State):
    text = state["raw_log"]
    for pattern, repl in MASKS:
        text = re.sub(pattern, repl, text)
    return {"log": text}


def retrieve(state: State):
    hits = search(qdrant(), state["log"][:2000], k=3)
    matches = [{"score": h.score, "incident": h.payload} for h in hits]
    return {"matches": matches, "top_score": matches[0]["score"] if matches else 0.0}


def route(state: State):
    return "analyze" if state["top_score"] >= MIN_SCORE else "unsure"


def analyze(state: State):
    context = "\n\n".join(
        f"[ID {m['incident']['id']}] {m['incident']['title']}\n"
        f"Error: {m['incident']['error']}\n"
        f"Cause: {m['incident']['cause']}\n"
        f"Fix: {m['incident']['fix']}"
        for m in state["matches"]
    )
    prompt = f"""You are an incident assistant. Use ONLY the past incidents below as evidence.
If they do not explain the log, set confidence to "low".
Reply as JSON with keys: category (short string), likely_cause, suggested_fix,
evidence_ids (list of integer IDs you used), confidence ("high", "medium" or "low").

LOG:
{state['log'][:3000]}

PAST INCIDENTS:
{context}"""
    resp = gemini().models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json", temperature=0.2
        ),
    )
    return {"result": json.loads(resp.text)}


def verify(state: State):
    result = state["result"]
    valid_ids = {m["incident"]["id"] for m in state["matches"]}
    evidence = [i for i in result.get("evidence_ids", []) if i in valid_ids]
    if not evidence or result.get("confidence") == "low":
        return unsure(state)
    result["evidence_ids"] = evidence
    result["status"] = "answered"
    return {"result": result}


def unsure(state: State):
    return {
        "result": {
            "status": "not_sure",
            "message": "No past incident matches this log well enough. A person should look at it.",
            "closest_matches": [
                (m["incident"]["title"], round(m["score"], 2)) for m in state["matches"]
            ],
        }
    }


def build():
    g = StateGraph(State)
    g.add_node("mask", mask)
    g.add_node("retrieve", retrieve)
    g.add_node("analyze", analyze)
    g.add_node("verify", verify)
    g.add_node("unsure", unsure)
    g.add_edge(START, "mask")
    g.add_edge("mask", "retrieve")
    g.add_conditional_edges("retrieve", route, {"analyze": "analyze", "unsure": "unsure"})
    g.add_edge("analyze", "verify")
    g.add_edge("verify", END)
    g.add_edge("unsure", END)
    return g.compile()


if __name__ == "__main__":
    app = build()
    logs = [
        "sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached "
        "for user admin@corp.com password=hunter2 from 10.2.3.4",
        "Segmentation fault (core dumped) in libimage_render.so when opening PDF preview",
    ]
    for log in logs:
        out = app.invoke({"raw_log": log})
        print("\nMASKED LOG:", out["log"])
        print("RESULT:", json.dumps(out["result"], indent=2))
    qdrant().close()