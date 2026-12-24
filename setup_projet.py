from pathlib import Path

folders = ["app", "agent", "retrieval", "ui", "data", "evals", "tests"]

for folder in folders:
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / "__init__.py").touch()

Path("requirements.txt").write_text("google-genai\nqdrant-client\npython-dotenv\n")
Path(".env").touch()

print("Project structure created")