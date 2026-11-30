"""Find useful searches in a Google Search Console export. The file stays on this computer."""
import csv
import re

from .page import squash
from .schema import has_name

MOST_ROWS = 50_000
MOST_SHOWN = 25
ENOUGH_SEEN = 10
LOW_CLICKS = 0.01
STARTS = re.compile(r"(how|what|why|when|where|who|which|can|do|does|is|are|should|will)\s", re.I)
COLUMNS = {"top queries": "search", "query": "search", "queries": "search", "clicks": "clicks",
           "impressions": "impressions", "position": "position"}


def find(path, names):
    try:
        return read(path, names)
    except (csv.Error, UnicodeDecodeError):
        raise ValueError("This file could not be read. It needs to be Queries.csv, saved as CSV (UTF-8).") from None


def read(path, names):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        head = [COLUMNS.get(cell.strip().lower()) for cell in next(rows, [])]
        if not {"search", "clicks", "impressions", "position"} <= set(head):
            raise ValueError("This needs Queries.csv from Search Console, exported in English.")
        found, bad = [], 0
        for row in rows:
            if len(found) + bad >= MOST_ROWS:
                break
            if not row:
                continue
            cells = {name: cell for name, cell in zip(head, row) if name}
            try:
                found.append({"search": squash(cells["search"])[:200], "clicks": int(cells["clicks"].replace(",", "")),
                              "impressions": int(cells["impressions"].replace(",", "")),
                              "position": round(float(cells["position"].replace(",", "")), 1)})
            except (KeyError, ValueError):
                bad += 1
    named, others = [], []
    for row in found:
        (named if any(has_name(name, row["search"]) for name in names) else others).append(row)

    def top(rows):
        return sorted(rows, key=lambda row: (-row["impressions"], row["search"]))[:MOST_SHOWN]

    seen = [row for row in others if row["impressions"] >= ENOUGH_SEEN]
    return {"rows": len(found), "rows_not_read": bad, "name_searches": len(named),
            "near_misses": top(row for row in seen if 4 <= row["position"] <= 20),
            "seen_but_not_clicked": top(row for row in seen if row["position"] < 4
                                        and row["clicks"] < LOW_CLICKS * row["impressions"]),
            "questions": top(row for row in others if STARTS.match(row["search"]) or row["search"].endswith("?")),
            "note": "Search Console leaves out rare searches, so this list is not complete. Positions are averages."}
