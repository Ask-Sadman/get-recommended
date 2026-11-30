"""Check what the agents say against what was read, then write the report."""
import html
import re
import urllib.parse

from . import checks, fetch, schema
from .page import NO_SPACES, squash
from .site import host_in, same_site

BRAND = "Ask Sadman"
BRAND_URL = "https://asksadman.com"
REPO_URL = "https://github.com/Ask-Sadman/get-recommended"
NO_PROMISE = "No one can promise that Google or an AI assistant will name a business. These fixes improve what they can read."
MOST_JUDGED = 60
MOST_REFUSED = 100
MEANINGFUL = 8
# Only these agents use the web. Any other agent has to use the saved pages as its evidence.
WEB_AGENTS = {"listings", "mentions", "who-shows-up"}
OFFICIAL = {"developers.google.com", "support.google.com", "search.google.com", "web.dev", "schema.org", "www.w3.org",
            "developers.openai.com", "docs.perplexity.ai", "support.claude.com", "www.bing.com", "support.apple.com"}
FIELDS = ("title", "why", "fix")
NAMES = {"high": "Fix first", "medium": "Fix next", "low": "Small things"}


def clean_address(value):
    """Return an address in its one normal form, or an empty string if it is not safe to show as a link."""
    try:
        return fetch.parse(value).url
    except fetch.Blocked:
        return ""


def official(value):
    """Keep a source only if it is a plain page on an official site. Links can be used to carry data away."""
    url = clean_address(value)
    return url if url.startswith("https://") and host_in(url) in OFFICIAL and "?" not in url else ""


def weight(quote):
    """Count the letters and numbers in a quote. Letters in languages without spaces count twice."""
    letters = re.sub(r"[\W_]", "", squash(quote))
    return len(letters) + len(NO_SPACES.findall(letters))


def words_on(page):
    return schema.plain(" ".join([page.get("title", ""), page.get("description", ""), page.get("text", "")]
                                 + page.get("phones", []) + page.get("jsonld", [])))


def check_evidence(item, pages, host, from_web):
    """Return the checked evidence and an empty reason, or nothing and the reason it was refused."""
    url = clean_address(item.get("url")) if isinstance(item, dict) else ""
    if not url:
        return None, "the evidence has no web address"
    if not isinstance(item.get("detail"), str) or not squash(item["detail"]):
        return None, "the evidence has no detail"
    page, quote = pages.get(url), item.get("quote") or ""
    if page is None and same_site(host, host_in(url)):
        return None, "that page was not read"
    if page is None and not from_web:
        return None, "this agent can only use saved pages"
    if not isinstance(quote, str):
        return None, "the quote is not text"
    quote = squash(quote) if weight(quote) else ""
    if page is not None and quote and schema.plain(quote) not in words_on(page):
        return None, "the quote is not on that page"
    return {"url": url, "detail": squash(item["detail"])[:400], "quote": quote[:300],
            "checked": page is not None and weight(quote) >= MEANINGFUL}, ""


def check_finding(finding, pages, host, from_web):
    if not isinstance(finding, dict):
        return None, "not a finding"
    for field in FIELDS:
        if not isinstance(finding.get(field), str) or not squash(finding[field]):
            return None, field + " is missing"
    if finding.get("level") not in checks.LEVELS:
        return None, "level is not high, medium or low"
    if not isinstance(finding.get("evidence"), list) or not finding["evidence"]:
        return None, "there is no evidence"
    evidence = []
    for item in finding["evidence"][:checks.MOST_EVIDENCE]:
        checked, reason = check_evidence(item, pages, host, from_web)
        if reason:
            return None, reason
        evidence.append(checked)
    # "High" is kept for problems the script can find on a saved page.
    supported = any(item["checked"] for item in evidence)
    return {"level": finding["level"] if supported or finding["level"] != "high" else "medium", "basis": "judged",
            "count": len(finding["evidence"]), "source": official(finding.get("source")), "evidence": evidence,
            **{field: squash(finding[field])[:600] for field in FIELDS}}, ""


def sort_judged(batches, site):
    """Split the findings into those with support and those without. Each batch is an agent's name and its findings."""
    pages = {clean_address(p["url"]): p for p in site["pages"] if "title" in p}
    kept, refused, used = [], [], set()
    for agent, findings in batches:
        for finding in findings:
            result, reason = check_finding(finding, pages, site["host"], agent in WEB_AGENTS)
            if len(kept) >= MOST_JUDGED:
                result, reason = None, "over the limit of %d findings" % MOST_JUDGED
            if reason:
                title = finding.get("title") if isinstance(finding, dict) else ""
                if len(refused) < MOST_REFUSED:
                    refused.append({"title": (squash(title) if isinstance(title, str) else "")[:120] or "Untitled", "why": reason})
                continue
            wanted = finding["id"] if isinstance(finding.get("id"), str) else finding["title"]
            name = re.sub(r"[^a-z0-9]+", "-", wanted[:200].lower()).strip("-")[:60] or "finding"
            unique, number = name, 2
            while unique in used:
                unique, number = "%s-%d" % (name, number), number + 1
            used.add(unique)
            kept.append(dict(result, id=unique, agent=agent))
    return kept, refused


