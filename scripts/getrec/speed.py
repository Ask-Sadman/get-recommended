"""Ask Google's PageSpeed service how fast a page is. If it cannot say, the result is "not measured"."""
import json
import urllib.parse

from . import fetch

SERVICE = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"
BY_HAND = "You can test the page yourself at https://pagespeed.web.dev"
# Google's limits for a good visit: https://web.dev/articles/vitals
METRICS = [("LCP", "LARGEST_CONTENTFUL_PAINT_MS", 2500, 1000, "%.1f s"),
           ("INP", "INTERACTION_TO_NEXT_PAINT", 200, 1, "%d ms"),
           ("CLS", "CUMULATIVE_LAYOUT_SHIFT_SCORE", 10, 100, "%.2f")]


def measure(client, url, key):
    options = {"url": fetch.parse(url).url, "strategy": "mobile", "category": "performance"}
    if key:
        options["key"] = key
    page = client.get(SERVICE + "?" + urllib.parse.urlencode(options), lambda address: "the key is only for Google")
    if page.status == 429:
        return missing("Google's free allowance is used up. Your own free key has its own allowance.")
    if page.error or page.stopped or page.status != 200:
        return missing("Google's speed service did not finish the test.")
    try:
        data = json.loads(page.text)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return missing("Google's speed service sent a reply that could not be read.")
    return visitors(data) or lab(data) or missing("Google's speed service had no result for this page.")


def missing(why):
    return {"measured": False, "why": why + " " + BY_HAND}


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def part(data, *keys):
    for key in keys:
        data = data.get(key) if isinstance(data, dict) else None
    return data


def visitors(data):
    found = []
    for name, field, limit, divide, style in METRICS:
        value = part(data, "loadingExperience", "metrics", field, "percentile")
        if number(value):
            found.append({"name": name, "value": style % (value / divide), "good": value <= limit})
    if not found:
        return None
    kind = "visitors to the whole site" if part(data, "loadingExperience", "origin_fallback") else "visitors"
    words = ", ".join("%s %s (%s)" % (m["name"], m["value"], "good" if m["good"] else "needs work") for m in found)
    return {"measured": True, "kind": kind, "metrics": found, "summary": "real %s on phones. %s." % (kind, words)}


def lab(data):
    score = part(data, "lighthouseResult", "categories", "performance", "score")
    if not number(score):
        return None
    return {"measured": True, "kind": "lab test", "metrics": [],
            "summary": "one Google lab test gave %d of 100. This is a test, not real visitors." % round(score * 100)}
