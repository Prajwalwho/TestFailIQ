import { useState } from "react";
import { Check, ClipboardList, Copy, FileText, ListChecks, Package, Target, Terminal, Zap } from "lucide-react";
import { diagnosisToMarkdown } from "../markdown";

function ConfidenceBar({ value }) {
  const pct = Math.round(value * 100);
  const cls =
    pct >= 70 ? "confidence-high" : pct >= 40 ? "confidence-mid" : "confidence-low";
  const label = pct >= 70 ? "High" : pct >= 40 ? "Medium" : "Low";
  const color = pct >= 70 ? "var(--green)" : pct >= 40 ? "var(--orange)" : "var(--red)";

  return (
    <div>
      <div className="confidence-row">
        <span>Confidence</span>
        <span style={{ color, fontWeight: 700 }}>
          {label} — {pct}%
        </span>
      </div>
      <div className="confidence-bar">
        <div className={`confidence-fill ${cls}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function DiagnosisCard({ result }) {
  const [copyState, setCopyState] = useState("idle"); // idle | copied | failed
  if (!result) return null;

  const { parsed_log, diagnosis, evidence, redactions } = result;
  const matches = evidence?.similar_failures?.length || 0;
  const issues = evidence?.kb_matches?.length || 0;

  async function copyMarkdown() {
    try {
      await navigator.clipboard.writeText(diagnosisToMarkdown(result));
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
    setTimeout(() => setCopyState("idle"), 2000);
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
      <div className="card" style={{ padding: "1rem 1.25rem" }}>
        <div className="card-title" style={{ marginBottom: "0.75rem" }}>
          <ClipboardList size={14} /> Parsed Failure
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
          <span className="badge badge-error"><Zap size={12} /> {parsed_log.error_type}</span>
          <span className="badge badge-info"><Package size={12} /> {parsed_log.module}</span>
          <span className="badge badge-accent"><FileText size={12} /> {parsed_log.test_name}</span>
        </div>
        <div style={{ marginTop: "0.75rem", fontSize: "0.8rem", color: "var(--text-muted)" }}>
          {parsed_log.error_message}
        </div>
      </div>

      <div className="card">
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
          <div className="card-title"><Target size={14} /> Root Cause</div>
          <button className="btn btn-ghost btn-sm" onClick={copyMarkdown}>
            {copyState === "copied" ? (
              <>
                <Check size={13} /> Copied
              </>
            ) : copyState === "failed" ? (
              "Copy failed"
            ) : (
              <>
                <Copy size={13} /> Copy as Markdown
              </>
            )}
          </button>
        </div>
        <p className="root-cause-text">{diagnosis.root_cause}</p>
        <p className="explanation-text">{diagnosis.explanation}</p>
        <div className="divider" />
        <ConfidenceBar value={diagnosis.confidence} />
        <div
          style={{
            marginTop: "0.75rem",
            fontSize: "0.75rem",
            color: "var(--text-muted)",
            display: "flex",
            flexDirection: "column",
            gap: "0.3rem",
          }}
        >
          <span>Model: <code style={{ color: "var(--accent-light)" }}>{diagnosis.model_used}</code></span>
          <span>
            {matches + issues > 0
              ? `Retrieval found ${matches} similar past failure${matches === 1 ? "" : "s"} and ${issues} known issue${issues === 1 ? "" : "s"}.`
              : "No close past failure or known issue was found, so this diagnosis comes from the log alone."}
          </span>
          {redactions > 0 && (
            <span>
              {redactions} secret-like value{redactions === 1 ? " was" : "s were"} masked before analysis.
            </span>
          )}
        </div>
      </div>

      <div className="card">
        <div className="card-title"><ListChecks size={14} /> Next Steps</div>
        {diagnosis.next_steps?.length > 0 ? (
          <ul className="steps-list">
            {diagnosis.next_steps.map((step, i) => (
              <li key={i} className="step-item">
                <div className="step-num">{i + 1}</div>
                <span>{step}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>
            No next steps available.
          </p>
        )}
      </div>

      {diagnosis.fix_snippet && (
        <div className="card">
          <div className="card-title"><Terminal size={14} /> Fix Snippet</div>
          <pre className="code-block">{diagnosis.fix_snippet}</pre>
        </div>
      )}
    </div>
  );
}