import json
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from retrieval.index import COLLECTION, embed, incident_text

incidents = json.loads(Path("data/incidents.json").read_text(encoding="utf-8"))
cases = json.loads(Path("evals/cases.json").read_text(encoding="utf-8"))

# In-memory index built from the base incidents only, so results are repeatable
client = QdrantClient(":memory:")
doc_vectors = embed([incident_text(i) for i in incidents], "RETRIEVAL_DOCUMENT")
client.create_collection(
    COLLECTION,
    vectors_config=VectorParams(size=len(doc_vectors[0]), distance=Distance.COSINE),
)
client.upsert(
    COLLECTION,
    [PointStruct(id=i["id"], vector=v, payload=i) for i, v in zip(incidents, doc_vectors)],
)

query_vectors = embed([c["log"] for c in cases], "RETRIEVAL_QUERY")

rows = []
for case, qv in zip(cases, query_vectors):
    hits = client.query_points(COLLECTION, query=qv, limit=3).points
    rows.append(
        {
            "expected": case["expected_id"],
            "ids": [h.payload["id"] for h in hits],
            "score": hits[0].score,
            "log": case["log"],
        }
    )

in_scope = [r for r in rows if r["expected"] is not None]
out_scope = [r for r in rows if r["expected"] is None]

top1 = sum(r["ids"][0] == r["expected"] for r in in_scope)
top3 = sum(r["expected"] in r["ids"] for r in in_scope)
print(f"In-scope cases: {len(in_scope)}   Out-of-scope cases: {len(out_scope)}")
print(f"Correct incident ranked first: {top1}/{len(in_scope)}")
print(f"Correct incident in top 3:     {top3}/{len(in_scope)}")

print("\nThreshold | correct answers | wrongly refused | wrongly answered (out-of-scope)")
for t in [0.55, 0.60, 0.65, 0.70, 0.75, 0.80]:
    correct = sum(r["score"] >= t and r["ids"][0] == r["expected"] for r in in_scope)
    refused = sum(r["score"] < t for r in in_scope)
    bad = sum(r["score"] >= t for r in out_scope)
    print(f"  {t:.2f}    |   {correct:>2}/{len(in_scope)}         |   {refused:>2}/{len(in_scope)}         |   {bad}/{len(out_scope)}")

print("\nMisses (correct incident not ranked first):")
for r in in_scope:
    if r["ids"][0] != r["expected"]:
        print(f"  expected {r['expected']}, got {r['ids']}: {r['log'][:70]}")

print("\nHighest out-of-scope scores:")
for r in sorted(out_scope, key=lambda r: -r["score"])[:3]:
    print(f"  {r['score']:.2f}  {r['log'][:70]}")

client.close()