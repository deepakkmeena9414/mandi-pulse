"""Compile the public evidence index offline, without copying raw event bodies."""

import csv
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

REPO = "https://github.com/deepakkmeena9414/mandi-pulse"
LIVE = "https://deepakkmeena9414.github.io/mandi-pulse/"
COUNTERS = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens")
WHY = {
    ("gpt-6.1-terra", "low"): "Explain existing work and correct documentation.",
    ("gpt-6-luna", "medium"): "Check fixed contracts with independent offline fixtures.",
    ("gpt-6.2-astra", "high"): "Resolve source uncertainty and design recovery across releases.",
    ("gpt-6.2-astra", "medium"): "Repair two identified legacy recovery cases.",
    ("gpt-6.2-sol", "low"): "Make narrow configuration, copy and display fixes.",
    ("gpt-6.2-sol", "medium"): "Implement scoped features and reproduce reported defects.",
    ("gpt-6.2-sol", "high"): "Review changes and trace data integrity risks across components.",
    ("gpt-6.3-astra", "low"): "Record known issues and decisions to defer fixes.",
    ("gpt-6.3-astra", "medium"): "Compile and verify the offline evidence pack.",
    ("gpt-6.3-astra", "high"): "Investigate refresh races and offline recovery across screens.",
}

# Editorial summaries keyed to artifact links in the lifecycle index.
STAGES = [
    ("Understand", "Profiled market coverage and checked source quality.",
     ["docs/01-understand.md", "data/samples/requests.csv"]),
    ("Plan", "Defined trip costs, eligible quotes and the national rollout.",
     ["docs/02-plan.md", "docs/03-nationwide-plan.md"]),
    ("Build", "Implemented two feed adapters and checked offline price loading.",
     ["pipeline/README.md", "web/src/lib/published-v2.test.ts"]),
    ("Test", "Exercised merge and place identity rules with offline fixtures.",
     ["pipeline/tests/test_independent_merge.py", "pipeline/tests/test_independent_registry.py"]),
    ("Review", "Reviewed release ordering and reproduced refresh failures.",
     ["20261221-113131-review-known-issues-astra-5.md"]),
    ("Document", "Explained pilot limits, licensing and how to inspect the evidence.",
     ["README.md", "LICENSE", "20261221-184423-doc-evidence-pack.md"]),
    ("Ship", "Checked Pages deployment, retention and rollback. The index has no separate Ship run.",
     ["scripts/ci/test_release_bridge.py", "docs/operations.md",
      "20261129-231017-fix-automate-deploy.md"]),
    ("Automate", "Built the capture proxy and scheduled dispatcher with retry checks.",
     ["docs/adr/0009-aws-capture-proxy.md", "infra/aws/dispatcher/dispatcher.json"]),
]

PRIVATE = re.compile(
    r"(?i)\b(?:bearer\s+|(?:[\w-]*(?:api[_-]?key|password|secret|token|authorization|username))"
    r'''["']?\s*[:=]\s*["']?)(?:bearer\s+)?[^\s,]+'''
    r"|\S*@\S+|(?:gh[pousr]_|github_pat_|sk-|AKIA|ASIA|xox[baprs]-)[\w-]{8,}"
    r"|[a-z0-9_+=]{32,}|\d{7,}:[\w-]{25,}"
    r"|(?:https?://|file:|~/|/Users/|/home/|(?<![\w./₹])/(?!\s)|[a-z]:\\)\S*"
)


def clean(value, limit=None):
    value = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", value)
    value = PRIVATE.sub("[redacted]", " ".join(value.split()))
    if limit and len(value) > limit:
        value = value[:limit-1].rstrip() + "…"
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\\", "&#92;").replace("|", "&#124;").replace("`", "&#96;") or "—")


def link(path, label=None):
    if not re.fullmatch(r"[\w./-]+", path) or ".." in path or path.startswith("/"):
        raise ValueError("Unsafe evidence link")
    return f"[{label or path}]({REPO}/blob/main/{path})"


def session(name, label):
    if not re.fullmatch(r"\d{8}-\d{6}-[\w.-]+", name):
        raise ValueError("Invalid session filename")
    return link("evidence/sessions/" + name, label)


def artifacts(index, names):
    paths = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", index)
    result = []
    for name in names:
        path = next((p for p in paths if p in (name, "evidence/sessions/" + name)), None)
        if path:
            result.append(link(path, name))
    return ", ".join(result) or "—"