def build(site, findings, refused, speed, ran=()):
    ordered = sorted(findings, key=lambda f: (checks.LEVELS.index(f["level"]), f["basis"] != "measured"))
    return {"host": site["host"], "checked_at": re.sub(r"T(\d\d:\d\d):\d\dZ$", r" at \1 UTC", site.get("checked_at", "")), "pages_read": sum("title" in p for p in site["pages"]),
            "pages_tried": len(site["pages"]), "more_pages_found": site.get("more_pages_found", False),
            "bots": site["robots"]["bots"], "findings": ordered, "refused": refused, "speed": speed, "not_opened": dict(sorted(site.get("not_opened", {}).items(), key=lambda pair: (-pair[1], pair[0]))[:10]),
            "ran": [{"name": re.sub(r"[^a-z0-9-]+", "-", name.lower())[:40], "checked": squash(note)[:500]} for name, note in ran]}


def speed_line(speed):
    if not speed or not speed.get("measured"):
        return "Speed: not measured." + (" " + speed["why"] if speed and speed.get("why") else "")
    return "Speed: " + speed["summary"]


def facts(result):
    lines = ["Pages read: %d of %d tried.%s" % (result["pages_read"], result["pages_tried"],
                                                " The site has more pages that were not checked." if result["more_pages_found"] else "")]
    if result["not_opened"]:
        lines.append("Links not opened: %d (%s)." % (sum(result["not_opened"].values()), ", ".join(
            "%d %s" % (count, why) for why, count in result["not_opened"].items())))
    lines.append(speed_line(result["speed"]))
    lines.append("Checks by Claude: %s." % (", ".join(r["name"] for r in result["ran"]) or "none ran"))
    if result["refused"]:
        lines.append("Claims without enough proof: %d left out." % len(result["refused"]))
    return lines


def access(value):
    return {True: "Allowed", False: "Blocked", None: "Unknown"}[value]


def safe_md(text):
    text = html.escape(squash(str(text)), quote=False)
    text = re.sub(r"([\\`*_\[\]()#|!~])", r"\\\1", text)
    # Some viewers turn plain addresses into links. This keeps words from a website from becoming links.
    return text.replace("://", "&#58;//").replace("www.", "www&#46;").replace("@", "&#64;")


def link_md(url):
    return "<" + urllib.parse.quote(url, safe="/%:@!$&'*+,;=~-._?#") + ">"


def to_markdown(result):
    out = ["# Get Recommended: %s" % safe_md(result["host"]), "", "Checked %s. By [%s](%s)." % (
        safe_md(result["checked_at"] or "on an unknown date"), BRAND, BRAND_URL), "", NO_PROMISE, ""]
    out += ["- " + safe_md(line) for line in facts(result)]
    if not result["findings"]:
        out += ["", "## No problems found", "", "This covers the checks that ran and the pages that were read, nothing more."]
    for level in checks.LEVELS:
        group = [f for f in result["findings"] if f["level"] == level]
        if group:
            out += ["", "## " + NAMES[level]]
        for f in group:
            out += ["", "### " + safe_md(f["title"]), "", "`%s` · %s" % (f["id"], basis(f)), "",
                    "**Why it matters:** " + safe_md(f["why"]), "", "**What to do:** " + safe_md(f["fix"]), ""]
            for item in f["evidence"]:
                quote = " Quote: “%s”" % safe_md(item["quote"]) if item.get("quote") else ""
                out.append("- %s %s%s" % (link_md(item["url"]), safe_md(item["detail"]), quote))
            if f["count"] > len(f["evidence"]):
                out.append("- And %d more." % (f["count"] - len(f["evidence"])))
            if f["source"]:
                out += ["", "Source: " + link_md(f["source"])]
    if result["ran"]:
        out += ["", "## What Claude says it checked", ""] + ["- %s: %s" % (r["name"], safe_md(r["checked"])) for r in result["ran"]]
    if result["bots"]:
        out += ["", "## Who robots.txt lets read the home page", "", "| Bot | Used for | Kind | Home page |", "|---|---|---|---|"]
        out += ["| %s | %s | %s | %s |" % (b["name"], b["owner"], b["use"], access(b["home"])) for b in result["bots"]]
        out += ["", "Blocking a training bot is your choice. It is not counted as a problem.",
                "Some firewalls block bots in ways robots.txt does not show."]
    return "\n".join(out) + "\n"


