"""Stage Wikimedia Commons photos for visual review. Requires macOS sips."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "web/public/regions"
API = "https://commons.wikimedia.org/w/api.php"
FILE_PAGE = "https://commons.wikimedia.org/wiki/"
USER_AGENT = "regional-asset-script/1.0 (open-source PWA asset build)"
PHOTO_LIMIT = 120_000
SITE_LIMIT = 5_000_000
THUMB_WIDTH = 1600
PHOTO_WIDTH = 1280
MAX_DOWNLOAD = 12_000_000
JPEG = b"\xff\xd8"
PNG = b"\x89PNG\r\n\x1a\n"
CONTACT = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")
PEOPLE = re.compile(
    r"\b(portrait|selfie|group photo|family photo|wedding|bride|groom|posing|"
    r"(?:man|woman|boy|girl|person) (?:sitting|standing|holding))\b",
    re.IGNORECASE,
)


def state_ids() -> set[str]:
    registry = json.loads((ROOT / "config/registry/states.json").read_text())
    return {state["id"] for state in registry}


def subjects() -> dict[str, tuple[str, str]]:
    return {
        state: (scene, keywords)
        for state, scene, keywords in (
            line.split("\t") for line in Path(__file__).with_name("subjects.tsv").read_text().splitlines()
        )
    }


def canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def write_json(path: Path, value: object) -> None:
    atomic_write(path, canonical_json(value).encode("utf-8"))


def atomic_write(path: Path, content: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        scratch = Path(handle.name)
        try:
            handle.write(content)
            handle.close()
            scratch.chmod(0o644)
            scratch.replace(path)
        finally:
            scratch.unlink(missing_ok=True)


def allowed_host(url: str, host: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and parts.netloc == host


class NoRedirect(HTTPRedirectHandler):
    """Let urllib raise on redirects as on other non-200 statuses."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Commons:
    def __init__(self) -> None:
        self.opener = build_opener(NoRedirect())
        self.next_request = 0.0

    def get(self, url: str, host: str) -> bytes:
        if not allowed_host(url, host):
            raise ValueError("Unexpected request host")
        time.sleep(max(0, self.next_request - time.monotonic()))
        try:
            request = Request(url, headers={"User-Agent": USER_AGENT})
            with self.opener.open(request, timeout=40) as response:
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}")
                content = response.read(MAX_DOWNLOAD + 1)
                if len(content) > MAX_DOWNLOAD:
                    raise ValueError("Response exceeds download limit")
                return content
        except HTTPError as error:
            error.close()
            raise
        finally:
            self.next_request = time.monotonic() + 1.1

    def candidates(self, query: str, filename: str | None) -> list[dict]:
        parameters = {
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata",
            "iiurlwidth": str(THUMB_WIDTH),
            "iiextmetadatalanguage": "en",
        }
        if filename:
            parameters["titles"] = filename
        else:
            parameters.update(
                generator="search", gsrnamespace="6", gsrlimit="15",
                gsrsearch=f"{query} filetype:bitmap",
            )
        data = json.loads(self.get(f"{API}?{urlencode(parameters)}", "commons.wikimedia.org"))
        if "error" in data:
            raise ValueError(f"Commons API error {data['error'].get('code', 'unknown')}")
        return sorted(data.get("query", {}).get("pages", []), key=lambda page: page.get("index", 0))


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script"}:
            self.hidden += 1
        if tag in {"br", "li", "p", "div"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"style", "script"} and self.hidden:
            self.hidden -= 1
        if tag in {"li", "p", "div"}:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain(value: str) -> str:
    parser = PlainText()
    parser.feed(value)
    return " ".join("".join(parser.parts).split())


def accepted_licence(short: str, url: str) -> bool:
    if short in {"CC0", "CC0 1.0"}:
        return url == "https://creativecommons.org/publicdomain/zero/1.0/"
    cc = re.fullmatch(r"CC (BY(?:-SA)?) ([1-4]\.0|2\.5)", short)
    if cc:
        family, version = cc.groups()
        return url == f"https://creativecommons.org/licenses/{family.lower()}/{version}/"
    return short == "Public domain" and url == "https://creativecommons.org/publicdomain/mark/1.0/"


