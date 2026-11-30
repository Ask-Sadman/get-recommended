"""Turn what was read from a site into findings. Each one has proof and a source. There are no made-up scores."""
import urllib.parse

from . import fetch, robots, schema
from .page import squash
from .site import same_site

LEVELS = ["high", "medium", "low"]
MOST_EVIDENCE = 20
FEW_WORDS = 50
GOOGLE_READS = 2 * 1024 * 1024
SEARCH = "https://developers.google.com/search/docs/"
AI_GUIDE = SEARCH + "fundamentals/ai-optimization-guide"
SITEMAPS = SEARCH + "crawling-indexing/sitemaps/overview"
ROBOTS_TAG = SEARCH + "crawling-indexing/robots-meta-tag"
CANONICAL = SEARCH + "crawling-indexing/consolidate-duplicate-urls"
TITLES = SEARCH + "appearance/title-link"
SNIPPETS = SEARCH + "appearance/snippet"
RENDERING = SEARCH + "crawling-indexing/javascript/javascript-seo-basics"
STATUS = "https://developers.google.com/crawling/docs/troubleshooting/http-status-codes"
ROBOTS_TXT = "https://developers.google.com/crawling/docs/robots-txt/robots-txt-spec"
SOFT_404 = "https://developers.google.com/crawling/docs/troubleshooting/http-status-codes#soft-404-errors"
# Sites often give these answers only to automated visits. A 503 can also be a short break, so it proves nothing alone.
REFUSED = {401, 403, 407, 408, 425, 429, 451, 503, 999} | set(range(520, 531))
SITE_FAULTS = {fetch.EXPIRED, fetch.WRONG_NAME}
SEARCH_BOTS = {bot.name: bot for bot in robots.BOTS if bot.use == "search"}

SCHEMA_TEXT = {
    "schema-broken": ("medium", "Some structured data cannot be read",
                      "Search engines skip a block they cannot read.",
                      "Correct the block, then test the page in Google's Rich Results Test."),
    "schema-missing": ("medium", "Some structured data is missing a part Google needs",
                       "Without it, the page cannot get that kind of rich result.",
                       "Add the missing part, using only facts that are shown on the page."),
    "schema-mismatch": ("medium", "Some structured data does not match the page",
                        "Google asks for structured data to match what visitors can see.",
                        "Make the page and the structured data say the same thing."),
    "schema-own-reviews": ("low", "Your own reviews are marked up for stars",
                           "Google does not show stars for reviews a business publishes about itself.",
                           "Keep the reviews on the page for visitors. Take them out of the business's structured data."),
}


def directives(entry):
    return set(entry.get("robots", [])) | set(entry.get("header_robots", []))


def hidden(entry):
    return bool(directives(entry) & {"noindex", "none"})


def previews_off(entry):
    return any(rule.replace(" ", "") in ("nosnippet", "max-snippet:0") for rule in directives(entry))


def unsure(entry):
    """True when the visit failed in a way that may only affect this tool."""
    return entry["status"] in REFUSED or bool(entry["error"] and entry["error"] not in SITE_FAULTS)


def answer(entry):
    return entry["error"] or "The server answered %d." % entry["status"]


def same_page(one, two):
    a, b = urllib.parse.urlsplit(one), urllib.parse.urlsplit(two)
    return (same_site((a.hostname or "").lower(), (b.hostname or "").lower())
            and (a.path.rstrip("/"), a.query) == (b.path.rstrip("/"), b.query))