def basis(finding):
    return "Measured by a script" if finding["basis"] == "measured" else "Judged by Claude, so check it yourself"


CSS = """:root{--ground:#F2E8D5;--paper:#fff;--ink:#1d1a16;--soft:#5c5344;--blue:#1F3FB5;--orange:#FF8A00;--line:#d9cbb0}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font:17px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main,header,footer{max-width:860px;margin:auto;padding:24px 20px}.mark{font-weight:800;font-size:22px;text-decoration:none;color:var(--blue)}
.mark span{color:var(--orange)}h1{font-size:clamp(30px,6vw,46px);line-height:1.08;margin:18px 0 10px;overflow-wrap:anywhere}
h2{margin:40px 0 12px}h3{margin:0 0 4px;font-size:20px;overflow-wrap:anywhere}a{color:var(--blue);overflow-wrap:anywhere}
.card{background:var(--paper);border:2px solid var(--ink);border-radius:14px;padding:18px 20px;margin:14px 0}
.card.high{border-left:12px solid var(--orange)}.card.medium{border-left:12px solid var(--blue)}.soft{color:var(--soft);font-size:15px}
li{overflow-wrap:anywhere;margin:4px 0}blockquote{margin:4px 0;padding-left:12px;border-left:3px solid var(--line)}
.wide{overflow-x:auto}table{border-collapse:collapse;width:100%;background:var(--paper)}th,td{text-align:left;padding:9px 12px;border:1px solid var(--line)}
@media print{body{background:#fff}.card{break-inside:avoid}}"""


def to_html(result):
    def e(text):
        return html.escape(squash(str(text)), quote=True)

    def link(url, words=None):
        return '<a href="%s" rel="noopener noreferrer nofollow">%s</a>' % (e(url), e(words or url))

    parts = ["<h1>%s</h1>" % e(result["host"]), '<p class="soft">Checked %s</p>' % e(result["checked_at"] or "on an unknown date"),
             "<p>%s</p>" % e(NO_PROMISE), "<ul>%s</ul>" % "".join("<li>%s</li>" % e(line) for line in facts(result))]
    if not result["findings"]:
        parts.append("<h2>No problems found</h2><p>This covers the checks that ran and the pages that were read, nothing more.</p>")
    for level in checks.LEVELS:
        group = [f for f in result["findings"] if f["level"] == level]
        if group:
            parts.append("<h2>%s</h2>" % NAMES[level])
        for f in group:
            rows = "".join("<li>%s %s%s</li>" % (
                link(i["url"]), e(i["detail"]), "<blockquote>%s</blockquote>" % e(i["quote"]) if i.get("quote") else "")
                for i in f["evidence"])
            if f["count"] > len(f["evidence"]):
                rows += "<li>And %d more.</li>" % (f["count"] - len(f["evidence"]))
            source = '<p class="soft">Source: %s</p>' % link(f["source"]) if f["source"] else ""
            parts.append('<section class="card %s"><h3>%s</h3><p class="soft">%s</p><p><strong>Why it matters:</strong> %s</p>'
                         "<p><strong>What to do:</strong> %s</p><ul>%s</ul>%s</section>"
                         % (level, e(f["title"]), basis(f), e(f["why"]), e(f["fix"]), rows, source))
    if result["ran"]:
        parts.append("<h2>What Claude says it checked</h2><ul>%s</ul>" % "".join(
            "<li><strong>%s:</strong> %s</li>" % (e(r["name"]), e(r["checked"])) for r in result["ran"]))
    if result["bots"]:
        rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            e(b["name"]), e(b["owner"]), e(b["use"]), access(b["home"])) for b in result["bots"])
        parts.append('<h2>Who robots.txt lets read the home page</h2><div class="wide"><table><tr><th>Bot</th><th>Used for</th>'
                     "<th>Kind</th><th>Home page</th></tr>%s</table></div><p class=\"soft\">Blocking a training bot is your "
                     "choice. It is not counted as a problem. Some firewalls block bots in ways robots.txt does not show.</p>" % rows)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<meta name="robots" content="noindex"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Get Recommended: %s</title>'
            "<style>%s</style></head><body><header><a class=\"mark\" href=\"%s\">ask<span>sadman</span></a></header><main>%s</main>"
            '<footer class="soft">Made with %s by %s.</footer></body></html>\n'
            % (e(result["host"]), CSS, BRAND_URL, "".join(parts), link(REPO_URL, "Get Recommended"), BRAND))
