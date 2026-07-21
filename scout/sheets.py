import csv
import io
import re
import urllib.request

SHEET_ID_RE = re.compile(r"/spreadsheets/d/([A-Za-z0-9_-]+)")
GID_RE = re.compile(r"[#&?]gid=(\d+)")
HANDLE_RE = re.compile(r"instagram\.com/([A-Za-z0-9_.]+)", re.I)

# Instagram URLs in the sheet carry tracking tails and profile-card suffixes.
NOT_A_HANDLE = {"p", "reel", "reels", "stories", "explore", "profilecard"}


def csv_export_url(sheet_url):
    match = SHEET_ID_RE.search(sheet_url)
    if not match:
        raise ValueError(f"not a Google Sheets URL: {sheet_url}")
    gid = GID_RE.search(sheet_url)
    gid = gid.group(1) if gid else "0"
    return (
        f"https://docs.google.com/spreadsheets/d/{match.group(1)}"
        f"/export?format=csv&gid={gid}"
    )


def extract_handle(cell):
    """instagram.com/demo.blogger?igsh=... -> demo.blogger"""
    match = HANDLE_RE.search(cell or "")
    if not match:
        return None
    handle = match.group(1).strip("/.").split("?")[0]
    if not handle or handle.lower() in NOT_A_HANDLE:
        return None
    return handle


def parse_csv(text):
    """The sheet is hand-kept: blank rows, gaps in numbering, stray columns.
    Take every Instagram link we can find, in order, without duplicates."""
    handles = []
    seen = set()
    for row in csv.reader(io.StringIO(text)):
        for cell in row:
            handle = extract_handle(cell)
            if handle and handle.lower() not in seen:
                seen.add(handle.lower())
                handles.append(handle)
    return handles


def fetch_handles(sheet_url):
    request = urllib.request.Request(
        csv_export_url(sheet_url),
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return parse_csv(response.read().decode("utf-8", "replace"))
