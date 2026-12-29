import { parseResolution, prettyCategory, sourceLabel } from "./evidence";

const code = (value) => String(value ?? "?").replace(/`/g, "'");

export function diagnosisToMarkdown(result) {
  const parsed = result.parsed_log || {};
  const dx = result.diagnosis || {};
  const evidence = result.evidence || {};
  const pct = Math.round((dx.confidence || 0) * 100);
  const label = pct >= 70 ? "High" : pct >= 40 ? "Medium" : "Low";

  const lines = [
    "### TestFailIQ diagnosis",
    "",
    `**Failure:** \`${code(parsed.error_type)}\` · module \`${code(parsed.module)}\` · test \`${code(parsed.test_name)}\``,
  ];
  if (parsed.error_message) lines.push(`> ${parsed.error_message}`);
  lines.push("", `**Root cause:** ${dx.root_cause || "unknown"}`);
  if (dx.explanation) lines.push("", dx.explanation);
  lines.push("", `**Confidence:** ${label} (${pct}%), the measured accuracy of the best match on labeled logs, not a guarantee`);

  const steps = dx.next_steps || [];
  if (steps.length) {
    lines.push("", "**Next steps:**");
    steps.forEach((step, i) => lines.push(`${i + 1}. ${step}`));
  }
  if (dx.fix_snippet) {
    let fence = "```";
    while (dx.fix_snippet.includes(fence)) fence += "`";
    lines.push("", "**Suggested fix:**", fence, dx.fix_snippet, fence);
  }
  const similar = (evidence.similar_failures || []).slice(0, 3);
  if (similar.length) {
    lines.push("", "**Similar past failures:**");
    similar.forEach((item) => {
      const { category, source, note } = parseResolution(item.resolution);
      const parts = [];
      if (category) parts.push(prettyCategory(category));
      if (source) parts.push(`[${sourceLabel(source)}](${source})`);
      if (note) parts.push(note);
      const detail = parts.length ? ` — ${parts.join(" · ")}` : "";
      lines.push(`- ${Math.round((item.similarity || 0) * 100)}% \`${code(item.test_name)}\`${detail}`);
    });
  }
  lines.push("", `_Model: ${dx.model_used || "unknown"}_`);
  return lines.join("\n");
}