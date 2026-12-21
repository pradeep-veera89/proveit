from fastapi import FastAPI

app = FastAPI(title="ProveIt")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
