from fastapi import FastAPI, Request, HTTPException
import os
from .github_client import process_pull_request

app = FastAPI(title="Code Review Agent")

@app.post("/webhook")
async def github_webhook(request: Request):
    event = request.headers.get("x-github-event")
    if event == "ping":
        return {"msg": "pong"}
    if event != "pull_request":
        return {"msg": "Ignored non-PR event"}
    payload = await request.json()
    action = payload.get("action")
    if action not in ["opened", "synchronize"]:
        return {"msg": f"Ignored PR action: {action}"}
    pr_data = payload.get("pull_request")
    if not pr_data:
        raise HTTPException(status_code=400, detail="Missing pull_request data")
    repo_name = payload["repository"]["full_name"]
    pr_number = pr_data["number"]
    try:
        await process_pull_request(repo_name, pr_number)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"msg": "Review completed"}

@app.get("/health")
def health():
    return {"status": "ok"}
