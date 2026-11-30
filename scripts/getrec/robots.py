"""Work out what robots.txt allows, following RFC 9309 and Google's notes on it."""
import re
from collections import namedtuple

MAX_CHARS = 500_000
MAX_RULES = 20_000
TOKEN = re.compile(r"[a-z_-]+")
# Apple says Applebot follows Googlebot's rules when a site has none for Applebot.
FALLBACK = {"applebot": "googlebot"}
UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")

Bot = namedtuple("Bot", "name owner use source")
_OPENAI = "https://developers.openai.com/api/docs/bots"
_CLAUDE = "https://support.claude.com/en/articles/8896518"
_GOOGLE = "https://developers.google.com/crawling/docs/crawlers-fetchers/google-common-crawlers"
_PERPLEXITY = "https://docs.perplexity.ai/docs/resources/perplexity-crawlers"
_BING = "https://www.bing.com/webmasters/help/which-crawlers-does-bing-use-8c184ec0"
# "search" bots decide whether a site can be found. "training" bots are the owner's choice.
# Checked on the owners' pages on 2026-11-30, except Bingbot, whose page could not be read by a script.
BOTS = [
    Bot("Googlebot", "Google Search, AI Overviews and AI Mode", "search", _GOOGLE),
    Bot("Bingbot", "Bing and Copilot", "search", _BING),
    Bot("OAI-SearchBot", "ChatGPT search", "search", _OPENAI),
    Bot("PerplexityBot", "Perplexity", "search", _PERPLEXITY),
    Bot("Claude-SearchBot", "Claude search", "search", _CLAUDE),
    Bot("Applebot", "Siri and Spotlight", "search", "https://support.apple.com/en-us/119829"),
    Bot("GPTBot", "OpenAI model training", "training", _OPENAI),
    Bot("ClaudeBot", "Anthropic model training", "training", _CLAUDE),
    Bot("Google-Extended", "Gemini training and grounding, not Google Search", "training", _GOOGLE),
    Bot("Applebot-Extended", "Apple model training", "training", "https://support.apple.com/en-us/119829"),
]


class Robots:
    def __init__(self, text):
        self.sitemaps = []
        self.groups = {}  # each bot name has a list of the rule lists that apply to it
        self.answers = {}
        names, rules, in_rules, total = set(), [], False, 0
        for line in text.lstrip("\ufeff")[:MAX_CHARS].splitlines():
            key, colon, value = line.split("#", 1)[0].partition(":")
            key, value = key.strip().lower(), value.strip()
            if not colon:
                continue
            if key == "user-agent":
                if in_rules:
                    names, rules, in_rules = set(), [], False
                # Google ignores anything after the name, such as /2.1 or *.
                token = TOKEN.match(value.lower())
                name = "*" if value.startswith("*") else token.group() if token else ""
                if name and name not in names:
                    names.add(name)
                    self.groups.setdefault(name, []).append(rules)
            elif key in ("allow", "disallow"):
                in_rules = True
                if value and names and total < MAX_RULES:
                    rules.append((key == "allow", normal(value)))
                    total += 1
            elif key == "sitemap" and value and len(self.sitemaps) < 100:
                self.sitemaps.append(value)

    def allowed(self, bot, path):
        names = [bot.lower(), FALLBACK.get(bot.lower()), "*"]
        group = next((name for name in names if name in self.groups), "")
        path = normal(path or "/")
        if (group, path) not in self.answers:
            best = (-1, True)
            for rules in self.groups.get(group, []):
                for allow, pattern in rules:
                    if matches(pattern, path):
                        best = max(best, (len(pattern), allow))
            self.answers[group, path] = best[1]
        return self.answers[group, path]


def from_response(status, text):
    """Return the rules, or None when they are unknown. A 401 or 403 may be meant only for this tool."""
    if 200 <= status < 300:
        return Robots(text)
    if 300 <= status < 500 and status not in (401, 403, 429):
        return Robots("")
    return None


def normal(value):
    """Write a path one way, so an encoded and a plain version compare as equal."""
    def decode(match):
        char = chr(int(match.group(1), 16))
        return char if char in UNRESERVED else match.group(0).upper()
    value = re.sub(r"%([0-9A-Fa-f]{2})", decode, value)
    return "".join(c if ord(c) < 128 else "".join("%%%02X" % b for b in c.encode("utf-8", "replace")) for c in value)


def matches(pattern, path):
    """Match * and a final $ from left to right, with no regular expression to slow down."""
    anchored = pattern.endswith("$")
    parts = (pattern[:-1] if anchored else pattern).split("*")
    if not path.startswith(parts[0]):
        return False
    if len(parts) == 1:
        return not anchored or path == parts[0]
    at = len(parts[0])
    for part in parts[1:-1]:
        found = path.find(part, at)
        if found < 0:
            return False
        at = found + len(part)
    if anchored:
        return len(path) - len(parts[-1]) >= at and path.endswith(parts[-1])
    return path.find(parts[-1], at) >= 0
