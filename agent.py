import difflib, hashlib, os, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from groq import Groq
from backend.rag import search_runbooks
from backend.sandbox import (
    SANDBOX_REPO, apply_code_patch, rollback_sandbox,
    run_sandbox_tests, snapshot_tree_hashes, verify_only_allowed_changed,
)

load_dotenv()
DB_PATH, MODEL = "state.db", "openai/gpt-oss-120b"
MAX_RETRIES = 3
TARGET_FILE = str(SANDBOX_REPO / "models.py")

DEMO_V1_BAD = (
    "from pydantic import BaseModel, field_validator\n"
    "class PaymentEvent(BaseModel):\n    event_id: str\n    amount_gbp: float\n"
    "def serialize_event(event: PaymentEvent) -> dict:\n"
    "    return event.model_dump(invalid_flag=True)\n"
)
DEMO_V2_FIXED = DEMO_V1_BAD.replace("invalid_flag=True", "by_alias=True, mode='json'")

def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS llm_cache (hash TEXT PRIMARY KEY, response TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit_runs (
            run_id TEXT PRIMARY KEY, target_repo TEXT, branch_name TEXT, status TEXT,
            proposed_diff TEXT, check_summary TEXT, report_path TEXT, original_code TEXT,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
    """)
    return conn

def _call_llm(system_prompt: str, user_prompt: str) -> tuple[str, bool]:
    if os.getenv("DEMO_MODE", "auto").lower() == "true" or not os.getenv("GROQ_API_KEY"):
        is_retry = "TypeError" in user_prompt or "AssertionError" in user_prompt
        return (DEMO_V2_FIXED if is_retry else DEMO_V1_BAD), False

    conn = get_db()
    key = hashlib.sha256(f"{MODEL}:{system_prompt}:{user_prompt}".encode()).hexdigest()
    if row := conn.execute("SELECT response FROM llm_cache WHERE hash = ?", (key,)).fetchone():
        conn.close()
        return row["response"], True

    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    res = client.chat.completions.create(
        model=MODEL, temperature=0.0,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
    )
    text = (res.choices[0].message.content or "").strip().removeprefix("```python").removesuffix("```").strip()
    conn.execute("INSERT OR REPLACE INTO llm_cache VALUES (?, ?)", (key, text))
    conn.commit()
    conn.close()
    return text, False

def _write_report(run_id: str, repo: str, branch: str, status: str, attempts: list[dict[str, Any]], check_summary: str) -> str:
    Path("reports").mkdir(parents=True, exist_ok=True)
    path = Path("reports") / f"migration_report_{branch.replace('/', '_')}_{run_id[:8]}.txt"
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines = [
        "=" * 72, f"DEPENDENCY MIGRATION REPORT | Run ID: {run_id}", "=" * 72,
        f"Timestamp : {ts}", f"Target    : {repo} ({branch})",
        f"Status    : {status} (Attempts: {len(attempts)}/{MAX_RETRIES})",
        f"Checks    : {check_summary}", "-" * 72,
    ]
    for idx, a in enumerate(attempts, 1):
        lines.extend([f"[Attempt {idx}] -> {'PASSED' if a['passed'] else 'FAILED'}", f"  Change : {a['action']}", f"  Guide  : {a['rag_citation']}"])
        if not a["passed"]:
            lines.append(f"  Error  : {a['error']}")
    lines.extend(["-" * 72, "READY FOR REVIEW: Approve in the PR Review Screen to commit.", "=" * 72])
    path.write_text("\n".join(lines), encoding="utf-8")
    return str(path)

def run_migration(run_id: str, target_repo: str = str(SANDBOX_REPO), branch: str = "chore/migrate-pydantic-v2") -> dict[str, Any]:
    pre_hashes = snapshot_tree_hashes(target_repo)
    original_code = Path(TARGET_FILE).read_text(encoding="utf-8")
    hits = search_runbooks("Pydantic v2 model_dump field_validator serialization", top_k=2)
    rag_context = "\n\n".join(h["content"] for h in hits) if hits else "Use Pydantic v2 model_dump()."
    rag_citation = hits[0]["citation"] if hits else "runbooks/pydantic_v1_to_v2.md"

    attempts, last_error, diff, passed = [], "", "", False
    for attempt_num in range(1, MAX_RETRIES + 1):
        updated_code, cache_hit = _call_llm(
            "Upgrade this Python code using only the provided migration guide. Return valid Python code only.",
            f"GUIDE:\n{rag_context}\n\nPREVIOUS PYTEST ERROR:\n{last_error or 'None'}\n\nCODE:\n{original_code}",
        )
        apply_code_patch(TARGET_FILE, updated_code)
        test_res = run_sandbox_tests(target_repo)
        passed = bool(test_res["passed"])
        last_error = "" if passed else str(test_res["output"])
        diff = "\n".join(difflib.unified_diff(original_code.splitlines(), updated_code.splitlines(), "a/models.py", "b/models.py", lineterm=""))
        attempts.append({"attempt": attempt_num, "action": f"Updated models.py (cached={cache_hit})", "passed": passed, "error": last_error, "rag_citation": rag_citation})
        if passed:
            break

    if not passed:
        rollback_sandbox(TARGET_FILE, original_code)
        status, check_summary = "FAILED", "Reverted changes after 3 failed pytest runs."
    else:
        ok, hash_msg = verify_only_allowed_changed(pre_hashes, snapshot_tree_hashes(target_repo), "models.py")
        if not ok:
            rollback_sandbox(TARGET_FILE, original_code)
            status, check_summary = "FAILED", hash_msg
        else:
            status, check_summary = "READY_FOR_REVIEW", f"All tests passed. {hash_msg}"

    report_path = _write_report(run_id, target_repo, branch, status, attempts, check_summary)
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO audit_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
        (run_id, target_repo, branch, status, diff, check_summary, report_path, original_code),
    )
    conn.commit()
    conn.close()
    return {"run_id": run_id, "status": status, "report_path": report_path, "diff": diff}

def apply_human_decision(run_id: str, approved: bool) -> dict[str, str]:
    conn = get_db()
    row = conn.execute("SELECT original_code FROM audit_runs WHERE run_id = ?", (run_id,)).fetchone()
    if not row:
        conn.close()
        raise ValueError("Run ID not found")
    if not approved and row["original_code"]:
        rollback_sandbox(TARGET_FILE, row["original_code"])
    new_status = "APPROVED" if approved else "REJECTED"
    conn.execute("UPDATE audit_runs SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE run_id = ?", (new_status, run_id))
    conn.commit()
    conn.close()
    return {"run_id": run_id, "status": new_status}
