import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import robots  # noqa: E402


class Rules(unittest.TestCase):
    def check(self, text, bot, path, expected):
        self.assertEqual(robots.Robots(text).allowed(bot, path), expected)

    def test_empty_file_allows_everything(self):
        self.check("", "Googlebot", "/a", True)

    def test_star_group_applies_to_bots_without_their_own(self):
        self.check("User-agent: *\nDisallow: /", "OAI-SearchBot", "/", False)

    def test_own_group_replaces_the_star_group(self):
        self.check("User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nAllow: /", "Googlebot", "/x", True)

    def test_several_names_can_share_one_group(self):
        text = "User-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /"
        self.check(text, "ClaudeBot", "/", False)
        self.check(text, "Googlebot", "/", True)

    def test_repeated_groups_for_one_bot_are_joined(self):
        self.check("User-agent: a\nDisallow: /x\nUser-agent: b\nDisallow: /\nUser-agent: a\nDisallow: /y", "a", "/y", False)

    def test_names_ignore_case_and_must_match_in_full(self):
        self.check("User-agent: googlebot\nDisallow: /", "Googlebot", "/", False)
        self.check("User-agent: Googlebot-Image\nDisallow: /", "Googlebot", "/", True)

    def test_extra_text_after_a_bot_name_is_ignored(self):
        for name in ("Googlebot/2.1", "Googlebot*", "googlebot (all)"):
            with self.subTest(name=name):
                self.check("User-agent: %s\nDisallow: /" % name, "Googlebot", "/", False)

    def test_applebot_uses_googlebots_rules_when_it_has_none(self):
        text = "User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nAllow: /"
        self.check(text, "Applebot", "/", True)
        self.check(text + "\n\nUser-agent: Applebot\nDisallow: /", "Applebot", "/", False)
        self.check(text, "Bingbot", "/", False)

    def test_a_huge_hostile_file_is_quick_and_small(self):
        for text in ("user-agent: a\nallow:/a\n" * 20_000, "user-agent: a\n" * 20_000 + "allow:/a\n" * 20_000,
                     "".join("user-agent: a%s\n" % ("b" * (n % 50)) for n in range(15_000)) + "allow:/a\n" * 20_000,
                     "user-agent: *\n" + "disallow: /*a*b*c*d*e*f*g$\n" * 17_000, "user-agent: *\ndisallow: /" + "*a" * 240_000):
            with self.subTest(start=text[:30]):
                started = time.monotonic()
                rules = robots.Robots(text)
                for bot in robots.BOTS:
                    rules.allowed(bot.name, "/" + "a" * 1900)
                self.assertLess(time.monotonic() - started, 4)
                self.assertLess(sum(len(group) for group in rules.groups.values()), 50_000)

    def test_longest_rule_wins_and_allow_wins_a_tie(self):
        self.check("User-agent: *\nDisallow: /shop\nAllow: /shop/sale", "x", "/shop/sale/1", True)
        self.check("User-agent: *\nDisallow: /page\nAllow: /page", "x", "/page", True)

    def test_wildcards_and_end_marks(self):
        text = "User-agent: *\nDisallow: /*.pdf$\nDisallow: /a/*/z"
        self.check(text, "x", "/files/menu.pdf", False)
        self.check(text, "x", "/files/menu.pdf?x=1", True)
        self.check(text, "x", "/a/b/c/z9", False)
        self.check("User-agent: *\nDisallow: /a*a$", "x", "/a", True)

    def test_empty_disallow_allows_everything(self):
        self.check("User-agent: *\nDisallow:", "x", "/a", True)

    def test_comments_byte_order_mark_and_spaces_are_ignored(self):
        self.check("\ufeffUser-agent : * # everyone\n  Disallow : /p # private", "x", "/p/1", False)

    def test_a_sitemap_line_does_not_split_a_group(self):
        self.check("User-agent: a\nSitemap: https://e.com/s.xml\nUser-agent: b\nDisallow: /", "a", "/", False)

    def test_encoded_and_plain_paths_match(self):
        self.check("User-agent: *\nDisallow: /café", "x", "/caf%C3%A9", False)
        self.check("User-agent: *\nDisallow: /a%2db", "x", "/a-b", False)

    def test_sitemaps_are_listed(self):
        self.assertEqual(robots.Robots("Sitemap: https://e.com/a.xml\nsitemap:https://e.com/b.xml").sitemaps,
                         ["https://e.com/a.xml", "https://e.com/b.xml"])

    def test_a_hostile_pattern_is_quick(self):
        started = time.monotonic()
        self.check("User-agent: *\nDisallow: /" + "*a" * 400 + "$", "x", "/" + "a" * 399 + "b", True)
        self.assertLess(time.monotonic() - started, 1)


class FileStatus(unittest.TestCase):
    def test_missing_file_allows_and_server_error_is_unknown(self):
        self.assertEqual(robots.from_response(404, "User-agent: *\nDisallow: /").allowed("x", "/"), True)
        self.assertEqual(robots.from_response(410, "").allowed("x", "/"), True)
        for status in (0, 401, 403, 429, 500, 503):
            self.assertIsNone(robots.from_response(status, ""))
        self.assertEqual(robots.from_response(200, "User-agent: *\nDisallow: /").allowed("x", "/"), False)


class BotList(unittest.TestCase):
    def test_search_bots_and_training_bots_are_kept_apart(self):
        use = {bot.name: bot.use for bot in robots.BOTS}
        for name in ("Googlebot", "Bingbot", "OAI-SearchBot", "PerplexityBot", "Claude-SearchBot"):
            self.assertEqual(use[name], "search")
        for name in ("GPTBot", "ClaudeBot", "Google-Extended"):
            self.assertEqual(use[name], "training")
        self.assertTrue(all(bot.source.startswith("https://") for bot in robots.BOTS))


if __name__ == "__main__":
    unittest.main()
