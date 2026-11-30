"""Keep a record of what AI tools answer, and compare answers without reading too much into a few."""
import datetime
import json
import os
import re
import stat
import urllib.parse

from .page import INVISIBLE, squash
from .report import clean_address
from .schema import has_name, plain
from .site import same_site

ENOUGH = 3
MOST_TEXT = 20_000
MOST_LINKS = 100
SERPAPI = "https://serpapi.com/search.json"
AUTOMATIC = {"google-ai-mode": 1, "google-ai-overview": 2}  # The most searches one answer can use.


WORD_KEYS = ("title", "snippet", "code", "feature")
WORD_LISTS = ("table", "product_labels", "values")


class Problem(Exception):
    """Something the person needs to fix. The message never holds a key."""


def label(words, size=60):
    return squash(words)[:size]


def same_answer(record):
    """Two shown answers with this same result are the same answer."""
    return (record["run"], record["question"], record["engine"], plain(record["text"]))


def make(question, engine, text, links, run, how, shown):
    return {"date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run": label(run), "question": label(question, 300), "engine": label(engine, 40).lower(),
            "how": how, "shown": bool(shown), "text": INVISIBLE.sub("", text[:MOST_TEXT]),
            "links": [link for link in dict.fromkeys(links[:1000]) if clean_address(link)][:MOST_LINKS]}


def links_in(text):
    found = []
    for link in re.findall(r"https?://[^\s<>\"'\]]+", text):
        link = link.rstrip(".,;:!?*")
        while link.endswith(")") and link.count(")") > link.count("("):
            link = link[:-1].rstrip(".,;:!?*")
        found.append(link)
    return found


def host_of(link):
    try:
        host = (urllib.parse.urlsplit(link).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def judge(record, names, host):
    named = any(has_name(name, record["text"]) for name in names)
    hosts = list(dict.fromkeys(filter(None, map(host_of, record["links"]))))
    ours = [h for h in hosts if same_site(host, h) or h.endswith("." + host_of("https://" + host))]
    return {"named": named, "cited": bool(ours), "others": [h for h in hosts if h not in ours]}


def grouped(records):
    groups = {}
    for record in records:
        groups.setdefault((record["question"], record["engine"]), []).append(record)
    return groups


def count(records, names, host):
    shown = [judge(r, names, host) for r in records if r["shown"]]
    others = {}
    for result in shown:
        for other in result["others"]:
            others[other] = others.get(other, 0) + 1
    return {"checked": len(records), "shown": len(shown), "named": sum(r["named"] for r in shown),
            "cited": sum(r["cited"] for r in shown),
            "others": sorted(others.items(), key=lambda pair: (-pair[1], pair[0]))[:10]}


def summary(records, names, host):
    rows = []
    for run in dict.fromkeys(r["run"] for r in records):
        for (question, engine), group in grouped([r for r in records if r["run"] == run]).items():
            rows.append(dict(count(group, names, host), run=run, question=question, engine=engine))
    return rows


def compare(records, names, host, before, after):
    rows = []
    for (question, engine), group in grouped([r for r in records if r["run"] in (before, after)]).items():
        one = count([r for r in group if r["run"] == before], names, host)
        two = count([r for r in group if r["run"] == after], names, host)
        row = {"question": question, "engine": engine}
        for key in ("named", "cited"):
            row[key] = {"before": "%d of %d" % (one[key], one["shown"]), "after": "%d of %d" % (two[key], two["shown"]),
                        "reading": reading(one[key], one["shown"], two[key], two["shown"])}
        rows.append(row)
    return rows


def reading(hits_before, total_before, hits_after, total_after):
    if min(total_before, total_after) < ENOUGH:
        return "too few answers"
    # Multiplying across avoids rounding. 2 x the difference >= 1 means a change of at least half.
    difference = hits_after * total_before - hits_before * total_after
    if 2 * abs(difference) < total_before * total_after:
        return "about the same"
    return ("more" if difference > 0 else "less") + " often in this sample"


def save(path, records):
    with open(path, "a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")


def load(path):
    records = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if (not all(isinstance(record[key], str) for key in ("run", "question", "engine", "text"))
                        or not isinstance(record["links"], list) or not all(isinstance(link, str) for link in record["links"])
                        or not isinstance(record["shown"], bool)):
                    raise ValueError
            except (ValueError, TypeError, KeyError, RecursionError):
                raise ValueError("line %d of the answers file is damaged" % number) from None
            records.append(record)
    return records


def read_key(variable, path):
    """Find a key in the environment, or in a file only its owner can read."""
    value = os.environ.get(variable, "").strip()
    if value or not os.path.isfile(path):
        return value
    if os.name == "posix" and os.stat(path).st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise Problem("Other people on this computer can read your key file. Run: chmod 600 " + path)
    with open(path, encoding="utf-8") as handle:
        return handle.read(500).strip()


def most_searches(engines):
    """The most searches needed for this list, which names an engine once for each answer."""
    return sum(AUTOMATIC[engine] for engine in engines)


def ask_serpapi(client, key, question, engine, run):
    if engine == "google-ai-mode":
        answer = call(client, key, {"engine": "google_ai_mode", "q": question})
    else:
        answer = call(client, key, {"engine": "google", "q": question}).get("ai_overview") or {}
        if isinstance(answer, dict) and answer.get("page_token") and not answer.get("text_blocks"):
            answer = call(client, key, {"engine": "google_ai_overview", "page_token": answer["page_token"]}).get("ai_overview") or {}
    if not isinstance(answer, dict):
        answer = {}
    text = "\n".join(words_in(answer.get("text_blocks")))
    references = answer.get("references")
    links = [r.get("link") for r in references if isinstance(r, dict)] if isinstance(references, list) else []
    return make(question, engine, text, [link for link in links if isinstance(link, str)], run, "serpapi", bool(text))


def call(client, key, options):
    # no_cache matters: without it, asking three times can return one saved answer three times.
    page = client.get(SERPAPI + "?" + urllib.parse.urlencode(dict(options, no_cache="true", api_key=key)),
                      lambda url: "the key is only for SerpApi")
    if page.error or page.stopped or page.status == 0:
        raise Problem("SerpApi could not be reached.")
    if page.status == 401:
        raise Problem("SerpApi did not accept the key.")
    if page.status == 429:
        raise Problem("SerpApi says this account is out of searches, or is searching too fast.")
    try:
        data = json.loads(page.text)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise Problem("SerpApi sent a reply that could not be read.")
    if "hasn't returned any results" in str(data.get("error", "")):
        return {}
    if page.status != 200 or data.get("error"):
        raise Problem("SerpApi could not finish a search. Check your account on its website.")
    return data


def words_in(blocks):
    """Collect the words in an answer, including nested lists, with a limit on how many parts are read."""
    waiting, found, steps = [blocks], [], 0
    while waiting and steps < 2000:
        value, steps = waiting.pop(0), steps + 1
        if isinstance(value, list):
            waiting = value[:500] + waiting
        elif isinstance(value, dict):
            found += [squash(value[k]) for k in WORD_KEYS if isinstance(value.get(k), str) and value[k].strip()]
            waiting = ([value[k] for k in ("list", "text_blocks", "comparison") if isinstance(value.get(k), list)]
                       + [{"cells": value[k]} for k in WORD_LISTS if isinstance(value.get(k), list)] + waiting)
            for cell in value.get("cells", [])[:500] if isinstance(value.get("cells"), list) else []:
                row = cell if isinstance(cell, list) else [cell]
                found.append(" | ".join(squash(part) for part in row[:50] if isinstance(part, str)))
    return found
