// Keeps very long CI logs under the server's size limit by sending only the part around the failures.
export const MAX_CHARS = 150000;

const ANSI = /\u001b\[[0-9;]*[A-Za-z]/g;
const TIMESTAMP = /^\d{4}-\d{2}-\d{2}T[\d:.]+Z ?/;
const SIGNAL =
  /^FAILED .+|^FAIL\s+\S+|^--- FAIL: |\bFAILED$|AssertionError|AssertionFailedError|ERR_ASSERTION|Tests run:.*(?:Failures|Errors): [1-9]|\d+ (?:failing|failed)\b|● .+ ›|✕|error TS\d+|COMPILATION ERROR|compile(?:Test)?Java FAILED|ModuleNotFoundError|ImportError|Cannot find module|NoClassDefFoundError|Traceback \(most recent|\w*(?:Exception|Error):/;

export function cleanLines(text) {
  return text.split(/\r?\n/).map((line) => line.replace(ANSI, "").replace(TIMESTAMP, "").trimEnd());
}

export function excerpt(lines, context = 12, maxWindows = 6, maxLines = 250) {
  const windows = [];
  lines.forEach((line, i) => {
    if (SIGNAL.test(line)) {
      const lo = Math.max(0, i - context);
      const hi = Math.min(lines.length, i + context + 1);
      const last = windows[windows.length - 1];
      if (last && lo <= last[1]) last[1] = Math.max(last[1], hi);
      else windows.push([lo, hi]);
    }
  });
  let out = [];
  windows.slice(-maxWindows).forEach(([lo, hi]) => {
    if (out.length) out.push("   [...]");
    out = out.concat(lines.slice(lo, hi));
  });
  return out.slice(-maxLines);
}

export function prepareLog(text) {
  if (text.length <= MAX_CHARS) return { text, trimmed: false };
  const lines = cleanLines(text);
  let picked = excerpt(lines);
  if (picked.length < 5) picked = lines.slice(-200);
  return { text: picked.join("\n").slice(-MAX_CHARS), trimmed: true };
}