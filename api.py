from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from backend.agent import apply_human_decision, get_db

app = FastAPI(title="Repo Migration Agent API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

class ApprovalDecision(BaseModel):
    approved: bool
    reviewer: str = "local-engineer"

@app.get("/api/runs/latest")
def get_latest_run():
    conn = get_db()
    row = conn.execute("SELECT * FROM audit_runs ORDER BY updated_at DESC LIMIT 1").fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="No runs found. Run `python run_demo.py` first.")
    data = dict(row)
    report_file = Path(data["report_path"])
    data["report_text"] = report_file.read_text(encoding="utf-8") if report_file.exists() else ""
    return data

@app.post("/api/runs/{run_id}/decision")
def submit_decision(run_id: str, decision: ApprovalDecision):
    try:
        return {**apply_human_decision(run_id, decision.approved), "reviewer": decision.reviewer}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
