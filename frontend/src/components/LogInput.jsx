import { useState } from "react";
import SAMPLE_LOGS from "../sampleLogs";

// "Add to History" is an admin feature: hidden unless the app is built with VITE_ENABLE_INGEST=true.
const CAN_INGEST = import.meta.env.VITE_ENABLE_INGEST === "true";

export default function LogInput({ onDiagnose, onIngest, loading }) {
  const [logText, setLogText] = useState("");
  const [testName, setTestName] = useState("");
  const [module, setModule] = useState("");
  const [knownIssueId, setKnownIssueId] = useState("");
  const [resolution, setResolution] = useState("");
  const [modeState, setMode] = useState("diagnose"); // "diagnose" | "ingest"
  const mode = CAN_INGEST ? modeState : "diagnose";

  function handleSubmit() {
    if (!logText.trim()) return;

    if (mode === "diagnose") {
      onDiagnose({
        log_text: logText,
        test_name: testName || undefined,
        module: module || undefined,
      });
    } else {
      onIngest({
        log_text: logText,
        test_name: testName || undefined,
        module: module || undefined,
        known_issue_id: knownIssueId.trim() || undefined,
        resolution: resolution.trim() || undefined,
      });
    }
  }

  return (
    <div className="card log-input-section">
      <div className="card-title">
        <span>🔍</span> CI / Test Log Input
      </div>

      {CAN_INGEST && (
        <div className="tabs" style={{ marginBottom: "1rem" }}>
          <button
            className={`tab ${mode === "diagnose" ? "active" : ""}`}
            onClick={() => setMode("diagnose")}
          >
            🧪 Diagnose
          </button>
          <button
            className={`tab ${mode === "ingest" ? "active" : ""}`}
            onClick={() => setMode("ingest")}
          >
            📥 Add to History
          </button>
        </div>
      )}

      <div style={{ marginBottom: "0.75rem" }}>
        <span style={{ fontSize: "0.75rem", color: "var(--text-muted)", marginRight: "0.5rem" }}>
          Quick load:
        </span>
        <div className="samples-row">
          {SAMPLE_LOGS.map((s) => (
            <button key={s.label} className="sample-btn" onClick={() => setLogText(s.log)}>
              {s.label}
            </button>
          ))}
        </div>
      </div>

      <textarea
        className="log-textarea"
        placeholder={`Paste your CI log or test failure output here…

Example:
E   ModuleNotFoundError: No module named 'tests.common'`}
        value={logText}
        onChange={(e) => setLogText(e.target.value)}
      />

      <div className="input-row">
        <input
          className="input-field"
          placeholder="Test name (optional override)"
          value={testName}
          onChange={(e) => setTestName(e.target.value)}
        />
        <input
          className="input-field"
          placeholder="Module name (optional override)"
          value={module}
          onChange={(e) => setModule(e.target.value)}
        />
      </div>

      {mode === "ingest" && (
        <div className="input-row">
          <input
            className="input-field"
            placeholder="Known issue ID, e.g. KB-002 (optional)"
            value={knownIssueId}
            onChange={(e) => setKnownIssueId(e.target.value)}
          />
          <input
            className="input-field"
            placeholder="How was it fixed? (optional)"
            value={resolution}
            onChange={(e) => setResolution(e.target.value)}
          />
        </div>
      )}

      <div className="action-row">
        <button
          id="submit-btn"
          className="btn btn-primary btn-lg"
          onClick={handleSubmit}
          disabled={loading || !logText.trim()}
        >
          {loading ? (
            <>
              <div className="spinner" />
              {mode === "diagnose" ? "Diagnosing…" : "Ingesting…"}
            </>
          ) : mode === "diagnose" ? (
            "→ Run Diagnosis"
          ) : (
            "→ Add to Index"
          )}
        </button>

        {logText && (
          <button
            className="btn btn-ghost"
            onClick={() => {
              setLogText("");
              setTestName("");
              setModule("");
              setKnownIssueId("");
              setResolution("");
            }}
          >
            Clear
          </button>
        )}

        <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginLeft: "auto" }}>
          {logText.split("\n").length} lines
        </span>
      </div>

      <p style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: "0.75rem" }}>
        Logs are analysed by a hosted LLM (Groq). Common secrets such as tokens, passwords and emails are masked
        automatically, but please don't paste confidential logs.
      </p>
    </div>
  );
}