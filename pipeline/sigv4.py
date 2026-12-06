"""Header-based AWS Signature Version 4 for bodyless GET requests."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from hmac import digest
from urllib.parse import quote

ALGORITHM = "AWS4-HMAC-SHA256"
EMPTY_PAYLOAD_HASH = sha256(b"").hexdigest()


@dataclass(frozen=True)
class Credentials:
    access_key: str = field(repr=False)
    secret_key: str = field(repr=False)
    session_token: str = field(default="", repr=False)


def sign_get(host: str, path: str, params: Mapping[str, str], headers: Mapping[str, str],
             credentials: Credentials, instant: datetime, *, region: str,
             service: str) -> tuple[str, dict[str, str]]:
    request_date = instant.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    day = request_date[:8]
    query_pairs = sorted((quote(name, safe=""), quote(value, safe="")) for name, value in params.items())
    query = "&".join(f"{name}={value}" for name, value in query_pairs)
    path = quote(path or "/", safe="/")

    signed = {name.lower(): " ".join(value.split()) for name, value in headers.items()}
    signed.update({"host": host, "x-amz-date": request_date})
    if credentials.session_token:
        signed["x-amz-security-token"] = credentials.session_token
    names = sorted(signed)
    signed_names = ";".join(names)
    canonical_headers = "".join(f"{name}:{signed[name]}\n" for name in names)
    canonical = "\n".join(("GET", path, query, canonical_headers, signed_names, EMPTY_PAYLOAD_HASH))

    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join((ALGORITHM, request_date, scope, sha256(canonical.encode("utf-8")).hexdigest()))
    signing_key = ("AWS4" + credentials.secret_key).encode("utf-8")
    for component in (day, region, service, "aws4_request"):
        signing_key = digest(signing_key, component.encode("utf-8"), "sha256")
    signature = digest(signing_key, to_sign.encode("utf-8"), "sha256").hex()
    signed["authorization"] = (
        f"{ALGORITHM} Credential={credentials.access_key}/{scope},"
        f"SignedHeaders={signed_names},Signature={signature}"
    )
    url = f"https://{host}{path}" + (f"?{query}" if query else "")
    return url, signed