def candidate_metadata(page: dict) -> tuple[dict, dict]:
    title = page["title"]
    info = (page.get("imageinfo") or [{}])[0]
    fields = info.get("extmetadata", {})
    metadata = {key: plain(fields.get(key, {}).get("value", "")) for key in (
        "Artist", "Attribution", "LicenseShortName", "LicenseUrl", "UsageTerms",
        "ImageDescription", "Restrictions", "ObjectName", "Credit", "AttributionRequired",
    )}
    if CONTACT.search(metadata["Artist"]) or CONTACT.search(metadata["Attribution"]):
        raise ValueError("Attribution includes a contact address")
    for field in ("ImageDescription", "Credit"):
        metadata[field] = CONTACT.sub("[contact omitted]", metadata[field])
    short = metadata["LicenseShortName"]
    url = metadata["LicenseUrl"].replace("http://", "https://", 1)
    if short == "CC0":
        short = "CC0 1.0"
    if short.lower() == "public domain":
        short = "Public domain"
        url = url or "https://creativecommons.org/publicdomain/mark/1.0/"
    url = url.rstrip("/") + "/" if url else ""
    if not accepted_licence(short, url):
        raise ValueError("Licence outside the accepted set")
    if metadata["Restrictions"].lower() not in {"", "none", "none known"}:
        raise ValueError("Additional restrictions in Commons metadata")
    if not metadata["Artist"] or metadata["Artist"].casefold() in {"unknown", "unknown author", "own work"}:
        raise ValueError("Missing named author")
    subject = " ".join((title, metadata["ObjectName"], metadata["ImageDescription"]))
    if PEOPLE.search(subject.replace("_", " ")):
        raise ValueError("Metadata suggests identifiable people as the main subject")
    if info.get("mime") not in {"image/jpeg", "image/png"}:
        raise ValueError("Source is outside JPEG/PNG")
    if info.get("thumbwidth", 0) < PHOTO_WIDTH or info.get("thumbwidth", 0) < info.get("thumbheight", 0):
        raise ValueError("Thumbnail is too small or portrait-oriented")
    if not title.startswith("File:"):
        raise ValueError("Missing Commons file page")
    entry = {
        "title": title.removeprefix("File:"),
        "credit": metadata["Artist"],
        "licence": {"name": short, "url": url},
        "source": FILE_PAGE + quote(title.replace(" ", "_"), safe=":()"),
    }
    return entry, metadata


def jpeg_segments(data: bytes):
    """Yield marker and payload up to the first scan. Entropy data goes to sips."""
    if not data.startswith(JPEG):
        raise ValueError("Missing JPEG header")
    offset = 2
    while offset < len(data):
        start = offset
        if data[offset] != 0xFF:
            break
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset + 3 > len(data):
            break
        marker = data[offset]
        length = int.from_bytes(data[offset + 1:offset + 3], "big")
        end = offset + 1 + length
        if length < 2 or end > len(data):
            break
        yield marker, data[offset + 3:end], data[start:end]
        if marker == 0xDA:
            return
        offset = end
    raise ValueError("Malformed JPEG header")


def image_size(data: bytes) -> tuple[str, int, int]:
    if data.startswith(PNG) and len(data) >= 33 and data[8:16] == b"\0\0\0\rIHDR":
        width, height = struct.unpack(">II", data[16:24])
        return "png", width, height
    if data.startswith(JPEG) and data.endswith(b"\xff\xd9"):
        for marker, payload, _ in jpeg_segments(data):
            if marker in {0xC0, 0xC1, 0xC2} and len(payload) >= 6:
                height, width = struct.unpack(">HH", payload[1:5])
                return "jpeg", width, height
    raise ValueError("Invalid JPEG/PNG header or size")


def without_metadata(data: bytes) -> bytes:
    clean = bytearray(JPEG)
    offset = 2
    for marker, _, segment in jpeg_segments(data):
        if marker == 0xDA:
            return bytes(clean) + data[offset:]
        if not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            clean.extend(segment)
        offset += len(segment)
    raise ValueError("Missing JPEG scan")


def sips(*args: str) -> str:
    result = subprocess.run(
        ["sips", *args], capture_output=True, text=True, check=True, timeout=30,
    )
    return result.stdout


def resize(data: bytes, directory: Path) -> tuple[bytes, int, int]:
    download = directory / "download"
    download.write_bytes(data)
    image_format, width, height = image_size(data)
    if not PHOTO_WIDTH <= width <= 4096 or not 1 <= height <= width or width * height > 8_000_000:
        raise ValueError("Unexpected thumbnail dimensions")
    source = directory / f"input.{image_format}"
    download.rename(source)
    properties = sips("-g", "format", "-g", "pixelWidth", "-g", "pixelHeight", str(source))
    for key, value in (("format", image_format), ("pixelWidth", width), ("pixelHeight", height)):
        if not re.search(rf"^\s*{key}: {value}$", properties, re.MULTILINE):
            raise ValueError("Decoder disagrees with the image header")
    return encode_jpeg(source, directory / "output.jpg", PHOTO_WIDTH, PHOTO_LIMIT)


