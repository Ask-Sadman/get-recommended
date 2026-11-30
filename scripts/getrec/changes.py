"""Compare two readings of one site."""
from . import checks, schema
from .site import host_in, key_of, same_site

WORD_CHANGE = 0.3
MOST_WORDS = 300


def compare(old, new):
    if not same_site(old["host"], new["host"]):
        raise ValueError("These readings are from different sites.")
    before = {key_of(p["asked"]): p for p in old["pages"]}
    after = {key_of(p["asked"]): p for p in new["pages"]}
    found = []

    def add(page, kind, level, was, now):
        found.append({"url": page["url"], "kind": kind, "level": level, "before": was[:MOST_WORDS],
                      "after": now[:MOST_WORDS]})

    readable = [reading["robots"]["readable"] for reading in (old, new)]
    if readable[0] != readable[1]:
        add(new["pages"][0], "robots.txt", "check", *["read" if known else "could not be read" for known in readable])
    for key, a in before.items():
        b = after.get(key)
        if b is None:
            add(a, "not read this time", "check", "read", "It may still exist. The reading has a page limit.")
            continue
        if checks.unsure(a) or checks.unsure(b):
            if outcome(a) != outcome(b):
                add(b, "could not compare", "check", outcome(a), outcome(b))
            continue
        if outcome(a) != outcome(b):
            add(b, "status", "check" if opened(b) else "warning", outcome(a), outcome(b))
        if all(readable) and a["blocked_bots"] != b["blocked_bots"]:
            worse = set(b["blocked_bots"]) - set(a["blocked_bots"])
            add(b, "blocked bots", "warning" if worse & set(checks.SEARCH_BOTS) else "check",
                ", ".join(a["blocked_bots"]), ", ".join(b["blocked_bots"]))
        if "title" in a and "title" in b:
            _compare_words(a, b, add)
    for key, b in after.items():
        if key not in before:
            add(b, "new in this reading", "check", "not read", "read")
    return sorted(found, key=lambda change: change["level"] != "warning")


def opened(page):
    return not page["error"] and not page["left_site"] and 200 <= page["status"] < 300


def outcome(page):
    if page["left_site"]:
        return "sends people to " + host_in(page["next_url"])
    return page["error"] or str(page["status"])


def main_heading(page):
    return next((words for level, words in page["headings"] if level == 1), "")


def _compare_words(a, b, add):
    rules = [", ".join(sorted(checks.directives(p))) for p in (a, b)]
    if rules[0] != rules[1]:
        worse = (checks.hidden(b) and not checks.hidden(a)) or (checks.previews_off(b) and not checks.previews_off(a))
        add(b, "search rules", "warning" if worse else "check", *rules)
    if a["canonicals"] != b["canonicals"]:
        add(b, "canonical", "warning", ", ".join(a["canonicals"]), ", ".join(b["canonicals"]))
    kinds = [("title", lambda p: p["title"]), ("description", lambda p: p["description"]), ("main heading", main_heading),
             ("structured data", lambda p: ", ".join(sorted(schema.check(p["jsonld"], "", [])["types"])))]
    if a["truncated"] or b["truncated"]:
        kinds = []  # The part that seems to have changed may be the part that was not read.
    for kind, get in kinds:
        if get(a) != get(b):
            add(b, kind, "check", get(a), get(b))
    if not kinds:
        return
    if abs(a["words"] - b["words"]) > WORD_CHANGE * max(a["words"], b["words"], 1):
        add(b, "words", "check", str(a["words"]), str(b["words"]))
