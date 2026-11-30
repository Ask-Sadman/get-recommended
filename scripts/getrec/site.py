"""Read a small part of one website, politely, and save what was found."""
import datetime
import re
import secrets
import time
import urllib.parse

from . import fetch, page, robots

VERSION = 1
NORMAL_PAGES = 20
MOST_PAGES = 50
MOST_SITEMAPS = 10
MOST_SITEMAP_URLS = 2000
PAUSE_SECONDS = 0.5
OUR_NAME = "GetRecommended"
ROBOTS_NO = "robots.txt asks this tool not to open it"
LOC = re.compile(r"<loc>\s{0,50}(?:<!\[CDATA\[)?([^<\]]{1,2100})", re.I)
NOT_PAGES = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".ico", ".mp4", ".mov", ".webm", ".mp3",
             ".wav", ".zip", ".gz", ".rar", ".dmg", ".exe", ".css", ".js", ".json", ".xml", ".rss", ".woff", ".woff2",
             ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt")
# A firewall can answer 200 with one of these pages. Its words are not the site's words.
VISITOR_CHECK = "the site showed a check for automated visits"
VISITOR_TITLES = re.compile(r"(just a moment|attention required|access denied|are you a robot|verify(ing)? (you|your)|"
                            r"checking your browser|pardon our interruption|security check|one more step)"
                            r"( (connection|browser|are human|request))*[.!?\u2026]*( \|.{0,30})?", re.I)
CHECK_WORDS = 300
# A visit to one of these could change something, so they are never opened.
ACTIONS = re.compile(r"(^|[/_\-.=&?])(log-?out|sign-?out|log-?in|sign-?in|cart|checkout|basket|add-to-cart|delete|"
                     r"unsubscribe|wp-admin|wp-login|admin|account)([/_\-.=&?]|$)", re.I)


def same_site(host, other):
    def bare(name):
        name = name.lower().rstrip(".")
        return name[4:] if name.startswith("www.") else name
    return bool(other) and bare(host) == bare(other)


def host_in(url):
    return (urllib.parse.urlsplit(url).hostname or "").lower()


def origin_of(url):
    parts = urllib.parse.urlsplit(url)
    return "%s://%s" % (parts.scheme, parts.netloc)


def could_change(url):
    parts = urllib.parse.urlsplit(url)
    return bool(ACTIONS.search(urllib.parse.unquote(parts.path + "?" + parts.query)))


def why_not(url, host):
    parts = urllib.parse.urlsplit(url)
    if not same_site(host, host_in(url)):
        return "another site"
    if parts.query:
        return "has a ? in it"
    if parts.path.lower().endswith(NOT_PAGES):
        return "not a page"
    if could_change(url):
        return "could change something"
    return ""


def key_of(url):
    """Two addresses with the same key are treated as one page."""
    parts = urllib.parse.urlsplit(url)
    host = host_in(url)
    return (host[4:] if host.startswith("www.") else host, parts.path.rstrip("/") or "/", parts.query)


def is_html(result):
    kind = result.headers.get("content-type", "").lower()
    return not kind or "html" in kind


class Collector:
    """Opens addresses on one site. Each address, including every redirect, is checked before it is opened."""

    def __init__(self, client, wait, host):
        self.client, self.wait, self.host, self.first = client, wait, host, True
        self.known = {}  # the robots.txt rules and status for each origin, such as https://www.example.com

    def get(self, url, allow):
        if not self.first:
            self.wait(PAUSE_SECONDS)
        self.first = False
        return self.client.get(url, allow)

    def rules_for(self, url):
        origin = origin_of(url)
        if origin not in self.known:
            self.known[origin] = (None, 0)
            try:
                answer = self.get(origin + "/robots.txt", self.why_not_file)
                rules = None if answer.error or answer.stopped else robots.from_response(answer.status, answer.text)
                self.known[origin] = (rules, answer.status)
            except fetch.Blocked:
                pass
        return self.known[origin]

    def why_not_file(self, url):
        """Check a robots.txt or sitemap address. Sitemap addresses often have a ? in them."""
        if not same_site(self.host, host_in(url)):
            return "another site"
        return "could change something" if could_change(url) else ""

    def why_not_robots(self, url):
        rules = self.rules_for(url)[0]
        if rules is None:
            return "robots.txt could not be read"
        return "" if rules.allowed(OUR_NAME, path_of(url)) else "robots.txt"

    def why_not_sitemap(self, url):
        return self.why_not_file(url) or self.why_not_robots(url)

    def why_not_page(self, url):
        return why_not(url, self.host) or self.why_not_robots(url)

    def why_not_home(self, url):
        if not same_site(self.host, host_in(url)):
            raise fetch.Blocked("this address sends visitors to %s. If that is the right site, check it instead."
                                % host_in(url))
        if could_change(url):
            return "could change something"
        rules = self.rules_for(url)[0]
        return "robots.txt" if rules and not rules.allowed(OUR_NAME, path_of(url)) else ""

    def sitemap_urls(self, starts):
        """Return the page addresses in the sitemaps, and how each sitemap file answered."""
        waiting, seen, found, files = list(starts), set(), [], []
        while waiting and len(files) < MOST_SITEMAPS and len(found) < MOST_SITEMAP_URLS:
            url = waiting.pop(0)
            if url in seen or not url:
                continue
            seen.add(url)
            reason = self.why_not_sitemap(url)
            if reason:
                files.append({"url": url, "status": 0, "error": "not opened: " + reason})
                continue
            try:
                result = self.get(url, self.why_not_sitemap)
            except fetch.Blocked as problem:
                files.append({"url": url, "status": 0, "error": str(problem)})
                continue
            error = result.error or ("redirect not followed: " + result.stopped if result.stopped else "")
            files.append({"url": url, "status": result.status, "error": error})
            if result.status != 200 or error:
                continue
            listed = bool(re.search(r"<sitemapindex[\s>]", result.text[:2000], re.I))
            # Addresses are picked out as text. The file is never opened as XML, which avoids XML attacks.
            for number, match in enumerate(LOC.finditer(result.text)):
                if number >= 5 * MOST_SITEMAP_URLS or len(found) >= MOST_SITEMAP_URLS or len(waiting) > 100:
                    break
                place = page.complete(url, page.unescape(match.group(1)))
                if place and same_site(self.host, host_in(place)):
                    (waiting if listed else found).append(place)
        return found, files