def encode_jpeg(source: Path, target: Path, width: int, limit: int) -> tuple[bytes, int, int]:
    for quality in (75, 65, 55, 45, 35, 25, 15, 8, 1):
        target.unlink(missing_ok=True)
        sips("--resampleWidth", str(width), "-s", "format", "jpeg",
             "-s", "formatOptions", str(quality), str(source), "--out", str(target))
        output = without_metadata(target.read_bytes())
        if len(output) <= limit:
            fmt, out_width, out_height = image_size(output)
            if fmt != "jpeg" or out_width != width or not 1 <= out_height <= out_width:
                raise ValueError("Invalid resized JPEG")
            return output, out_width, out_height
    raise ValueError("Resized JPEG exceeds its byte limit")


def stage(client: Commons, state: str, query: str, filename: str | None, excluded: set[str],
          output: Path, record: dict) -> None:
    for page in client.candidates(query, filename):
        title = page["title"]
        try:
            if title in excluded:
                raise ValueError("Excluded by visual review")
            entry, metadata = candidate_metadata(page)
        except ValueError as error:
            record["skipped"].append({"title": title, "reason": str(error)})
            continue
        info = page["imageinfo"][0]
        url = info["thumburl"]
        record["attempted"] = {"entry": entry, "metadata": metadata, "thumbnail": url}
        host = urlsplit(url).netloc
        if host not in {"upload.wikimedia.org", "thumb.wikimedia.org"}:
            raise ValueError("Unexpected Commons thumbnail host")
        download = client.get(url, host)
        try:
            with tempfile.TemporaryDirectory(prefix="commons-image-") as temp:
                resized, width, height = resize(download, Path(temp))
        except ValueError as error:
            record["skipped"].append({"title": title, "reason": str(error)})
            continue
        except (OSError, subprocess.SubprocessError) as error:
            record["skipped"].append({"title": title, "reason": f"Decoder failed ({type(error).__name__})"})
            continue
        entry.update(photo=f"regions/photo/{state}.jpg", width=width, height=height)
        atomic_write(output / f"{state}.jpg", resized)
        record["candidate"] = {
            **record.pop("attempted"), "bytes": len(resized),
            "sha256": hashlib.sha256(resized).hexdigest(),
        }
        return


def collect(output: Path, states: list[str], filename: str | None, excluded: set[str]) -> None:
    if not shutil.which("sips"):
        raise SystemExit("Collect photos on macOS with sips installed.")
    if output.resolve().is_relative_to(PUBLIC.resolve()):
        raise SystemExit("Review directory must be outside the public asset tree.")
    output.mkdir(parents=True, exist_ok=True)
    review_file = output / "review.json"
    review = json.loads(review_file.read_text()) if review_file.exists() else {}
    client = Commons()
    keywords = subjects()
    for state in states:
        record = {"search": filename or keywords[state][1], "skipped": []}
        review[state] = record
        (output / f"{state}.jpg").unlink(missing_ok=True)
        try:
            stage(client, state, keywords[state][1], filename, excluded, output, record)
        except OSError as error:
            record["stopped"] = f"Request or file operation failed ({type(error).__name__})"
            if hasattr(error, "code"):
                record["stopped"] = f"HTTP {error.code}"
            raise
        except ValueError as error:
            record["stopped"] = str(error)
            raise
        finally:
            write_json(review_file, review)
        result = record.get("candidate", {}).get("entry", {}).get("title", "no candidate")
        print(f"{state}  {result}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="directory for candidates and review.json")
    parser.add_argument("--state", action="append", choices=sorted(state_ids()), help="repeat to collect selected states")
    parser.add_argument("--file", help="review a specific Commons File: title for one state")
    parser.add_argument("--exclude", action="append", default=[], help="exclude a Commons File: title")
    args = parser.parse_args()
    if args.file and (not args.file.startswith("File:") or len(args.state or []) != 1):
        parser.error("--file requires a Commons File: title and exactly one --state")
    try:
        collect(args.output, sorted(set(args.state or state_ids())), args.file, set(args.exclude))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Stopped collection ({type(error).__name__}): {getattr(error, 'code', '') or str(error)}\n")


if __name__ == "__main__":
    main()
