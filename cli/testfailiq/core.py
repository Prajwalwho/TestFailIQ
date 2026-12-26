"""Shared logic for the TestFailIQ command line tool and GitHub Action (standard library only)."""

import json
import re
import textwrap
import time
import urllib.error
import urllib.request

DEFAULT_API_URL = "https://testfailiq-backend.onrender.com"
REPO_URL = "https://github.com/Prajwalwho/TestFailIQ"
MARKER = "<!-- testfailiq -->"
MAX_LOG_CHARS = 150_000

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T[\d:.]+Z ?")
_SIGNAL = re.compile(
    r"^FAILED .+|^FAIL\s+\S+|^--- FAIL: |\bFAILED$|AssertionError|AssertionFailedError|"
    r"ERR_ASSERTION|Tests run:.*(?:Failures|Errors): [1-9]|\d+ (?:failing|failed)\b|● .+ ›|✕|"
    r"error TS\d+|COMPILATION ERROR|compile(?:Test)?Java FAILED|"
    r"ModuleNotFoundError|ImportError|Cannot find module|NoClassDefFoundError|"
    r"Traceback \(most recent|\w*(?:Exception|Error):",
    re.M,
)


class DiagnoseError(Exception):
    """The API could not produce a diagnosis. The message is safe to show to users."""


# ── Log preparation ──────────────────────────────────────────────────────────
def clean_lines(text):
    return [_TIMESTAMP.sub("", _ANSI.sub("", line)).rstrip() for line in text.splitlines()]


def excerpt(lines, context=12, max_windows=6, max_lines=250):
    """Windows of lines around failure markers; the useful detail is usually near the end."""
    windows = []
    for i, line in enumerate(lines):
        if _SIGNAL.search(line):
            lo, hi = max(0, i - context), min(len(lines), i + context + 1)
            if windows and lo <= windows[-1][1]:
                windows[-1][1] = max(windows[-1][1], hi)
            else:
                windows.append([lo, hi])
    out = []
    for lo, hi in windows[-max_windows:]:
        if out:
            out.append("   [...]")
        out.extend(lines[lo:hi])
    return out[-max_lines:]


def prepare_log(text, full=False, max_chars=MAX_LOG_CHARS):
    """Strip colours and timestamps and keep the part of a long CI log that describes the failure."""
    lines = clean_lines(text)
    picked = lines if full else excerpt(lines)
    if len(picked) < 5:
        picked = lines[-200:]
    return "\n".join(picked)[-max_chars:]


# ── API call ─────────────────────────────────────────────────────────────────
def _detail(error):
    try:
        body = json.loads(error.read().decode("utf-8", "replace"))
        if isinstance(body, dict) and isinstance(body.get("detail"), str):
            return body["detail"]
    except Exception:
        pass
    return ""


def diagnose(log_text, api_url=DEFAULT_API_URL, timeout=120, retries=2):
    """POST the log to /api/diagnose. Retries server errors and cold starts, never client errors."""
    data = json.dumps({"log_text": log_text}).encode("utf-8")
    url = api_url.rstrip("/") + "/api/diagnose"
    last_problem = "unknown error"
    for attempt in range(retries + 1):
        request = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json", "User-Agent": "testfailiq-client"})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = _detail(error)
            if error.code not in (500, 502, 503, 504):
                raise DiagnoseError(detail or f"The server answered with HTTP {error.code}.") from error
            last_problem = detail or f"HTTP {error.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last_problem = str(getattr(error, "reason", error))
        if attempt < retries:
            time.sleep(min(5 * (attempt + 1), 15))
    raise DiagnoseError(
        f"Could not reach TestFailIQ ({last_problem}). The free server may be waking up; try again in a minute.")


# ── Output ───────────────────────────────────────────────────────────────────
def confidence_label(value):
    pct = round(float(value or 0) * 100)
    label = "High" if pct >= 70 else "Medium" if pct >= 40 else "Low"
    return label, pct


def _inline(text):
    return str(text).replace("`", "'")


def _fence(snippet):
    ticks = "```"
    while ticks in snippet:
        ticks += "`"
    return ticks


def to_markdown(result, job_name=None):
    parsed = result.get("parsed_log") or {}
    dx = result.get("diagnosis") or {}
    evidence = result.get("evidence") or {}
    label, pct = confidence_label(dx.get("confidence"))

    title = "### 🧪 TestFailIQ diagnosis"
    if job_name:
        title += f" — `{_inline(job_name)}`"
    lines = [title, ""]
    lines.append(
        f"**Failure:** `{_inline(parsed.get('error_type', '?'))}` · module `{_inline(parsed.get('module', '?'))}`"
        f" · test `{_inline(parsed.get('test_name', '?'))}`")
    if parsed.get("error_message"):
        lines.append(f"> {parsed['error_message']}")
    lines += ["", f"**Root cause:** {dx.get('root_cause', 'unknown')}"]
    if dx.get("explanation"):
        lines += ["", dx["explanation"]]
    lines += ["", f"**Confidence:** {label} ({pct}%) — the measured accuracy of the best match on labeled logs, "
                  "not a guarantee"]
    steps = dx.get("next_steps") or []
    if steps:
        lines += ["", "**Next steps:**"]
        lines += [f"{i}. {step}" for i, step in enumerate(steps, 1)]
    snippet = dx.get("fix_snippet")
    if snippet:
        fence = _fence(snippet)
        lines += ["", "**Suggested fix:**", fence, snippet, fence]
    similar = evidence.get("similar_failures") or []
    if similar:
        lines += ["", f"<details><summary>Similar past failures ({len(similar)})</summary>", ""]
        for item in similar[:3]:
            note = f" — {item['resolution']}" if item.get("resolution") else ""
            lines.append(f"- {round(item.get('similarity', 0) * 100)}% `{_inline(item.get('test_name', '?'))}`{note}")
        lines += ["", "</details>"]
    lines += ["", f"<sub>Model: {dx.get('model_used', 'unknown')} · [TestFailIQ]({REPO_URL})</sub>"]
    return "\n".join(lines)


def to_text(result):
    parsed = result.get("parsed_log") or {}
    dx = result.get("diagnosis") or {}
    evidence = result.get("evidence") or {}
    label, pct = confidence_label(dx.get("confidence"))

    def wrap(text, indent="  "):
        return textwrap.fill(str(text), width=96, initial_indent=indent, subsequent_indent=indent)

    out = [
        f"Failure : {parsed.get('error_type', '?')} | module: {parsed.get('module', '?')} "
        f"| test: {parsed.get('test_name', '?')}",
        f"Message : {parsed.get('error_message', '')}",
        "",
        f"Root cause (confidence {label}, {pct}%):",
        wrap(dx.get("root_cause", "unknown")),
    ]
    if dx.get("explanation"):
        out += ["", "Explanation:", wrap(dx["explanation"])]
    steps = dx.get("next_steps") or []
    if steps:
        out += ["", "Next steps:"]
        out += [wrap(f"{i}. {step}") for i, step in enumerate(steps, 1)]
    if dx.get("fix_snippet"):
        out += ["", "Suggested fix:"]
        out += ["  " + line for line in str(dx["fix_snippet"]).splitlines()]
    similar = evidence.get("similar_failures") or []
    if similar:
        out += ["", "Similar past failures:"]
        for item in similar[:3]:
            out.append(f"  {round(item.get('similarity', 0) * 100):>3}%  {item.get('test_name', '?')}")
    out += ["", f"Model: {dx.get('model_used', 'unknown')}"]
    return "\n".join(out)