import sqlite3, struct
from pathlib import Path
import sqlite_vec
import tree_sitter_python as tspython
from fastembed import TextEmbedding
from mcp.server.mcpserver import MCPServer
from tree_sitter import Language, Parser

mcp = MCPServer("rag-runbook-server")
DB_PATH = "state.db"
EMBEDDER = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
PY_PARSER = Parser(Language(tspython.language()))

def _serialize_f32(vector: list[float]) -> bytes:
    return struct.pack(f"{len(vector)}f", *vector)

def _get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.execute("CREATE TABLE IF NOT EXISTS doc_chunks (id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, section TEXT, content TEXT)")
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS doc_fts USING fts5(content, source, section)")
    conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS doc_vec USING vec0(embedding float[384])")
    return conn

def chunk_python_ast(source_path: Path) -> list[tuple[str, str]]:
    code_bytes = source_path.read_bytes()
    tree = PY_PARSER.parse(code_bytes)
    chunks = [
        (
            node.child_by_field_name("name").text.decode("utf-8") if node.child_by_field_name("name") else node.type,
            code_bytes[node.start_byte : node.end_byte].decode("utf-8"),
        )
        for node in tree.root_node.children
        if node.type in ("function_definition", "class_definition")
    ]
    return chunks or [("module", code_bytes.decode("utf-8"))]

def chunk_markdown(md_path: Path) -> list[tuple[str, str]]:
    chunks = []
    for sec in md_path.read_text(encoding="utf-8").split("\n## "):
        lines = sec.strip().splitlines()
        if lines:
            heading = lines[0].lstrip("# ").strip().lower().replace(" ", "-")
            chunks.append((heading, sec.strip()))
    return chunks

@mcp.tool()
def index_knowledge_base(runbooks_dir: str = "runbooks", code_dir: str = ".sandbox/legacy_service") -> str:
    conn = _get_db()
    conn.executescript("DELETE FROM doc_chunks; DELETE FROM doc_fts; DELETE FROM doc_vec;")
    records = [
        (str(f), sec, txt)
        for f in Path(runbooks_dir).glob("*.md")
        for sec, txt in chunk_markdown(f)
    ] + [
        (str(f), sym, txt)
        for f in Path(code_dir).rglob("*.py")
        for sym, txt in chunk_python_ast(f)
    ]
    if not records:
        return "No files found to index."

    for (source, section, content), emb in zip(records, EMBEDDER.embed([r[2] for r in records])):
        row_id = conn.execute("INSERT INTO doc_chunks (source, section, content) VALUES (?, ?, ?)", (source, section, content)).lastrowid
        conn.execute("INSERT INTO doc_fts (rowid, content, source, section) VALUES (?, ?, ?, ?)", (row_id, content, source, section))
        conn.execute("INSERT INTO doc_vec (rowid, embedding) VALUES (?, ?)", (row_id, _serialize_f32(emb.tolist())))

    conn.commit()
    conn.close()
    return f"Indexed {len(records)} AST/Markdown chunks into {DB_PATH}."

@mcp.tool()
def search_runbooks(query: str, top_k: int = 3) -> list[dict[str, str]]:
    conn = _get_db()
    q_vec = next(EMBEDDER.embed([query])).tolist()
    vec_rows = conn.execute(
        "SELECT c.source, c.section, c.content FROM doc_vec v JOIN doc_chunks c ON c.id = v.rowid WHERE v.embedding MATCH ? AND k = ?",
        (_serialize_f32(q_vec), top_k),
    ).fetchall()

    safe_fts = " OR ".join(w for w in query.split() if w.isalnum())
    fts_rows = conn.execute("SELECT source, section, content FROM doc_fts WHERE doc_fts MATCH ? LIMIT ?", (safe_fts, top_k)).fetchall() if safe_fts else []
    conn.close()

    seen, results = set(), []
    for source, section, content in [*vec_rows, *fts_rows]:
        cite = f"{source}#{section}"
        if cite not in seen:
            seen.add(cite)
            results.append({"citation": cite, "content": content})
    return results[:top_k]
