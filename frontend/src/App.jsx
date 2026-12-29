import { useEffect, useState } from "react";
import { Activity, BookOpen, Check, FlaskConical, Search, ThumbsDown, ThumbsUp, X } from "lucide-react";
import "./index.css";
import LogInput from "./components/LogInput";
import DiagnosisCard from "./components/DiagnosisCard";
import SimilarFailures from "./components/SimilarFailures";
import KnowledgeView from "./components/KnowledgeView";
import RealEval from "./components/RealEval";
import HeldOutEval from "./components/HeldOutEval";
import { apiDiagnose, apiIngest, apiHealth, apiFeedback } from "./api";

const NAV = [
  { key: "diagnose", label: "Diagnose", Icon: Search },
  { key: "knowledge", label: "Knowledge Base", Icon: BookOpen },
  { key: "eval", label: "Evaluation", Icon: Activity },
];

function Toast({ toast }) {
  if (!toast) return null;
  const Icon = toast.type === "success" ? Check : X;
  return (
    <div className={`toast toast-${toast.type}`}>
      <Icon size={16} /> {toast.message}
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState("diagnose");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [toast, setToast] = useState(null);
  const [backendStatus, setBackendStatus] = useState("checking");
  const [feedbackGiven, setFeedbackGiven] = useState(null);

  // Check backend health with retry/polling for sleeping free-tier servers
  useEffect(() => {
    let timer;
    let cancelled = false;

    const check = () => {
      apiHealth()
        .then(() => {
          if (!cancelled) setBackendStatus("online");
        })
        .catch(() => {
          if (!cancelled) {
            setBackendStatus((prev) => (prev === "online" ? "offline" : "waking_up"));
            timer = setTimeout(check, 4000);
          }
        });
    };

    check();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  function showToast(message, type = "success") {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3500);
  }

  async function handleDiagnose(params) {
    setLoading(true);
    setResult(null);
    setFeedbackGiven(null);
    try {
      const data = await apiDiagnose(params);
      setResult(data);
      setTab("diagnose");
      showToast("Diagnosis complete", "success");
    } catch (e) {
      showToast(e.message, "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleIngest(params) {
    setLoading(true);
    try {
      const data = await apiIngest(params);
      showToast(`Ingested as ${data.id}`, "success");
    } catch (e) {
      showToast(e.message, "error");
    } finally {
      setLoading(false);
    }
  }

  async function handleFeedback(feedbackValue) {
    if (!result?.diagnosis_id) {
      showToast("Run a diagnosis first.", "error");
      return;
    }
    try {
      await apiFeedback({ diagnosis_id: result.diagnosis_id, feedback: feedbackValue });
      setFeedbackGiven(feedbackValue);
      showToast(`Feedback "${feedbackValue}" recorded`, "success");
    } catch (e) {
      showToast(`Feedback error: ${e.message}`, "error");
    }
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-inner">
          <div className="header-logo">
            <div className="logo-icon">
              <FlaskConical size={20} color="#fff" strokeWidth={2.2} />
            </div>
            <div>
              <span className="logo-text">TestFailIQ</span>
              <span className="logo-sub">AI-powered test failure analysis</span>
            </div>
          </div>

          <nav className="header-nav">
            {NAV.map(({ key, label, Icon }) => (
              <button
                key={key}
                className={`nav-btn ${tab === key ? "active" : ""}`}
                onClick={() => setTab(key)}
              >
                <Icon size={15} /> {label}
              </button>
            ))}
          </nav>

          <div className="status-dot">
            <div className={`dot ${backendStatus === "offline" ? "offline" : backendStatus === "waking_up" ? "waking" : ""}`} />
            {backendStatus === "online"
              ? "Backend online"
              : backendStatus === "waking_up"
              ? "Waking up server…"
              : backendStatus === "offline"
              ? "Backend offline"
              : "Connecting…"}
          </div>
        </div>
      </header>

      <main className="main-content">
        {tab === "diagnose" && (
          <>
            <LogInput onDiagnose={handleDiagnose} onIngest={handleIngest} loading={loading} />

            {loading && (
              <div className="page-loading" style={{ minHeight: "20vh" }}>
                <div className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} />
                <span style={{ color: "var(--text-secondary)" }}>
                  Running the pipeline: retrieving evidence and generating a diagnosis…
                </span>
              </div>
            )}

            {result && !loading && (
              <>
                <div className="diagnosis-section">
                  <DiagnosisCard result={result} />
                  <SimilarFailures evidence={result.evidence} />
                </div>

                <div className="card">
                  <div className="feedback-row">
                    <span>Was this diagnosis helpful?</span>
                    <button
                      className="btn btn-success btn-sm"
                      disabled={feedbackGiven !== null}
                      onClick={() => handleFeedback("correct")}
                    >
                      <ThumbsUp size={14} /> Yes, correct
                    </button>
                    <button
                      className="btn btn-danger btn-sm"
                      disabled={feedbackGiven !== null}
                      onClick={() => handleFeedback("incorrect")}
                    >
                      <ThumbsDown size={14} /> No, incorrect
                    </button>
                    <span style={{ marginLeft: "auto", fontSize: "0.75rem", color: "var(--text-muted)" }}>
                      {feedbackGiven
                        ? `Recorded as "${feedbackGiven}"`
                        : "Feedback re-orders future matches and is counted in the Evaluation tab"}
                    </span>
                  </div>
                </div>
              </>
            )}

            {!result && !loading && (
              <div className="empty-state">
                <div className="empty-state-icon">
                  <Search size={40} strokeWidth={1.5} />
                </div>
                <p className="empty-state-title">Ready to investigate</p>
                <p className="empty-state-sub">
                  Paste a CI log above or pick a quick sample, then hit <strong>Run Diagnosis</strong>.
                </p>
              </div>
            )}
          </>
        )}

        {tab === "knowledge" && <KnowledgeView />}

        {tab === "eval" && (
          <>
            <RealEval />
            <HeldOutEval />
          </>
        )}
      </main>

      <Toast toast={toast} />
    </div>
  );
}