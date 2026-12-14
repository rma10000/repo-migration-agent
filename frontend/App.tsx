import { useEffect, useState } from "react";

interface RunData {
  run_id: string;
  target_repo: string;
  branch_name: string;
  status: string;
  proposed_diff: string;
  check_summary: string;
  report_path: string;
  report_text: string;
}

const badgeColors: Record<string, { bg: string; text: string }> = {
  READY_FOR_REVIEW: { bg: "#dbeafe", text: "#1e40af" },
  APPROVED:         { bg: "#dcfce7", text: "#166534" },
  REJECTED:         { bg: "#fee2e2", text: "#991b1b" },
  FAILED:           { bg: "#fef3c7", text: "#92400e" },
};

export default function App() {
  const [run, setRun] = useState<RunData | null>(null);
  const [error, setError] = useState("");

  const fetchLatest = async () => {
    try {
      const res = await fetch("http://localhost:8000/api/runs/latest");
      if (!res.ok) throw new Error("No runs found. Run `python run_demo.py` first.");
      setRun(await res.json());
      setError("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load run.");
    }
  };

  useEffect(() => {
    fetchLatest();
  }, []);

  const handleDecision = async (approved: boolean) => {
    if (!run) return;
    await fetch(`http://localhost:8000/api/runs/${run.run_id}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved }),
    });
    fetchLatest();
  };

  return (
    <div style={{ fontFamily: "system-ui, sans-serif", maxWidth: 960, margin: "2rem auto", padding: "0 1rem" }}>
      <h1>Repo Migration Agent — PR Review</h1>
      {error && <p style={{ color: "#b91c1c" }}>{error}</p>}

      {run && (
        <div style={{ border: "1px solid #d1d5db", borderRadius: 8, padding: "1.5rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <strong>Branch:</strong> <code>{run.branch_name}</code> | <strong>Target:</strong> {run.target_repo}
            </div>
            <span
              style={{
                padding: "4px 10px",
                borderRadius: 6,
                fontWeight: 600,
                background: badgeColors[run.status]?.bg ?? "#eef2ff",
                color: badgeColors[run.status]?.text ?? "#1e1b4b",
              }}
            >
              {run.status}
            </span>
          </div>

          <p style={{ marginTop: "0.75rem", color: "#065f46" }}>
            <strong>Checks:</strong> {run.check_summary}
          </p>

          <h3>Code Diff</h3>
          <pre style={{ background: "#111827", color: "#f9fafb", padding: "1rem", borderRadius: 6, overflowX: "auto" }}>
            {run.proposed_diff}
          </pre>

          <h3>Migration Report ({run.report_path})</h3>
          <pre style={{ background: "#f3f4f6", padding: "1rem", borderRadius: 6, overflowX: "auto" }}>
            {run.report_text}
          </pre>

          <div style={{ display: "flex", gap: "1rem", marginTop: "1.25rem" }}>
            <button
              onClick={() => handleDecision(true)}
              style={{ background: "#16a34a", color: "#fff", border: "none", padding: "10px 18px", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
            >
              Approve & Commit PR
            </button>
            <button
              onClick={() => handleDecision(false)}
              style={{ background: "#dc2626", color: "#fff", border: "none", padding: "10px 18px", borderRadius: 6, cursor: "pointer", fontWeight: 600 }}
            >
              Reject & Revert
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
