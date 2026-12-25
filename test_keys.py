import os
from dotenv import load_dotenv
from google import genai
from qdrant_client import QdrantClient

load_dotenv()

gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
next(iter(gemini.models.list()))
print("Gemini OK")

qdrant = QdrantClient(path="qdrant_data")
qdrant.get_collections()
print("Qdrant (local) OK")
qdrant.close()