def table(lines, *columns):
    lines.extend(["", "| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)])


def row(lines, *values):
    lines.append("| " + " | ".join(map(str, values)) + " |")


def totals(runs):
    return [f"{sum(int(r[key] or 0) for r in runs):,}" for key in COUNTERS]


def stamp(value):
    return datetime.strptime(value, "%Y%m%d-%H%M%S").isoformat(sep=" ")


def files(sessions, log):
    base = log.rsplit(".", 1)[0]
    links = [session(log, "events" if log.endswith(".jsonl") else "review")]
    first = "—"
    for suffix, label in [(".prompt.md", "prompt"), (".md", "response"),
                          (".summary.md", "summary"), (".stderr.log", "stderr")]:
        path = sessions / (base + suffix)
        if path.name != log and path.is_file():
            links.append(session(path.name, label))
            if suffix == ".md":
                with path.open(encoding="utf-8") as stream:
                    first = clean(stream.readline(), 160)
    return " · ".join(links), first


def build(root):
    evidence = root / "evidence"
    sessions = evidence / "sessions"
    index = (root / "EVIDENCE.md").read_text(encoding="utf-8")
    with (evidence / "ledger.csv").open(encoding="utf-8", newline="") as stream:
        runs = sorted(csv.DictReader(stream), key=lambda r: r["time"])
    reviews = sorted(sessions.glob("*review*.md"))
    dates = [stamp(r["time"])[:10] for r in runs]
    missing = sum(any(not r[k] for k in COUNTERS) for r in runs)
    failures = sum(int(r["exit_code"]) != 0 for r in runs)
    lines = [
        "# Mandi Pulse · Codex Evidence Pack", "",
        f"[Repository]({REPO}) · [Live app]({LIVE}) · {link('EVIDENCE.md', 'Lifecycle index')} · "
        f"{link('evidence/ledger.csv', 'Ledger')}", "",
        f"Build window from {dates[0]} to {dates[-1]} in Indian Standard Time (UTC+05:30).", "",
        "The logger wrapper saves each Codex execution as a JSONL event stream, with the prompt, "
        "final response and diagnostics alongside it. It appends one ledger row per run. "
        "Review notes are Markdown files. Some early reviews have ledger rows of their own.", "",
        "## Totals", "",
        f"**{len(runs)} runs** by ledger row, **{failures} nonzero exits** and "
        f"**{len(reviews)} reviews** by the requested `*review*.md` filename match. "
        "This includes prompts and fix summaries. The two counts overlap.", "",
        f"Token totals include recorded values only. {missing} rows have missing counters (—). "
        "Cached input is part of input and reasoning is part of output. "
        "Rows sharing an event file count separately.",
    ]
    counters = ["Input tokens", "Cached input", "Output tokens", "Reasoning"]
    table(lines, *counters)
    row(lines, *totals(runs))
    lines.extend(["", "## Lifecycle map"])
    table(lines, "Stage", "Work recorded in EVIDENCE.md", "Key files")
    for stage, work, names in STAGES:
        row(lines, stage, work, artifacts(index, names))

    lines.extend(["", "## Model and effort"])
    table(lines, "Model", "Effort", "Runs", *counters, "Typical reason")
    groups = defaultdict(list)
    for run in runs:
        groups[run["model"], run["effort"]].append(run)
    for key, group in sorted(groups.items()):
        row(lines, *map(clean, key), len(group), *totals(group),
            WHY.get(key) or clean(group[0]["rationale"]))

    lines.extend(["", "## Codex capabilities", "",
        "- `codex exec` recorded the " + session("20261129-204112-understand.jsonl", "source exploration") + ".",
        "- Session resume continued the " + session("20261130-053353-ui-simplify-resume.jsonl", "interrupted UI work") + ".",
        "- `codex review` inspected the " + session("20261129-221815-review-pipeline.md", "pipeline changes") + ".",
        "- " + link("AGENTS.md") + " set project rules and model guidance.",
        "- The " + session("20261130-003841-review-ui-v6.md", "UI review header") + " records the `workspace-write` sandbox.",
        "- GitHub Actions automated " + link(".github/workflows/ci.yml", "tests") + " and " + link(".github/workflows/deploy.yml", "Pages deployment") + ".",
        "- The " + link("infra/aws/dispatcher/dispatcher.json", "dispatcher") + " schedules " + link(".github/workflows/capture.yml", "capture") + ".",
    ])
    for term, description in [("openai-docs", "The openai-docs skill informed planning"),
                              ("Python profiling", "Python profiled source data"),
                              ("Chromium", "Chromium checked browser behaviour")]:
        for number, line in enumerate(index.splitlines(), 1):
            if term in line:
                lines.append(f"- [{description}]({REPO}/blob/main/EVIDENCE.md#L{number}).")
                break

    lines.extend(["", "## Full run log", "", "Each row links to the recorded files. "
                  "Response previews show up to 160 characters of the first line."])
    table(lines, "Time (IST)", "Stage", "Model", "Effort", *counters, "Exit", "Reason", "Files", "Response preview")
    for r in runs:
        row(lines, stamp(r["time"]), *[clean(r[k]) for k in ("stage", "model", "effort")],
            *[f"{int(r[k]):,}" if r[k] else "—" for k in COUNTERS], int(r["exit_code"]),
            clean(r["rationale"]), *files(sessions, r["log"]))
    logs = {r["log"] for r in runs}
    extra = sorted(p.name for p in sessions.glob("*.jsonl") if p.name not in logs)
    if extra:
        lines.extend(["", "### Event files without ledger rows", "",
                      "These files are outside the totals. An active session may still be recording.", ""])
        for name in extra:
            links, preview = files(sessions, name)
            lines.append(f"- {clean(name)} · {links} · {preview}")

    lines.extend(["", "## Review log", "", "Counts show literal priority tags in each file, including repeated mentions."])
    table(lines, "Date (IST)", "Title or opening line", "P1", "P2", "P3", "File")
    for path in reviews:
        content = path.read_text(encoding="utf-8")
        title = content.lstrip().partition("\n")[0].lstrip("# ")
        row(lines, stamp(path.name[:15])[:10], clean(title),
            *[content.count(f"[P{i}]") for i in (1, 2, 3)], session(path.name, path.name))
    output = "\n".join(lines) + "\n"
    if len(output.encode()) >= 1_500_000:
        raise ValueError("Evidence pack exceeds size budget")
    return output


if __name__ == "__main__":
    root = Path(__file__).parents[2]
    (root / "evidence/EVIDENCE_PACK.md").write_bytes(build(root).encode())
