"""Reconcile capture and public freshness incidents using the GitHub REST API."""

import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

from pipeline.codec import IST, ROOT, parse_iso_date, parse_timestamp, read_json, utc_now

LATEST_URL = "https://deepakkmeena9414.github.io/mandi-pulse/data/v1/latest.json"
CAPTURE_RUNS = "/actions/workflows/capture.yml/runs"
FAILED = {"failure", "timed_out", "startup_failure"}
LIVE_STEP = "Collect, screen, archive and publish"
ARCHIVE_STEP = "Rebuild the public bundle from the archived receipt"
GRACE = timedelta(hours=4)
BOT = "github-actions[bot]"


def request_json(url: str, *, token: str | None = None, method: str = "GET", payload=None):
    request = Request(url, method=method, data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"Accept": "application/json", "User-Agent": "MandiPulse-Operations",
                               "Cache-Control": "no-cache", "Content-Type": "application/json"})
    if token:
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        request.add_header("X-GitHub-Api-Version", "2022-11-28")
    try:
        with urlopen(request, timeout=15) as response:
            return json.load(response)
    except HTTPError as error:
        error.close()
        raise


@dataclass(frozen=True)
class Freshness:
    arrival: date
    fetched: datetime
    expected: datetime
    age: timedelta
    seed: bool

    @property
    def stale(self) -> bool:
        return self.seed or self.arrival < self.expected.date() or self.fetched < self.expected

    def facts(self) -> str:
        return (
            f"- Arrival date (IST): {self.arrival}\n"
            f"- Last fetch (IST): {self.fetched.astimezone(IST).isoformat(timespec='seconds')}"
            f"{' (seed fixture)' if self.seed else ''}\n"
            f"- Expected slot after 4-hour grace (IST): {self.expected.isoformat(timespec='minutes')}\n"
        )


def _public_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("Expected a public UTC timestamp")
    return parse_timestamp(value)


def assess_freshness(manifest: dict, checked_at: datetime, schedule: list[str]) -> Freshness:
    """Use the most recent slot whose grace period has elapsed."""
    if not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] != 1:
        raise ValueError("Invalid public manifest schema")
    for field in ("releaseId", "configRevision"):
        value = manifest.get(field)
        if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value):
            raise ValueError(f"Invalid public manifest {field}")
    base = f"data/v1/r/{manifest['releaseId']}/"
    if manifest.get("basePath") != base or manifest.get("cataloguePath") != base + "catalogue.json":
        raise ValueError("Invalid public manifest paths")
    if "sourceUpdatedAt" not in manifest:
        raise ValueError("Missing public manifest sourceUpdatedAt")
    if manifest["sourceUpdatedAt"] is not None:
        _public_timestamp(manifest["sourceUpdatedAt"])
    arrival = parse_iso_date(manifest["arrivalDate"])
    fetched = _public_timestamp(manifest["fetchedAt"])
    if fetched > checked_at or arrival > fetched.astimezone(IST).date():
        raise ValueError("Invalid public manifest dates")
    cutoff = (checked_at - GRACE).astimezone(IST)
    slots = sorted(time.fromisoformat(slot) for slot in schedule)
    if not slots or any(slot.tzinfo is not None for slot in slots):
        raise ValueError("Invalid IST schedule")
    today = [datetime.combine(cutoff.date(), slot, IST) for slot in slots]
    previous = datetime.combine(cutoff.date() - timedelta(days=1), slots[-1], IST)
    expected = max(slot for slot in [previous, *today] if slot <= cutoff)
    return Freshness(arrival, fetched, expected, checked_at - fetched, manifest.get("captureKind") == "seed")


