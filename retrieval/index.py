import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

load_dotenv()

COLLECTION = "incidents"
DATA = Path("data/incidents.json")

_gemini = None
_model = None


def gemini():
    global _gemini
    if _gemini is None:
        _gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _gemini


def embed_model():
    """Pick an available Gemini embedding model, preferring gemini-embedding."""
    global _model
    if _model is None:
        names = [m.name for m in gemini().models.list() if "embed" in m.name.lower()]
        preferred = [n for n in names if "gemini-embedding" in n]
        _model = (preferred or names)[0]
        print("Using embedding model:", _model)
    return _model


def embed(texts, task):
    result = gemini().models.embed_content(
        model=embed_model(),
        contents=texts,
        config=types.EmbedContentConfig(task_type=task),
    )
    return [e.values for e in result.embeddings]


def incident_text(i):
    return f"{i['title']}. {i['error']}. {i['symptoms']}"


def build_index(client):
    incidents = json.loads(DATA.read_text(encoding="utf-8"))
    approved = Path("data/approved.json")
    if approved.exists():
        incidents += json.loads(approved.read_text(encoding="utf-8"))
    vectors = embed([incident_text(i) for i in incidents], "RETRIEVAL_DOCUMENT")
    if client.collection_exists(COLLECTION):
        client.delete_collection(COLLECTION)
    client.create_collection(
        COLLECTION,
        vectors_config=VectorParams(size=len(vectors[0]), distance=Distance.COSINE),
    )
    points = [
        PointStruct(id=n, vector=v, payload=i)
        for n, (i, v) in enumerate(zip(incidents, vectors))
    ]
    client.upsert(COLLECTION, points)
    return len(points)

def search(client, query, k=3):
    vector = embed([query], "RETRIEVAL_QUERY")[0]
    return client.query_points(COLLECTION, query=vector, limit=k).points


if __name__ == "__main__":
    client = QdrantClient(path="qdrant_data")
    print("Indexed", build_index(client), "incidents")

    tests = [
        "sqlalchemy QueuePool limit reached, requests timing out",
        "container killed exit code 137 memory keeps growing",
        "users get logged out, JWT token used before issued",
    ]
    for q in tests:
        print("\nQUERY:", q)
        for hit in search(client, q):
            print(f"  {hit.score:.2f}  {hit.payload['title']}")

    client.close()