"""GitHub Action entry point: diagnose the failed jobs of a workflow run and report the result."""

import json
import os
import sys
import urllib.error
import urllib.request

from testfailiq import core

API = "https://api.github.com"


def _headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "testfailiq-action",
    }


def gh(method, path, token, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(API + path, data=data, method=method, headers=_headers(token))
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_job_log(repo, job_id, token):
    """Job logs are served through a redirect to storage; follow it without sending the GitHub token."""
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(f"{API}/repos/{repo}/actions/jobs/{job_id}/logs", headers=_headers(token))
    try:
        with opener.open(request, timeout=60) as response:
            return response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location") if error.code in (301, 302, 303, 307, 308) else None
        if not location:
            raise
    with urllib.request.urlopen(location, timeout=120) as response:
        return response.read().decode("utf-8", "replace")


def write_summary(markdown):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")


def upsert_comment(repo, number, body, token):
    """One TestFailIQ comment per pull request: update it if it exists."""
    comments = gh("GET", f"/repos/{repo}/issues/{number}/comments?per_page=100", token) or []
    existing = next((c for c in comments if core.MARKER in (c.get("body") or "")), None)
    if existing:
        gh("PATCH", f"/repos/{repo}/issues/comments/{existing['id']}", token, {"body": body})
    else:
        gh("POST", f"/repos/{repo}/issues/{number}/comments", token, {"body": body})


def main():
    token = os.environ.get("TFIQ_GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    api_url = os.environ.get("INPUT_API_URL") or core.DEFAULT_API_URL
    try:
        max_jobs = max(1, int(os.environ.get("INPUT_MAX_JOBS") or 1))
    except ValueError:
        max_jobs = 1

    event = {}
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and os.path.exists(event_path):
        with open(event_path, encoding="utf-8") as handle:
            event = json.load(handle)
    run = event.get("workflow_run") or {}
    run_id = os.environ.get("INPUT_RUN_ID") or run.get("id")

    if not (token and repo and run_id):
        print("TestFailIQ: needs github-token, a repository and a run id "
              "(use the workflow_run event, or set the run-id input).")
        return 1

    jobs = gh("GET", f"/repos/{repo}/actions/runs/{run_id}/jobs?filter=latest&per_page=100", token)["jobs"]
    failed = [job for job in jobs if job.get("conclusion") == "failure"][:max_jobs]
    if not failed:
        print("TestFailIQ: no failed jobs in this run.")
        return 0

    sections, diagnosed = [], 0
    for job in failed:
        try:
            log = fetch_job_log(repo, job["id"], token)
            result = core.diagnose(core.prepare_log(log), api_url=api_url)
            sections.append(core.to_markdown(result, job_name=job["name"]))
            diagnosed += 1
        except Exception as error:  # never fail the user's workflow because of the diagnosis
            print(f"TestFailIQ: could not diagnose '{job['name']}': {error}")
            sections.append(f"### TestFailIQ — `{job['name']}`\n\nCould not diagnose this job: {error}")

    body = core.MARKER + "\n" + "\n\n---\n\n".join(sections)
    write_summary(body)

    pulls = run.get("pull_requests") or []
    if pulls and diagnosed:
        try:
            upsert_comment(repo, pulls[0]["number"], body, token)
        except Exception as error:
            print(f"TestFailIQ: could not comment on the pull request: {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())