def run(site):
    findings = []
    pages = site["pages"]
    home = pages[0]
    read = [p for p in pages if "title" in p]
    public = [p for p in read if not hidden(p)]
    # Something that seems to be missing may be in the part of a huge page that was not read.
    whole = [p for p in public if not p["truncated"]]

    def add(name, level, title, why, fix, source, evidence):
        evidence = list(evidence)
        if evidence:
            findings.append({"id": name, "level": level, "title": title, "why": why, "fix": fix, "source": source,
                             "basis": "measured", "count": len(evidence), "evidence": evidence[:MOST_EVIDENCE]})

    def proof(entries, detail):
        return [{"url": p["url"], "detail": detail(p) if callable(detail) else detail} for p in entries]

    if unsure(home):
        add("home-not-checked", "medium", "The home page could not be checked",
            "The site may refuse or limit automated visits. That does not show that Google or visitors are refused.",
            "Open the page in a browser. Then use URL Inspection in Google Search Console to see what Google gets.",
            STATUS, proof([home], answer))
    elif home["error"] or not 200 <= home["status"] < 300:
        add("home-down", "high", "The home page did not open",
            "If a search engine gets the same answer, it cannot read the page.",
            "Find out why the server gave this answer, then check the page in a browser.",
            STATUS, proof([home], answer))
    if home["url"].startswith("http://"):
        add("not-https", "high", "The home page is not secure",
            "Visitors can be warned away from pages without https.", "Turn on https and send http visitors to it.",
            SEARCH + "appearance/page-experience", proof([home], "The final address starts with http."))
    if not site["robots"]["readable"] and not home["error"]:
        failing = 500 <= site["robots"]["status"] < 600 and site["robots"]["status"] not in REFUSED
        where = [{"url": urllib.parse.urljoin(home["url"], "/robots.txt"),
                  "detail": "The server answered %d." % site["robots"]["status"] if site["robots"]["status"]
                  else "The file could not be opened."}]
        if not failing:
            add("robots-not-checked", "low", "The robots.txt file could not be checked",
                "It may refuse this tool but still open for Google. The bot rules are unknown, so only the home page was tried.",
                "Open the file in a browser, then check the robots.txt report in Google Search Console.", ROBOTS_TXT, where)
    if not site["robots"]["readable"] and not home["error"] and failing:
        add("robots-failing", "high", "The robots.txt file is failing",
            "When this file gives a server error, Google can stop reading the site until it works.",
            "Make /robots.txt answer normally. If you do not need one, let it answer 404.", ROBOTS_TXT, where)

    add("google-blocked", "high", "Google is blocked from some pages",
        "robots.txt stops Googlebot, which also feeds AI Overviews and AI Mode, from reading them.",
        "If these pages should be found, change the robots.txt rule that covers them.", ROBOTS_TXT,
        proof([p for p in pages if "Googlebot" in p["blocked_bots"]], "Blocked for Googlebot."))
    others = [(p, [b for b in p["blocked_bots"] if b in SEARCH_BOTS and b != "Googlebot"]) for p in pages]
    add("ai-search-blocked", "medium", "Other search tools are blocked from some pages",
        "These bots find pages for search. They are separate from the bots that collect training data.",
        "If you want to be found there, allow these bots in robots.txt. You can still block the training bots.",
        "https://developers.openai.com/api/docs/bots",
        [{"url": p["url"], "detail": "Blocked: " + ", ".join("%s (%s)" % (b, SEARCH_BOTS[b].owner) for b in names) + "."}
         for p, names in others if names])

    tucked = [p for p in read if hidden(p)]
    home_hidden = home in tucked
    add("hidden-from-search", "high" if home_hidden else "low",
        "The home page is hidden from search" if home_hidden else "Some pages are hidden from search",
        "A noindex rule keeps a page out of Google, including its AI answers.",
        "Remove the rule from pages people should find." if home_hidden
        else "This is often on purpose. Check that none of these pages should be found.",
        ROBOTS_TAG, proof(tucked, lambda p: "Rules found: " + ", ".join(sorted(directives(p))) + "."))
    add("no-preview", "high", "Some pages tell Google not to use their words",
        "nosnippet and max-snippet:0 keep a page's words out of AI Overviews and AI Mode.",
        "Remove the rule if you want Google to use these pages in its answers.", ROBOTS_TAG,
        proof([p for p in public if previews_off(p)],
              lambda p: "Rules found: " + ", ".join(sorted(directives(p))) + "."))

    def canonical_problem(p):
        targets = [t for t in p["canonicals"] if t]
        if any(not same_page(targets[0], t) for t in targets[1:]):
            return "The page names more than one main address."
        if targets and not same_site(site["host"], (urllib.parse.urlsplit(targets[0]).hostname or "").lower()):
            return "The page says its main address is " + targets[0]
        return ""
    add("canonical-conflict", "high", "Some pages point search engines to the wrong address",
        "The canonical link tells search engines which address to show.",
        "Give each page one canonical link. It should usually point to the page itself.", CANONICAL,
        proof([p for p in public if canonical_problem(p)], canonical_problem))
    add("canonical-to-home", "medium", "Some pages name the home page as their main address",
        "This asks search engines to show the home page instead of these pages.",
        "If these pages should be found, point each canonical link to its own page.", CANONICAL,
        proof([p for p in public if p is not home and not same_page(p["url"], home["url"]) and any(p["canonicals"])
               and all(same_page(home["url"], t) for t in p["canonicals"] if t)], "Its canonical link is the home page."))

    add("broken-pages", "medium", "Some linked or listed pages do not open",
        "Visitors and search engines reach a dead end.",
        "Repair the page, or update its links and sitemap entry.", STATUS,
        proof([p for p in pages[1:] if not unsure(p) and not p["left_site"] and (p["error"] or p["status"] >= 400)], answer))
    add("not-checked", "low", "Some pages could not be checked",
        "The site may refuse or limit automated visits. This does not show that the pages are broken.",
        "Open these pages in a browser. Only fix the ones that fail there.", STATUS,
        proof([p for p in pages[1:] if unsure(p)], answer))
    made_up = site.get("missing_page")
    if made_up and not made_up["error"] and 200 <= made_up["status"] < 300:
        add("missing-pages-look-real", "low", "Pages that do not exist answer as if they do",
            "Google can treat this as an error, and broken links become harder to find.",
            "Make addresses that do not exist answer 404.", SOFT_404,
            [{"url": made_up["url"], "detail": "A made-up address answered %d." % made_up["status"]}])
    add("page-too-large", "medium", "Some pages are longer than Google reads",
        "For Search, Googlebot reads the first 2 MB of a page. It can miss anything after that.",
        "Make the page's HTML smaller. Put the important words and structured data near the start.",
        SEARCH + "crawling-indexing/googlebot",
        proof([p for p in public if p.get("bytes", 0) > GOOGLE_READS],
              lambda p: ("At least %.1f MB." if p["truncated"] else "%.1f MB.") % (p["bytes"] / 1048576)))
    add("partly-read", "low", "Some pages could only be partly read",
        "Broken code, a lot of code or a connection that ended early can cause this. Checks for missing parts were skipped.",
        "Check these pages in a browser and with Google's Rich Results Test.", RENDERING,
        proof([p for p in public if p["truncated"] and p.get("bytes", 0) <= GOOGLE_READS], "This tool read part of the page."))
    add("title-missing", "medium", "Some pages have no title",
        "Google uses the title to make the link people see in search.",
        "Give each page a short title that says what it is about.", TITLES,
        proof([p for p in whole if not p["title"]], "No title was found."))

    for name, key, level, label, source in (
            ("title-repeated", "title", "medium", "title", TITLES),
            ("description-repeated", "description", "low", "description", SNIPPETS)):
        groups = {}
        for p in public:
            if p[key]:
                groups.setdefault(squash(p[key]).casefold(), []).append(p)
        repeats = [p for group in groups.values() if len(group) > 1 for p in group]
        add(name, level, "Some pages share the same %s" % label,
            "It is harder to tell the pages apart in search.", "Write a %s for each page that fits only that page." % label,
            source, proof(repeats, lambda p, key=key: "Shared %s: %s" % (label, squash(p[key])[:120])))

    add("little-text", "medium", "Some pages have very few words a reader can find",
        "The words may need JavaScript to appear. This tool reads a page without running JavaScript, as some bots do.",
        "Check the page with JavaScript off. Put the important words in the page itself.", RENDERING,
        proof([p for p in whole if p["words"] < FEW_WORDS], lambda p: "%d words found." % p["words"]))
    add("phone-view", "medium", "Some pages are not set up for phones",
        "Without a viewport setting, phones can show the page too small to read.",
        "Add a viewport tag with width=device-width.", SEARCH + "crawling-indexing/mobile/mobile-sites-mobile-first-indexing",
        proof([p for p in whole if not p["viewport"]], "No viewport setting was found."))
    add("heading-missing", "low", "Some pages have no main heading",
        "A clear heading tells people what the page is about, and Google can use it for the search link.",
        "Add one main heading that says what the page is about.", TITLES,
        proof([p for p in whole if not any(level == 1 and words for level, words in p["headings"])], "No h1 with words was found."))
    add("description-missing", "low", "Some pages have no description",
        "Google sometimes uses the description under the link in search.",
        "Add a sentence or two that sums up the page.", SNIPPETS,
        proof([p for p in whole if not p["description"]], "No description was found."))
    add("images-undescribed", "low", "Some images have no alt setting",
        "Alt text describes an image to people who cannot see it, and to search engines.",
        "Describe each useful image. Give decorative images an empty alt.", SEARCH + "appearance/google-images",
        proof([p for p in public if p["images_without_alt"]],
              lambda p: "%d of %d images." % (p["images_without_alt"], p["images"])))
    add("language-missing", "low", "Some pages do not say which language they use",
        "Screen readers use this setting to choose how to read the page aloud.",
        "Add a lang setting to the html tag, such as lang=\"en\".", "https://www.w3.org/WAI/WCAG22/Understanding/language-of-page",
        proof([p for p in public if not p["lang"]], "No lang setting was found."))
    add("long-redirect", "low", "Some links go through more than one redirect",
        "Each extra step slows the visit.", "Link straight to the final address.", STATUS,
        proof([p for p in pages if len(p["redirects"]) > 1],
              lambda p: "%d redirects from %s" % (len(p["redirects"]), p["asked"])))
    if site["sitemaps"] and all(f["status"] in (404, 410) for f in site["sitemaps"]):
        add("sitemap-missing", "low", "No working sitemap was found",
            "A sitemap helps search engines find pages. A small site with clear links may not need one.",
            "Most website builders can make a sitemap. Name it in robots.txt.", SITEMAPS,
            [{"url": f["url"], "detail": answer(f)} for f in site["sitemaps"]])

    _structured_data(public, add)
    return sorted(findings, key=lambda f: LEVELS.index(f["level"]))


def _structured_data(pages, add):
    problems, types = {}, set()
    for p in pages:
        result = schema.check(p["jsonld"], " ".join([p["title"], p["text"]]), p["phones"])
        types.update(result["types"] + result["inside"])
        for problem in result["problems"]:
            # A long page is saved cut short, so words missing from the saved part prove nothing.
            if problem["id"] == "schema-mismatch" and (p["truncated"] or p.get("text_cut")):
                continue
            problems.setdefault(problem["id"], []).append((p["url"], problem))
    for name, (level, title, why, fix) in SCHEMA_TEXT.items():
        items = problems.get(name, [])
        if items:
            add(name, level, title, why, fix, items[0][1]["source"],
                [{"url": url, "detail": problem["detail"]} for url, problem in items])
    if pages and not schema.is_described(types) and not any(p["truncated"] or p.get("other_data") for p in pages):
        add("business-not-described", "low", "No structured data says who the site is about",
            "It can help Google tell you apart from others. Google says it is not needed for AI answers.",
            "Add Organization, LocalBusiness or Person data, using only facts shown on the site.",
            schema.GOOGLE + "organization", [{"url": pages[0]["url"], "detail": "None was found on the pages that were read."}])
