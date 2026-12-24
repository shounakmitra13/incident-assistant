import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from qdrant_client.models import PointStruct

from agent.graph import build, mask, qdrant
from retrieval.index import COLLECTION, embed, incident_text

app = FastAPI(title="Incident Assistant")
graph = build()
APPROVED = Path("data/approved.json")


class AnalyzeRequest(BaseModel):
    log: str = Field(min_length=1, max_length=5000)


class Feedback(BaseModel):
    log: str = Field(min_length=1, max_length=5000)
    title: str = Field(min_length=1, max_length=200)
    cause: str = Field(min_length=1, max_length=1000)
    fix: str = Field(min_length=1, max_length=1000)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    try:
        out = graph.invoke({"raw_log": req.log})
    except Exception as e:
        print("Analyze failed:", repr(e))
        raise HTTPException(
            status_code=503,
            detail="The AI service is busy or its free limit was reached. Please try again later.",
        )
    return {
        "masked_log": out["log"],
        "result": out["result"],
        "matches": [
            {
                "id": m["incident"]["id"],
                "title": m["incident"]["title"],
                "cause": m["incident"]["cause"],
                "fix": m["incident"]["fix"],
                "score": round(m["score"], 2),
            }
            for m in out["matches"]
        ],
    }


@app.post("/feedback")
def feedback(fb: Feedback):
    approved = json.loads(APPROVED.read_text("utf-8")) if APPROVED.exists() else []
    new_id = 1000 + len(approved)
    incident = {
        "id": new_id,
        "title": fb.title,
        "error": mask({"raw_log": fb.log})["log"][:500],
        "symptoms": "Approved by an engineer",
        "cause": fb.cause,
        "fix": fb.fix,
        "source": "approved",
    }
    try:
        vector = embed([incident_text(incident)], "RETRIEVAL_DOCUMENT")[0]
    except Exception as e:
        print("Feedback failed:", repr(e))
        raise HTTPException(status_code=503, detail="Could not save right now. Please try again later.")
    qdrant().upsert(COLLECTION, [PointStruct(id=new_id, vector=vector, payload=incident)])
    approved.append(incident)
    APPROVED.write_text(json.dumps(approved, indent=2), encoding="utf-8")
    return {"saved": True, "id": new_id}