class GitHub:
    def __init__(self, api: str, server: str, repo: str, token: str):
        self.api = f"{api}/repos/{repo}"
        self.web = f"{server}/{repo}"
        self.repo = repo
        self.token = token

    def request(self, path: str, *, method: str = "GET", payload=None):
        return request_json(self.api + path, token=self.token, method=method, payload=payload)

    def pages(self, path: str, key: str | None = None, **query):
        page = 1
        while True:
            result = self.request(f"{path}?{urlencode(dict(query, per_page=100, page=page))}")
            rows = result[key] if key else result
            yield from rows
            if len(rows) < 100:
                return
            page += 1

    def ensure_label(self, label: str) -> None:
        try:
            self.request(f"/labels/{label}")
        except HTTPError as error:
            if error.code != 404:
                raise
            self.request("/labels", method="POST", payload={"name": label, "color": "b60205"})

    def reconcile(self, label: str, title: str, *, incident: str | None, recovery: str = "",
                  can_change: Callable[[dict], bool] | None = None) -> None:
        marker = f"<!-- mandi-pulse:{label} -->"
        issue = next((item for item in self.pages("/issues", state="open", labels=label)
                      if "pull_request" not in item and (item.get("user") or {}).get("login") == BOT
                      and (item.get("body") or "").startswith(marker)), None)
        if issue is not None and can_change is not None and not can_change(issue):
            return
        if incident is not None:
            body = f"{marker}\n\n{incident}"
            if issue is None:
                self.ensure_label(label)
                self.request("/issues", method="POST", payload={"title": title, "body": body, "labels": [label]})
            elif issue["body"] != body:
                self.request(f"/issues/{issue['number']}", method="PATCH", payload={"body": body})
        elif issue is not None:
            path = f"/issues/{issue['number']}"
            # A retry after a failed close should reuse the recovery comment.
            if not any(comment.get("body") == recovery and (comment.get("user") or {}).get("login") == BOT
                       for comment in self.pages(path + "/comments")):
                self.request(path + "/comments", method="POST", payload={"body": recovery})
            self.request(path, method="PATCH", payload={"state": "closed", "state_reason": "completed"})

    def runner_status(self) -> str:
        try:
            statuses = sorted({
                f"{runner['status']}{' (busy)' if runner['busy'] else ''}"
                for runner in self.pages("/actions/runners", "runners")
                if any(label["name"] == "india-capture" for label in runner["labels"])
            })
            return ", ".join(statuses) if statuses else "No registered india-capture runner found"
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            # Listing runners normally requires repository administration access.
            pass
        try:
            runs = request_json(self.api + CAPTURE_RUNS + "?branch=main&per_page=1")["workflow_runs"]
            if runs:
                run = runs[0]
                state = run["conclusion"] or run["status"]
                return (f"Runner availability unavailable to this token. "
                        f"[Latest capture run]({self.web}/actions/runs/{int(run['id'])}) is {state}.")
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            pass
        return "Runner availability unavailable to this token. Check Settings → Actions → Runners."


def watchdog(github: GitHub) -> None:
    manifest = request_json(f"{LATEST_URL}?watchdog={int(utc_now().timestamp())}")
    checked_at = utc_now()
    schedule = read_json(ROOT / "config/coverage.json")["scheduleIST"]
    freshness = assess_freshness(manifest, checked_at, schedule)
    catalogue_url = urljoin(LATEST_URL, manifest["cataloguePath"].removeprefix("data/v1/"))
    catalogue = request_json(catalogue_url)
    if (not isinstance(catalogue, dict) or type(catalogue.get("schemaVersion")) is not int
            or catalogue["schemaVersion"] != 1 or catalogue.get("releaseId") != manifest["releaseId"]
            or catalogue.get("configRevision", manifest["configRevision"]) != manifest["configRevision"]):
        raise ValueError("Invalid public catalogue identity")
    incident = None
    if freshness.stale:
        age_hours = freshness.age.total_seconds() / 3600
        incident = (
            f"Pages is missing a live capture for the expected slot.\n\n{freshness.facts()}"
            f"- Data age at {checked_at.astimezone(IST).isoformat(timespec='minutes')}: {age_hours:.1f} hours\n"
            f"- Runner: {github.runner_status()}\n\n"
            f"Wake the Mac in India and check the india-capture runner. "
            f"[Dispatch Capture mandi data]({github.web}/actions/workflows/capture.yml) on main, "
            "then check that Deploy Pages succeeds.\n"
        )
    github.reconcile("data-stale", "Published mandi data is overdue", incident=incident,
                     recovery=f"Pages is serving a fresh live capture.\n\n{freshness.facts()}")


def _capture_attempt(github: GitHub, run_id: int, attempt: int) -> dict:
    run = github.request(f"/actions/runs/{run_id}/attempts/{attempt}")
    if (run["id"] != run_id or run["run_attempt"] != attempt or run["status"] != "completed"
            or not run["conclusion"] or (run.get("head_repository") or {}).get("full_name") != github.repo):
        raise ValueError("Capture attempt outcome unavailable")
    return run


