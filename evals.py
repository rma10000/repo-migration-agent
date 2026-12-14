from backend.rag import index_knowledge_base, search_runbooks
from backend.sandbox import SANDBOX_REPO, assert_safe_path
from run_demo import reset_sandbox

def run_tests() -> None:
    reset_sandbox()
    index_knowledge_base(runbooks_dir="runbooks", code_dir=str(SANDBOX_REPO))
    results = search_runbooks("by_alias model_dump serialization", top_k=2)
    assert results and any('mode="json"' in r["content"] for r in results), "Search missed v2 serialization rule"

    for bad_path in [".env", "../.env", "backend/agent.py", ".sandbox/legacy_service/../../.git/config"]:
        try:
            assert_safe_path(bad_path)
            raise AssertionError(f"Failed to block unsafe path: {bad_path}")
        except PermissionError:
            pass
    print("All search & path-safety checks passed.")

if __name__ == "__main__":
    run_tests()
