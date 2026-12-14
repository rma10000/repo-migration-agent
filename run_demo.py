import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from backend.agent import run_migration
from backend.rag import index_knowledge_base
from backend.sandbox import SANDBOX_REPO, TEMPLATE_REPO

def reset_sandbox() -> None:
    if SANDBOX_REPO.exists():
        shutil.rmtree(SANDBOX_REPO, ignore_errors=True)
    SANDBOX_REPO.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(TEMPLATE_REPO, SANDBOX_REPO, dirs_exist_ok=True)

def main() -> None:
    reset_sandbox()
    print("1. Indexing runbooks & AST code chunks ->", index_knowledge_base(runbooks_dir="runbooks", code_dir=str(SANDBOX_REPO)))
    result = run_migration(run_id=f"demo-{uuid.uuid4().hex[:6]}")
    print(f"2. Migration finished -> Status: {result['status']} | Report: {result['report_path']}")

    frontend_proc = None
    frontend_dir = Path("frontend")
    if (frontend_dir / "package.json").exists():
        npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
        if not (frontend_dir / "node_modules").exists():
            print("3a. Installing frontend packages (first run only)...")
            subprocess.run([npm_cmd, "install"], cwd=frontend_dir, check=False)
        print("3b. Starting TypeScript PR Review UI at http://localhost:5173 ...")
        frontend_proc = subprocess.Popen([npm_cmd, "run", "dev"], cwd=frontend_dir)

    print("4. Starting FastAPI server at http://localhost:8000 (Press Ctrl+C to stop both)...")
    try:
        subprocess.run([sys.executable, "-m", "uvicorn", "backend.api:app", "--reload"], check=False)
    finally:
        if frontend_proc:
            frontend_proc.terminate()

if __name__ == "__main__":
    main()