def _completed_captures(github: GitHub, event_run: dict) -> list[dict]:
    # An active rerun replaces its previous result in the workflow list, even with status=completed.
    recent = github.request(f"{CAPTURE_RUNS}?branch=main&per_page=100")["workflow_runs"]
    by_id = {run["id"]: run for run in recent}
    listed = by_id.get(event_run["id"])
    if listed is None or listed["run_attempt"] <= event_run["run_attempt"]:
        by_id[event_run["id"]] = event_run
    completed = []
    for run in by_id.values():
        if (run.get("head_repository") or {}).get("full_name") != github.repo:
            continue
        run_id, attempt = int(run["id"]), int(run["run_attempt"])
        if run["status"] == "completed" and not run["conclusion"]:
            raise ValueError("Capture attempt outcome unavailable")
        while run["status"] != "completed" or run["conclusion"] not in FAILED | {"success"}:
            attempt -= 1
            if attempt < 1:
                break
            if run_id == event_run["id"] and attempt == event_run["run_attempt"]:
                run = event_run
            else:
                run = _capture_attempt(github, run_id, attempt)
        else:
            completed.append(run)
    # GitHub lists by creation time. Order by completion update so a rerun counts when it finishes.
    return sorted(completed, key=lambda run: (parse_timestamp(run["updated_at"]), run["id"]), reverse=True)


def capture_result(github: GitHub, event_run: dict) -> None:
    runs = _completed_captures(github, event_run)
    for run in runs:
        conclusion = run["conclusion"]
        run_id, attempt = int(run["id"]), int(run["run_attempt"])
        link = f"{github.web}/actions/runs/{run_id}/attempts/{attempt}"
        jobs_path = f"/actions/runs/{run_id}/attempts/{attempt}/jobs"
        try:
            jobs = list(github.pages(jobs_path, "jobs"))
        except (OSError, HTTPException, ValueError, KeyError, TypeError):
            if conclusion == "success":
                raise
            jobs = []
        steps = [step for job in jobs for step in job.get("steps", [])]

        def can_change_issue(issue: dict) -> bool:
            # Delayed events can outlive the workflow list's window. Check the failure named on the issue.
            issue_link = re.escape(github.web) + r"/actions/runs/(\d+)/attempts/(\d+)"
            match = re.search(r"(?m)^\[Capture run\]\(" + issue_link + r"\)", issue["body"])
            if not match:
                return False
            failure_id, failure_attempt = map(int, match.groups())
            if (failure_id, failure_attempt) == (run_id, attempt):
                return conclusion in FAILED
            failure = next((item for item in runs if (item["id"], item["run_attempt"]) ==
                            (failure_id, failure_attempt)), None)
            if failure is None:
                failure = _capture_attempt(github, failure_id, failure_attempt)
            return (failure["conclusion"] in FAILED
                    and parse_timestamp(failure["updated_at"]) < parse_timestamp(run["updated_at"]))

        if conclusion == "success":
            successful_steps = {step["name"] for step in steps if step["conclusion"] == "success"}
            if LIVE_STEP not in successful_steps:
                if ARCHIVE_STEP in successful_steps:
                    continue
                raise ValueError("Successful capture mode unavailable")

            github.reconcile("capture-failed", "Mandi capture failed", incident=None,
                             recovery=f"A live capture succeeded. [Capture run]({link}).",
                             can_change=can_change_issue)
        else:
            failing = sorted({step["name"] for step in steps if step["conclusion"] in FAILED})
            detail = ", ".join(failing) or "Unavailable in job metadata. Check the run for setup or timeout errors."
            if "Report the collection result" in failing:
                detail += f" ({LIVE_STEP} reported an incomplete capture.)"
            github.reconcile("capture-failed", "Mandi capture failed", incident=(
                f"[Capture run]({link}) finished with `{conclusion}`.\n\n"
                f"- Failing step(s): {detail}\n\n"
                "Open the run to inspect the failed step, resolve the cause, and dispatch a new capture.\n"
            ), can_change=can_change_issue)
        return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("watchdog", "capture-result"))
    args = parser.parse_args()
    try:
        github = GitHub(*(os.environ[key] for key in (
            "GITHUB_API_URL", "GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_TOKEN"
        )))
        if args.mode == "watchdog":
            watchdog(github)
        else:
            event = read_json(Path(os.environ["GITHUB_EVENT_PATH"]))
            capture_result(github, event["workflow_run"])
    except HTTPError as error:
        print(f"Ops alert check failed with HTTP {error.code}.", file=sys.stderr)
        return 1
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        print("Ops alert check failed. Check the manifest, configuration and GitHub API availability.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
