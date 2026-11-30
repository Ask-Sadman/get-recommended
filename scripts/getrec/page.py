"""Pull plain facts out of one web page. Nothing on the page is ever run.

This has its own small HTML reader because Python's built-in one changes between versions, and broken pages can make
it slow or stop it. This one only moves forward, and everything it saves has a limit.
"""
import html
import re
import urllib.parse

TEXT_LIMIT = 20_000
MAX_TAGS = 150_000
MAX_URL = 2000
MAX_LINKS = 500
MAX_LINK_SIZE = 500
MAX_JSONLD = 300_000
MAX_HEADINGS = 200
MAX_HEADING_SIZE = 300
MOST_SAVED = 1_000_000

HIDDEN = {"noscript", "template", "svg", "object"}
# Nothing inside these is read as tags. The browser waits for the matching end tag.
RAW = {"script", "style", "xmp", "iframe", "noembed", "noframes", "title", "textarea"}
RAW_END = {tag: re.compile("</" + tag + r"(?=[\s/>])", re.I) for tag in RAW}
BLOCKS = {"p", "div", "section", "article", "header", "footer", "main", "nav", "aside", "ul", "ol", "li", "table", "tr",
          "td", "th", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "dl", "dt", "dd", "form", "button",
          "option", "label", "figure", "figcaption", "details", "summary", "address", "pre", "textarea", "fieldset"}
# A paragraph ends when one of these starts, even with no end tag.
ENDS_P = BLOCKS - {"br", "label", "button", "option", "tr", "td", "th", "textarea", "summary"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# These tags often have no end tag, so a hidden one could seem to hide the rest of the page. Their words are kept.
OPEN_ENDED = {"li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot", "option", "optgroup", "html", "head", "body"}
ROBOTS_NAMES = {"robots", "googlebot"}
RULES = {"all", "index", "follow", "noindex", "nofollow", "none", "nosnippet", "noarchive", "noimageindex",
         "notranslate", "indexifembedded", "max-snippet", "max-image-preview", "max-video-preview", "unavailable_after"}
KEPT = {"href", "content", "rel", "name", "lang", "type", "style", "hidden", "open", "alt", "itemtype", "typeof"}

NAME = re.compile(r"[a-zA-Z][^\s/>]{0,60}")
GAP = re.compile(r"[\s/]*")
KEY = re.compile(r"=?[^\s/>=]*")
EQUALS = re.compile(r"\s*=\s*")
BARE = re.compile(r"[^\s>]*")
LONG_CODE = re.compile(r"&#(?:[xX][0-9a-fA-F]{7,}|[0-9]{8,});?")
# Control characters, broken characters, and invisible ones that can hide words or change their order.
INVISIBLE = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\xad\u061c\u180e\u200b\u200e\u200f\u202a-\u202e"
                       "\u2060-\u206f\ufe00-\ufe0f\ufeff\ufff9-\ufffb\ud800-\udfff\U000e0000-\U000e0fff]")
# Thai, Lao, Burmese, Khmer, Japanese and Chinese are written without a space between words.
NO_SPACES = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]")


def squash(text):
    """Remove invisible characters, and turn each run of spaces or new lines into one space."""
    return " ".join(INVISIBLE.sub("", text).split())


def unescape(text):
    return html.unescape(LONG_CODE.sub("\ufffd", text)) if "&" in text else text


def count_words(text):
    return len(text.split()) + (len(text) - len(NO_SPACES.sub("", text))) // 2


def complete(base, link):
    """Return a full http(s) address without its #part, or an empty string."""
    if len(link) > MAX_URL:
        return ""
    try:
        url = urllib.parse.urldefrag(urllib.parse.urljoin(base, INVISIBLE.sub("", link).strip()))[0]
        parts = urllib.parse.urlsplit(url)
        return url if parts.scheme in ("http", "https") and parts.hostname and len(url) <= MAX_URL else ""
    except ValueError:
        return ""


def marked_hidden(tag, values):
    """True when the tag itself says it is hidden. Rules in a stylesheet are not read."""
    return (("hidden" in values and values["hidden"].strip().lower() != "until-found")
            or (tag == "dialog" and "open" not in values)
            or bool(re.search(r"(^|;)\s*display\s*:\s*none\b", values.get("style", ""), re.I)))


