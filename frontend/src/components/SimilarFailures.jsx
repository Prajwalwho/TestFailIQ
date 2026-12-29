import { BookOpen, ExternalLink, History, Inbox, Search } from "lucide-react";
import { parseResolution, prettyCategory, sourceLabel } from "../evidence";

function SimScore({ score }) {
  const pct = Math.round(score * 100);
  const color =
    pct >= 70 ? "var(--green)" : pct >= 40 ? "var(--orange)" : "var(--text-muted)";
  return (
    <span
      className="similarity-pill"
      style={{
        background: `${color}22`,
        color,
        border: `1px solid ${color}55`,
      }}
    >
      {pct}%
    </span>
  );
}

function EvidenceRow({ resolution }) {
  const { category, source, note } = parseResolution(resolution);
  if (!category && !source && !note) return null;
  return (
    <div className="evidence-row">
      {category && <span className="badge badge-success">{prettyCategory(category)}</span>}
      {source && (
        <a className="source-link" href={source} target="_blank" rel="noopener noreferrer">
          <ExternalLink size={12} /> {sourceLabel(source)}
        </a>
      )}
      {note && <span className="evidence-note">{note}</span>}
    </div>
  );
}

export default function SimilarFailures({ evidence }) {
  if (!evidence) return null;
  const { similar_failures, kb_matches } = evidence;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
      <div className="card">
        <div className="card-title">
          <History size={14} /> Similar Historical Failures
          <span className="badge badge-accent" style={{ marginLeft: "auto" }}>
            {similar_failures.length}
          </span>
        </div>

        {similar_failures.length === 0 ? (
          <div className="empty-state" style={{ padding: "1.5rem" }}>
            <div className="empty-state-icon">
              <Search size={32} strokeWidth={1.5} />
            </div>
            <p className="empty-state-title">No similar failures found</p>
            <p className="empty-state-sub">This may be a novel issue.</p>
          </div>
        ) : (
          similar_failures.map((f) => (
            <div key={f.id} className="failure-item">
              <div className="failure-item-top">
                <span className="failure-item-name">{f.test_name}</span>
                <SimScore score={f.similarity} />
              </div>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.3rem" }}>
                <span className="badge badge-error" style={{ fontSize: "0.65rem" }}>
                  {f.error_type}
                </span>
                <span className="badge badge-info" style={{ fontSize: "0.65rem" }}>
                  {f.module}
                </span>
              </div>
              <div className="failure-item-meta">
                {f.error_message?.slice(0, 100)}
                {f.error_message?.length > 100 ? "…" : ""}
              </div>
              <EvidenceRow resolution={f.resolution} />
            </div>
          ))
        )}
      </div>

      <div className="card">
        <div className="card-title">
          <BookOpen size={14} /> Knowledge Base Matches
          <span className="badge badge-info" style={{ marginLeft: "auto" }}>
            {kb_matches.length}
          </span>
        </div>

        {kb_matches.length === 0 ? (
          <div className="empty-state" style={{ padding: "1.5rem" }}>
            <div className="empty-state-icon">
              <Inbox size={32} strokeWidth={1.5} />
            </div>
            <p className="empty-state-title">No KB matches</p>
          </div>
        ) : (
          kb_matches.map((kb) => (
            <div key={kb.id} className="kb-item">
              <div className="failure-item-top">
                <span className="kb-item-title">{kb.title}</span>
                <SimScore score={kb.similarity} />
              </div>
              <p className="kb-item-rc">
                <strong style={{ color: "var(--text-secondary)" }}>Root cause: </strong>
                {kb.root_cause}
              </p>
              <p className="kb-item-rc">
                <strong style={{ color: "var(--text-secondary)" }}>Fix: </strong>
                {kb.resolution}
              </p>
              {kb.fix_snippet && (
                <pre className="code-block" style={{ marginTop: "0.5rem", fontSize: "0.72rem" }}>
                  {kb.fix_snippet}
                </pre>
              )}
            </div>
          ))
        )}
      </div>
    </div>
  );
}