import { useState } from "react";
import { FlaskConical, Inbox, Search, Upload } from "lucide-react";
import SAMPLE_LOGS from "../sampleLogs";
import { prepareLog } from "../logPrep";

// "Add to History" is an admin feature: hidden unless the app is built with VITE_ENABLE_INGEST=true.
const CAN_INGEST = import.meta.env.VITE_ENABLE_INGEST === "true";
const MAX_FILE_BYTES = 20_000_000;

export default function LogInput({ onDiagnose, onIngest, loading }) {
  const [logText, setLogText] = useState("");
  const [testName, setTestName] = useState("");
  const [module, setModule] = useState("");
  const [knownIssueId, setKnownIssueId] = useState("");
  const [resolution, setResolution] = useState("");
  const [modeState, setMode] = useState("diagnose"); // "diagnose" | "ingest"
  const [notice, setNotice] = useState("");
  const mode = CAN_INGEST ? modeState : "diagnose";

  async function loadFile(file) {
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      setNotice("That file is larger than 20 MB. Please paste only the failing part.");
      return;
    }
    try {
      setLogText(await file.text());
      setNotice(`Loaded ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB).`);
    } catch {
      setNotice("Could not read that file.");
    }
  }

  function handleSubmit() {
    if (!logText.trim()) return;
    const { text, trimmed } = prepareLog(logText);
    setNotice(trimmed ? "The log was long, so only the part around the failures was sent." : "");

    if (mode === "diagnose") {
      onDiagnose({
        log_text: text,
        test_name: testName || undefined,
        module: module || undefined,
      });
    } else {
      onIngest({
        log_text: text,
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
        <Search size={14} /> CI / Test Log Input
      </div>

      {CAN_INGEST && (
        <div className="tabs" style={{ marginBottom: "1rem" }}>
          <button
            className={`tab ${mode === "diagnose" ? "active" : ""}`}
            onClick={() => setMode("diagnose")}
          >
            <FlaskConical size={15} /> Diagnose
          </button>
          <button
            className={`tab ${mode === "ingest" ? "active" : ""}`}
            onClick={() => setMode("ingest")}
          >
            <Inbox size={15} /> Add to History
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
        placeholder={`Paste your CI log or test failure output here, or drop a .log file onto this box…

Example:
E   ModuleNotFoundError: No module named 'tests.common'`}
        value={logText}
        onChange={(e) => setLogText(e.target.value)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          loadFile(e.dataTransfer.files?.[0]);
        }}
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
            "Run Diagnosis"
          ) : (
            "Add to Index"
          )}
        </button>

        <label className="btn btn-ghost">
          <Upload size={15} /> Upload log file
          <input
            type="file"
            accept=".log,.txt,text/plain"
            hidden
            onChange={(e) => {
              loadFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>

        {logText && (
          <button
            className="btn btn-ghost"
            onClick={() => {
              setLogText("");
              setTestName("");
              setModule("");
              setKnownIssueId("");
              setResolution("");
              setNotice("");
            }}
          >
            Clear
          </button>
        )}

        <span style={{ fontSize: "0.8rem", color: "var(--text-muted)", marginLeft: "auto" }}>
          {logText.split("\n").length} lines
        </span>
      </div>

      {notice && (
        <p style={{ fontSize: "0.75rem", color: "var(--text-secondary)", marginTop: "0.5rem" }}>{notice}</p>
      )}

      <p style={{ fontSize: "0.72rem", color: "var(--text-muted)", marginTop: "0.75rem" }}>
        Logs are analysed by a hosted LLM (Groq). Common secrets such as tokens, passwords and emails are masked
        automatically, but please don't paste confidential logs.
      </p>
    </div>
  );
}