def describe(asked, result, host):
    entry = {"url": result.url, "asked": asked, "status": result.status, "redirects": result.redirects,
             "seconds": result.seconds, "bytes": result.size, "truncated": result.truncated, "error": result.error,
             "header_robots": page.header_rules(result.robots_headers), "stopped": result.stopped,
             "next_url": result.next_url, "left_site": result.stopped == "another site"}
    if 200 <= result.status < 300 and not result.error and is_html(result):
        try:
            facts = page.read(result.text, result.url)
        except Exception:  # One strange page should not stop the whole check.
            entry["error"] = "this tool could not read the page"
            return entry
        if facts["words"] < CHECK_WORDS and VISITOR_TITLES.fullmatch(facts["title"]):
            entry["error"] = VISITOR_CHECK
        else:
            entry.update(facts)
            entry["truncated"] = result.truncated or facts["partial"]
    return entry


def open_home(reader, start):
    if could_change(start):
        raise fetch.Blocked("that address could change something. Use the home page address.")
    rules = reader.rules_for(start)[0]
    if rules and not rules.allowed(OUR_NAME, path_of(start)):
        return fetch.Page(url=start, error=ROBOTS_NO)
    result = reader.get(start, reader.why_not_home)
    if result.stopped:
        result.error = ROBOTS_NO if result.stopped == "robots.txt" else "its redirect could change something"
    return result


def collect(start, client, max_pages=NORMAL_PAGES, wait=time.sleep):
    limit = max(1, min(int(max_pages), MOST_PAGES))
    start = start.strip()
    if "://" not in start:
        start = "https://" + start
    target = fetch.parse(start)
    start, host = target.url, target.host
    reader = Collector(client, wait, host)
    first = open_home(reader, start)
    home = describe(start, first, host)
    origin = origin_of(first.url)
    rules, robots_status = reader.rules_for(first.url)

    skipped, not_opened = [], {}
    pages, seen, waiting = [home], {key_of(start), key_of(first.url)}, []
    listed, files, missing = [], [], None
    if rules:
        starts = [page.complete(origin, s) for s in rules.sitemaps] or [origin + "/sitemap.xml"]
        listed, files = reader.sitemap_urls(starts)
        waiting = home.get("links", []) + listed
        made_up = origin + "/get-recommended-missing-" + secrets.token_hex(6)
        if not first.error and not reader.why_not_page(made_up):
            try:
                result = reader.get(made_up, reader.why_not_page)
                if not result.stopped:
                    missing = {"url": made_up, "status": result.status, "error": result.error}
            except fetch.Blocked:
                pass

    def skip(url, reason):
        if reason != "another site":
            not_opened[reason] = not_opened.get(reason, 0) + 1
            if len(skipped) < 200:
                skipped.append({"url": url, "why": reason})

    place = 0
    while place < len(waiting) and len(pages) < limit:
        url, place = waiting[place], place + 1
        if key_of(url) in seen:
            continue
        seen.add(key_of(url))
        reason = reader.why_not_page(url)
        if reason:
            skip(url, reason)
            continue
        try:
            result = reader.get(url, reader.why_not_page)
        except fetch.Blocked as problem:
            skip(url, str(problem))
            continue
        seen.add(key_of(result.url))
        pages.append(describe(url, result, host))
        waiting += pages[-1].get("links", [])

    for entry in pages:
        known = reader.rules_for(entry["url"])[0]
        entry["blocked_bots"] = [bot.name for bot in robots.BOTS
                                 if known and not known.allowed(bot.name, path_of(entry["url"]))]
    more = any(key_of(u) not in seen and not why_not(u, host) for u in waiting[place:])
    return {
        "tool": "get-recommended", "version": VERSION,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "start": start, "host": host, "max_pages": limit, "more_pages_found": more,
        "robots": {"status": robots_status, "readable": rules is not None,
                   "bots": [{"name": b.name, "owner": b.owner, "use": b.use, "source": b.source,
                             "home": rules.allowed(b.name, path_of(first.url)) if rules else None}
                            for b in robots.BOTS]},
        "sitemaps": files, "sitemap_urls": len(listed), "skipped": skipped, "not_opened": not_opened,
        "missing_page": missing, "pages": pages,
    }


def path_of(url):
    parts = urllib.parse.urlsplit(url)
    return (parts.path or "/") + ("?" + parts.query if parts.query else "")