def header_rules(values):
    """Read X-Robots-Tag headers, keeping the rules for every bot and for Googlebot."""
    found = []
    for value in values[:20]:
        applies = True
        for piece in value[:1000].lower().split(","):
            name, colon, rest = [part.strip() for part in piece.partition(":")]
            if colon and name not in RULES and re.fullmatch(r"[a-z][a-z0-9_-]*", name):
                applies = name in ROBOTS_NAMES
                name, _, rest = [part.strip() for part in rest.partition(":")]
            if applies and name in RULES:
                found.append(name + ":" + rest[:20] if rest and name.startswith("max-") else name)
    return found[:30]


def attributes(source, at):
    """Read a tag's settings. Return them, where the tag ends and if it closes itself, or None if it never ends."""
    values = {}
    while True:
        at = GAP.match(source, at).end()
        if at >= len(source):
            return None
        if source[at] == ">":
            return values, at + 1, source[at - 1] == "/"
        key = KEY.match(source, at)
        at, name, value = key.end(), key.group()[:30].lower(), ""
        equals = EQUALS.match(source, at)
        if equals:
            at = equals.end()
            if source[at:at + 1] in ('"', "'"):
                end = source.find(source[at], at + 1)
                if end < 0:
                    return None
                start, at = at + 1, end + 1
            else:
                start, end = at, BARE.match(source, at).end()
                at = end
            if name in KEPT:
                value = unescape(source[start:min(end, start + MAX_URL + 1)])
        if name in KEPT:
            values.setdefault(name, value)


