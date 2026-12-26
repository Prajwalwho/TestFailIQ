const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000/api";

async function request(path, options = {}, { optional = false } = {}) {
  let r;
  try {
    r = await fetch(`${API_BASE}${path}`, options);
  } catch {
    throw new Error("Cannot reach the server. It may be waking up; try again in a minute.");
  }
  if (!r.ok) {
    if (optional) return null;
    let detail = "";
    try {
      const body = await r.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* response had no JSON body */
    }
    throw new Error(detail ? `${detail} (${r.status})` : `${path} failed (${r.status})`);
  }
  return r.json();
}

const post = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const apiHealth = () => request("/health");

export const apiDiagnose = ({ log_text, test_name, module, top_k = 5 }) =>
  request("/diagnose", post({ log_text, test_name, module, top_k }));

// Admin-only on the server. Only works locally when VITE_ADMIN_TOKEN matches the server's ADMIN_TOKEN.
export const apiIngest = ({ log_text, test_name, module, known_issue_id, resolution }) => {
  const options = post({ log_text, test_name, module, known_issue_id, resolution });
  const token = import.meta.env.VITE_ADMIN_TOKEN;
  if (token) options.headers["X-Admin-Token"] = token;
  return request("/ingest", options);
};

export const apiFailures = () => request("/failures");
export const apiKnowledge = () => request("/knowledge");

export const apiFeedback = ({ diagnosis_id, feedback }) =>
  request("/feedback", post({ diagnosis_id, feedback }));

// The evaluation panels treat "not available" as null, so these do not throw on HTTP errors.
export const apiMetrics = () => request("/metrics", {}, { optional: true });
export const apiEvalResults = () => request("/eval-results", {}, { optional: true });
export const apiEvalReal = () => request("/eval-real", {}, { optional: true });