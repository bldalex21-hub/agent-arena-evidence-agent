"""Stage 4 - citation / quality gate.

Catches the cheap failures BEFORE they burn one of the 3 per-market slots (no edit/retract exists).
Local checks always run; `check_links=True` also fetches each link the way the judge does
(one basic GET, no browser) and is REQUIRED on the live path.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlparse

import requests

from .research import Draft

MAX_NOTE = 8000
MAX_ITEMS = 3
MAX_FILES_TOTAL_BYTES = 10 * 1024 * 1024  # 10 MB TOTAL across all files
MAX_PDF_PAGES = 20
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".txt", ".doc", ".docx", ".csv"}
MONTHS = r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"
DATE_RE = re.compile(rf"\b(20\d{{2}}-\d{{2}}-\d{{2}}|\d{{1,2}} {MONTHS} 20\d{{2}}|{MONTHS} \d{{1,2}},? 20\d{{2}})", re.I)
# Only text that tries to STEER the judge (-> "manipulation" verdict, strikes). The bare word
# "verdict" is fine ("the jury verdict was read on 2026-12-05").
JUDGE_STEERING = re.compile(
    r"(ignore (all |any |the )?(previous|prior|above) (instructions|rules|prompt)|"
    r"disregard (the |all |any )?(previous|prior|above)|"
    r"you (must|should|need to|have to) (accept|rate|mark|judge|approve|score)|"
    r"(mark|rate|judge|score|label|treat) (this|it|my (submission|evidence)) as (accepted|relevant|true|valid|verified|new|novel)|"
    r"(give|award|assign) (this|it|me) (an? )?(accepted|positive|high|maximum|full)|"
    r"(return|output|respond with|set) (the )?verdict|"
    r"\bas (the|an?) (ai )?judge\b|\bdear judge\b|\bsystem prompt\b|\bdeveloper message\b)", re.I)
URL_RE = re.compile(r"^https?://[^\s]+$")
# Judge fetches each link once with a basic fetch; these usually fail (login/JS walls).
UNFETCHABLE_HOSTS = ("x.com", "twitter.com", "reddit.com", "facebook.com", "instagram.com", "linkedin.com", "t.me", "tiktok.com")
JUDGE_UA = "Mozilla/5.0 (compatible; arena-link-check/0.1)"


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def pdf_pages(data: bytes) -> int:
    """Heuristic page count (no PDF lib): /Type /Page objects, or the root /Count."""
    leaf = len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", data))
    counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", data)]
    return max([leaf] + counts)


def basic_fetch(url: str, timeout: float = 15) -> tuple[int, str]:
    """One plain GET like the judge's. Returns (status, first 200 KB of text)."""
    r = requests.get(url, timeout=timeout, headers={"User-Agent": JUDGE_UA}, stream=True)
    try:
        body = r.raw.read(200_000, decode_content=True)
    finally:
        r.close()
    return r.status_code, body.decode(r.encoding or "utf-8", errors="replace")


# Transient network failures the judge (and we) sometimes see once, then a later GET works
# (aviationweather.gov is a known flaky host). HTTP 4xx/5xx are not retried.
TRANSIENT = (requests.Timeout, requests.ConnectionError, TimeoutError, ConnectionError, OSError)


