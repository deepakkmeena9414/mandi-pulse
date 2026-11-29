"""Fetch the current IST arrival date from data.gov.in using the repository .env."""
import csv
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
RESOURCE = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"
IST = timezone(timedelta(hours=5, minutes=30))
LIMIT = 1000


class SnapshotError(Exception):
    """A fetch or validation failure whose message is safe to display."""


def load_key():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?DATA_GOV_IN_API_KEY\s*=\s*(.*?)\s*", line)
        if match:
            value = match[1].strip("\"'")
            if re.fullmatch(r"[a-zA-Z0-9_-]+", value):
                return value
            break
    raise SnapshotError("DATA_GOV_IN_API_KEY is absent or invalid in .env")


def fetch(arrival_date, key):
    records = []
    requests = 0
    total = None
    updated = None
    next_request = 0
    while total is None or len(records) < total:
        offset = len(records)
        query = urlencode({
            "api-key": key, "format": "json", "limit": LIMIT, "offset": offset,
        })
        request = Request(f"{RESOURCE}?{query}", headers={"User-Agent": "MandiPulse/1.0", "Accept": "*/*"})
        for attempt in range(4):
            time.sleep(max(0, next_request - time.monotonic()))
            next_request = time.monotonic() + 1.05
            requests += 1
            try:
                with urlopen(request, timeout=25) as response:
                    body = json.load(response)
                break
            except (HTTPError, URLError, TimeoutError) as error:
                status = error.code if isinstance(error, HTTPError) else None
                if attempt == 3 or (status and status != 429 and status < 500):
                    detail = f"HTTP {status}" if status else "transport error"
                    raise SnapshotError(f"{detail} at offset {offset}") from None
                retry_after = error.headers.get("Retry-After", "") if status and error.headers else ""
                pause = int(retry_after) if retry_after.isdecimal() else (30 if status == 429 else 2)
                next_request = max(next_request, time.monotonic() + pause * 2 ** attempt)
                reason = error.reason if isinstance(error, URLError) else error
                detail = status or type(reason).__name__
                print(f"Retrying offset {offset} after {detail}", file=sys.stderr)
        if body.get("status") != "ok":
            raise SnapshotError(f"API returned an error at offset {offset}")
        page = body["records"]
        if total is None:
            total = int(body["total"])
            updated = body["updated_date"]
        if int(body["total"]) != total or body["updated_date"] != updated:
            raise SnapshotError("Resource changed during pagination. Retry the snapshot.")
        if int(body["offset"]) != offset or int(body["count"]) != len(page):
            raise SnapshotError(f"Page metadata mismatch at offset {offset}")
        if not page or offset + len(page) > total:
            raise SnapshotError(f"Unexpected page size at offset {offset} (total {total})")
        if any(record["arrival_date"] != arrival_date for record in page):
            raise SnapshotError(f"Unexpected arrival date at offset {offset}")
        if offset == 0 and total > LIMIT and len(page) < LIMIT:
            raise SnapshotError(f"Personal key returned only {len(page)} of {LIMIT} requested rows")
        records.extend(page)
        print(f"Retrieved {len(records):,} of {total:,} rows", file=sys.stderr)
    return {
        "metadata": {
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "total": total,
            "request_count": requests,
        },
        "records": records,
    }


def save(snapshot, date, key):
    records = snapshot["records"]
    serialized = json.dumps(snapshot, ensure_ascii=False, indent=2)
    if key in serialized:
        raise SnapshotError("Snapshot unexpectedly contains the API key")
    out = ROOT / "data" / "snapshots"
    out.mkdir(parents=True, exist_ok=True)
    json_path = out / f"{date}.json"
    csv_path = json_path.with_suffix(".csv")
    json_path.write_text(serialized + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)


def main():
    try:
        key = load_key()
        day = datetime.now(IST).date()
        snapshot = fetch(day.strftime("%d/%m/%Y"), key)
        save(snapshot, day.isoformat(), key)
    except SnapshotError as error:
        raise SystemExit(str(error)) from None
    except Exception:
        raise SystemExit("Could not read .env, fetch, or write the snapshot") from None
    print(f"{day}: {snapshot['metadata']['total']:,} rows in {snapshot['metadata']['request_count']} requests")


if __name__ == "__main__":
    main()
