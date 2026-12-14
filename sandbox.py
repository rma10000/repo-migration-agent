import hashlib, os, subprocess, sys
from pathlib import Path
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("git-sandbox-server")
TEMPLATE_REPO = Path("examples/legacy_service")
SANDBOX_REPO = Path(".sandbox/legacy_service")
ALLOWED_ROOT = SANDBOX_REPO.resolve()

def assert_safe_path(target_path: str) -> Path:
    resolved = Path(target_path).resolve()
    if ALLOWED_ROOT not in resolved.parents and resolved != ALLOWED_ROOT:
        raise PermissionError(f"Blocked path outside sandbox: {target_path}")
    if resolved.name.startswith(".env") or ".git" in resolved.parts:
        raise PermissionError(f"Blocked protected file: {resolved.name}")
    return resolved

def snapshot_tree_hashes(repo_dir: str = str(SANDBOX_REPO)) -> dict[str, str]:
    safe_dir = assert_safe_path(repo_dir)
    return {
        str(p.relative_to(safe_dir)): hashlib.sha256(p.read_bytes()).hexdigest()[:16]
        for p in sorted(safe_dir.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts
    }

def verify_only_allowed_changed(before: dict[str, str], after: dict[str, str], allowed_file: str) -> tuple[bool, str]:
    modified = [f for f in sorted(set(before) | set(after)) if before.get(f) != after.get(f)]
    unauthorized = [f for f in modified if f != allowed_file]
    if unauthorized:
        return False, f"File check failed: unexpected files changed: {unauthorized}"
    return True, f"File check passed: only '{allowed_file}' changed ({after.get(allowed_file, 'deleted')})."

@mcp.tool()
def apply_code_patch(file_path: str, updated_code: str) -> str:
    safe_file = assert_safe_path(file_path)
    safe_file.write_text(updated_code, encoding="utf-8")
    return f"Updated {safe_file.name}."

@mcp.tool()
def run_sandbox_tests(repo_dir: str = str(SANDBOX_REPO)) -> dict[str, str | bool]:
    safe_dir = assert_safe_path(repo_dir)
    env = {**os.environ, "PYTHONPATH": str(safe_dir)}
    proc = subprocess.run([sys.executable, "-m", "pytest", str(safe_dir), "-q"], capture_output=True, text=True, env=env, check=False)
    return {"passed": proc.returncode == 0, "output": (proc.stdout + "\n" + proc.stderr).strip()}

@mcp.tool()
def rollback_sandbox(file_path: str, original_code: str) -> str:
    safe_file = assert_safe_path(file_path)
    safe_file.write_text(original_code, encoding="utf-8")
    return f"Reverted {safe_file.name} to original code."