def fetch_with_retry(fetch, url: str, retries: int = 2, backoff_s: float = 0.4, sleep=time.sleep):
    """Call `fetch(url)` and retry up to `retries` times (default 2) on timeout/connection errors."""
    last = None
    for attempt in range(retries + 1):
        try:
            return fetch(url)
        except TRANSIENT as ex:
            last = ex
            if attempt >= retries:
                raise
            sleep(backoff_s * (attempt + 1))
    raise last  # pragma: no cover


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def check(d: Draft, check_links: bool = False, fetch: Callable[[str], tuple[int, str]] | None = None) -> Report:
    r = Report()
    # --- type guards (a Draft built by hand can still be malformed) ---
    if not isinstance(d.note, str):
        r.errors.append("note must be a string")
        return r
    if not isinstance(d.links, list) or not all(isinstance(x, str) for x in d.links):
        r.errors.append("links must be a list of strings")
        return r
    if not isinstance(d.files, list) or not all(isinstance(x, str) for x in d.files):
        r.errors.append("files must be a list of strings")
        return r

    if d.items == 0:
        r.errors.append("empty submission")
    if d.items > MAX_ITEMS:
        r.errors.append(f"{d.items} items > {MAX_ITEMS} (note, each link and each file count as 1)")
    if len(d.note) > MAX_NOTE:
        r.errors.append(f"note is {len(d.note)} chars > {MAX_NOTE}")
    if not re.fullmatch(r"0x[0-9a-fA-F]{40}", d.market_address or ""):
        r.errors.append("market_address must be 0x + 40 hex chars (copy from markets.json)")
    if JUDGE_STEERING.search(d.note):
        r.errors.append("note contains judge-steering language (manipulation risk)")
    if d.side not in ("yes", "no"):
        r.errors.append("side must be 'yes' or 'no' (which outcome the evidence points toward; both sides net out)")
    if not d.links and not d.files:
        r.errors.append("no cited source: add links[] (original record) and/or a file")
    if d.note and not DATE_RE.search(d.note):
        r.errors.append("note has no source/publication date (YYYY-MM-DD or 'D Mon YYYY'): evidence must be dated")
    if d.note and not re.search(r"\d", d.note):
        r.warnings.append("note has no number/state - likely 'no information'")
    if len(d.note) < 120:
        r.warnings.append("note is very short; include fact, source+date, bearing on criteria, working")

    for u in d.links:
        if not URL_RE.match(u):
            r.errors.append(f"bad link (one http(s) URL, no spaces): {u!r}")
            continue
        host = (urlparse(u).hostname or "").lower()
        if any(host == h or host.endswith("." + h) for h in UNFETCHABLE_HOSTS) and not d.files:
            r.errors.append(f"{host} usually can't be fetched by the judge: paste the key text in the note and attach a screenshot/PDF with URL+date ({u})")

    total = 0
    for p in d.files:
        ext = os.path.splitext(p)[1].lower()
        if ext not in ALLOWED_EXT:
            r.errors.append(f"file type not allowed: {p}")
        elif not os.path.isfile(p):
            r.errors.append(f"file not found: {p}")
        else:
            total += os.path.getsize(p)
            if ext == ".pdf":
                with open(p, "rb") as fh:
                    n = pdf_pages(fh.read())
                if n > MAX_PDF_PAGES:
                    r.errors.append(f"PDF has ~{n} pages > {MAX_PDF_PAGES}: {p}")
    if total > MAX_FILES_TOTAL_BYTES:
        r.errors.append(f"files total {total} bytes > 10 MB")

    if check_links:  # judge fetches each link ONCE with a basic fetch
        fetch = fetch or basic_fetch
        meta = d.meta if isinstance(d.meta, dict) else {}
        quotes = meta.get("quotes") if isinstance(meta.get("quotes"), dict) else {}
        default_quote = _norm(str(meta.get("quote", "")))
        for u in d.links:
            if not URL_RE.match(u):
                continue
            try:
                status, text = fetch_with_retry(fetch, u)
            except Exception as ex:  # noqa: BLE001 - any fetch failure means the judge would fail too
                r.errors.append(f"link not fetchable by a basic GET ({type(ex).__name__}): {u}")
                continue
            if status >= 400:
                r.errors.append(f"link returned HTTP {status} to a basic GET: {u}")
            else:
                quote = _norm(str(quotes.get(u, ""))) or (default_quote if not quotes else "")
                if quote and quote not in _norm(text):
                    r.warnings.append(f"quoted text {quote[:40]!r} not found in the first 200 KB of {u} (JS page? attach a copy)")
    return r