class Reader:
    def __init__(self, url):
        self.base = url
        self.stack, self.counts = [], {}
        self.skip = None  # the place in the stack where a hidden part starts
        self.keep_links = False
        self.heading = None
        self.text, self.seen = [], set()
        self.jsonld_size = 0
        self.facts = {"title": "", "description": "", "canonicals": [], "robots": [], "lang": "", "viewport": False,
                      "headings": [], "links": [], "phones": [], "images": 0, "images_without_alt": 0, "jsonld": [],
                      "other_data": [], "partial": False}

    def read(self, source):
        at, tags = 0, 0
        while at < len(source):
            mark = source.find("<", at)
            if mark < 0:
                self.words(source[at:])
                return
            if mark > at:
                self.words(source[at:mark])
            tags += 1
            if tags > MAX_TAGS:
                break
            following = source[mark + 1:mark + 2]
            if following.isalpha() and following.isascii():
                at = self.start_tag(source, mark + 1)
                continue
            if following and following in "/!?":
                if source.startswith("<!--", mark) and not source.startswith(("<!-->", "<!--->"), mark):
                    end = source.find("-->", mark + 4) + 2
                    found = end >= 2
                else:
                    end = source.find(">", mark)
                    found = end >= 0
                if not found:
                    break
                name = NAME.match(source, mark + 2) if following == "/" else None
                if name:
                    self.end(name.group().lower())
                at = end + 1
                continue
            self.words("<")
            at = mark + 1
        else:
            return
        self.facts["partial"] = True

    def start_tag(self, source, at):
        name = NAME.match(source, at)
        tag, parsed = name.group().lower(), attributes(source, name.end())
        if parsed is None:
            self.facts["partial"] = True
            return len(source)
        values, at, closed = parsed
        if tag not in RAW or (closed and self.skip is not None):
            self.start(tag, values, closed)
            return at
        end = RAW_END[tag].search(source, at)
        stop = end.start() if end else len(source)
        self.raw(tag, values, source, at, stop)
        close = source.find(">", stop) if end else -1
        if close < 0:
            self.facts["partial"] = True
            return len(source)
        return close + 1

    def raw(self, tag, values, source, at, stop):
        facts = self.facts
        if tag == "script" and values.get("type", "").split(";")[0].strip().lower() == "application/ld+json":
            self.jsonld_size += stop - at
            if self.jsonld_size > MAX_JSONLD or len(facts["jsonld"]) >= 30:
                facts["partial"] = True
            else:
                facts["jsonld"].append(source[at:stop].strip())
        elif tag == "title" and self.skip is None and not facts["title"]:
            facts["title"] = squash(unescape(source[at:min(stop, at + 2000)]))[:500]
        elif tag == "textarea" and not marked_hidden(tag, values):
            self.gap()
            self.words(source[at:stop])
            self.gap()

    def start(self, tag, values, closed):
        if tag in ENDS_P and self.counts.get("p"):
            self.pop("p")
        if tag in BLOCKS:
            self.gap()
        hides = tag in HIDDEN or (tag not in VOID and tag not in OPEN_ENDED and marked_hidden(tag, values))
        if tag == "a" and values.get("href") and (self.skip is None or self.keep_links):
            self.link(values["href"])
        if tag not in VOID and tag not in OPEN_ENDED and not (closed and tag == "svg"):
            self.stack.append(tag)
            self.counts[tag] = self.counts.get(tag, 0) + 1
            if hides and self.skip is None:
                self.skip, self.keep_links = len(self.stack) - 1, tag not in HIDDEN
        if self.skip is None:
            self.visible(tag, values)

    def visible(self, tag, values):
        facts = self.facts
        if tag == "html":
            facts["lang"] = squash(values.get("lang", ""))[:35]
        elif tag == "base" and values.get("href"):
            self.base = complete(self.base, values["href"]) or self.base
        elif tag == "meta":
            self.meta(values.get("name", "").strip().lower(), values.get("content", ""))
        elif tag == "link" and "canonical" in values.get("rel", "").lower().split():
            if len(facts["canonicals"]) < 10:
                facts["canonicals"].append(complete(self.base, values.get("href", "")))
        elif tag in ("h1", "h2", "h3"):
            self.end_heading()
            self.heading = [int(tag[1]), []]
        elif tag == "img":
            facts["images"] += 1
            facts["images_without_alt"] += "alt" not in values
        for kind in (values.get("itemtype"), values.get("typeof")):
            if kind and len(facts["other_data"]) < 20:
                facts["other_data"].append(squash(kind)[:100])

    def meta(self, name, content):
        if name == "description" and not self.facts["description"]:
            self.facts["description"] = squash(content)[:1000]
        elif name in ROBOTS_NAMES:
            self.facts["robots"] = (self.facts["robots"] + header_rules([content]))[:30]
        elif name == "viewport":
            self.facts["viewport"] = True

    def link(self, href):
        if href.strip().lower().startswith("tel:"):
            phone = squash(urllib.parse.unquote(href.strip()[4:]))[:40]
            if phone and len(self.facts["phones"]) < 20 and phone not in self.facts["phones"]:
                self.facts["phones"].append(phone)
        elif len(self.facts["links"]) < MAX_LINKS:
            url = complete(self.base, href)
            if url and url not in self.seen and len(url) <= MAX_LINK_SIZE:
                self.seen.add(url)
                self.facts["links"].append(url)

    def end(self, tag):
        if self.heading and tag == "h%d" % self.heading[0]:
            self.end_heading()
        if self.counts.get(tag):
            self.pop(tag)
        if tag in BLOCKS:
            self.gap()

    def pop(self, tag):
        """Close everything up to and including the nearest open tag with this name."""
        while self.stack:
            closed = self.stack.pop()
            self.counts[closed] -= 1
            if closed == tag:
                break
        if self.skip is not None and len(self.stack) <= self.skip:
            self.skip = None
            self.gap()

    def end_heading(self):
        if self.heading and len(self.facts["headings"]) < MAX_HEADINGS:
            words = squash("".join(self.heading[1])[:MAX_HEADING_SIZE * 2])[:MAX_HEADING_SIZE]
            self.facts["headings"].append([self.heading[0], words])
        self.heading = None

    def gap(self):
        if self.skip is None:
            self.text.append(" ")
            if self.heading and len(self.heading[1]) < MAX_HEADING_SIZE:
                self.heading[1].append(" ")

    def words(self, data):
        if self.skip is None:
            data = unescape(data)
            self.text.append(data)
            if self.heading and len(self.heading[1]) < MAX_HEADING_SIZE:
                self.heading[1].append(data[:MAX_HEADING_SIZE * 2])


def read(source, url):
    reader = Reader(url)
    reader.read(source)
    reader.end_heading()
    text, facts = squash("".join(reader.text)), reader.facts
    facts["words"] = count_words(text)
    facts["text"] = text[:TEXT_LIMIT]
    facts["text_cut"] = len(text) > TEXT_LIMIT
    return facts
