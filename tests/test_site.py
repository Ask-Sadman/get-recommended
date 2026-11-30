import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import fetch, site  # noqa: E402


class FakeWeb:
    """Stands in for the internet. The real client is tested in test_fetch.py."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def get(self, url, allow=None):
        redirects = []
        while True:
            self.asked.append(url)
            found = self.pages.get(url, (404, "missing"))
            if found == "blocked":
                raise fetch.Blocked("private")
            status, text = found[0], found[1]
            if status not in fetch.REDIRECTS:
                extra = found[2] if len(found) > 2 else {}
                return fetch.Page(url=url, status=status, text=text, redirects=redirects, error=extra.get("error", ""),
                                  headers=dict({"content-type": "text/html"}, **extra.get("headers", {})))
            reason = allow(text) if allow else ""
            if reason:
                return fetch.Page(url=url, status=status, redirects=redirects, stopped=reason, next_url=text)
            redirects.append({"from": url, "status": status})
            url = text


def crawl(pages, **options):
    web = FakeWeb(pages)
    return site.collect("e.com", web, wait=lambda seconds: None, **options), web


class Collecting(unittest.TestCase):
    def test_a_bare_name_becomes_an_https_address(self):
        result, web = crawl({"https://e.com/": (200, "<title>Home</title>")})
        self.assertEqual((web.asked[1], result["pages"][0]["title"]), ("https://e.com/", "Home"))

    def test_follows_links_on_the_same_site_only(self):
        result, _ = crawl({"https://e.com/": (200, '<a href="/a">A</a><a href="https://other.com/">O</a>'),
                           "https://e.com/a": (200, "A")})
        self.assertEqual([p["url"] for p in result["pages"]], ["https://e.com/", "https://e.com/a"])

    def test_treats_www_as_the_same_site(self):
        result, _ = crawl({"https://e.com/": (200, '<a href="https://www.e.com/a">A</a>'), "https://www.e.com/a": (200, "A")})
        self.assertEqual(len(result["pages"]), 2)

    def test_reads_pages_listed_only_in_the_sitemap(self):
        result, _ = crawl({"https://e.com/": (200, "Home"), "https://e.com/robots.txt": (200, "Sitemap: https://e.com/index.xml"),
                           "https://e.com/index.xml": (200, "<sitemapindex><sitemap><loc> https://e.com/one.xml </loc></sitemap></sitemapindex>"),
                           "https://e.com/one.xml": (200, "<urlset><url><loc>https://e.com/b&amp;c</loc></url><url><loc>https://bad.com/</loc></url></urlset>"),
                           "https://e.com/b&c": (200, "B")})
        self.assertIn("https://e.com/b&c", [p["url"] for p in result["pages"]])
        self.assertEqual(result["sitemap_urls"], 1)

    def test_obeys_robots_for_its_own_visits(self):
        result, web = crawl({"https://e.com/": (200, '<a href="/private/x">X</a>'),
                             "https://e.com/robots.txt": (200, "User-agent: *\nDisallow: /private")})
        self.assertNotIn("https://e.com/private/x", web.asked)
        self.assertIn({"url": "https://e.com/private/x", "why": "robots.txt"}, result["skipped"])

    def test_never_opens_links_that_could_change_something(self):
        links = ["/logout", "/cart/add/5", "/account/delete", "/unsubscribe/me", "/page?action=remove", "/wp-admin/x", "/file.PDF"]
        _, web = crawl({"https://e.com/": (200, "".join('<a href="%s">x</a>' % link for link in links))})
        for link in links:
            self.assertNotIn("https://e.com" + link, web.asked)

    def test_ordinary_words_that_contain_those_words_are_still_read(self):
        _, web = crawl({"https://e.com/": (200, '<a href="/cartoon-prints">x</a><a href="/stain-removal">y</a>')})
        self.assertIn("https://e.com/cartoon-prints", web.asked)
        self.assertIn("https://e.com/stain-removal", web.asked)

    def test_stops_at_the_page_limit(self):
        pages = {"https://e.com/": (200, "".join('<a href="/%d">x</a>' % n for n in range(30)))}
        pages.update({"https://e.com/%d" % n: (200, "x") for n in range(30)})
        result, _ = crawl(pages, max_pages=5)
        self.assertEqual((len(result["pages"]), result["more_pages_found"]), (5, True))

    def test_the_page_limit_has_a_ceiling(self):
        self.assertEqual(crawl({"https://e.com/": (200, "x")}, max_pages=9999)[0]["max_pages"], site.MOST_PAGES)

    def test_reads_only_the_home_page_when_robots_is_failing(self):
        result, web = crawl({"https://e.com/": (200, '<a href="/a">A</a>'), "https://e.com/robots.txt": (503, "")})
        self.assertNotIn("https://e.com/a", web.asked)
        self.assertEqual((result["robots"]["readable"], result["robots"]["bots"][0]["home"]), (False, None))

    def test_records_what_each_bot_may_do_on_every_page(self):
        result, _ = crawl({"https://e.com/": (200, '<a href="/a">A</a>'), "https://e.com/a": (200, "A"),
                           "https://e.com/robots.txt": (200, "User-agent: OAI-SearchBot\nDisallow: /a")})
        self.assertEqual(result["pages"][0]["blocked_bots"], [])
        self.assertEqual(result["pages"][1]["blocked_bots"], ["OAI-SearchBot"])

    def test_notes_a_page_that_leaves_the_site_and_does_not_read_it(self):
        result, _ = crawl({"https://e.com/": (200, '<a href="/go">x</a>'), "https://e.com/go": (302, "https://else.com/")})
        self.assertEqual((result["pages"][1]["left_site"], "title" in result["pages"][1]), (True, False))

    def test_a_start_page_that_moves_to_another_site_stops_and_names_it(self):
        web = FakeWeb({"https://e.com/": (301, "https://new.com/"), "https://new.com/": (200, "New")})
        with self.assertRaisesRegex(fetch.Blocked, "new.com"):
            site.collect("e.com", web, wait=lambda s: None)
        self.assertFalse(any("new.com" in url for url in web.asked))

    def test_www_and_https_moves_are_followed_with_the_rules_of_each_address(self):
        result, web = crawl({"https://e.com/": (301, "https://www.e.com/"), "https://www.e.com/": (200, '<a href="/a">A</a><a href="/b">B</a>'),
                             "https://www.e.com/robots.txt": (200, "User-agent: *\nDisallow: /a"), "https://www.e.com/b": (200, "B")})
        self.assertEqual([p["url"] for p in result["pages"]], ["https://www.e.com/", "https://www.e.com/b"])
        self.assertNotIn("https://www.e.com/a", web.asked)

    def test_the_home_page_is_not_opened_when_robots_says_no_but_the_rules_are_reported(self):
        result, web = crawl({"https://e.com/": (200, "x"), "https://e.com/robots.txt": (200, "User-agent: *\nDisallow: /")})
        self.assertNotIn("https://e.com/", web.asked)
        self.assertEqual((result["pages"][0]["error"], result["pages"][0]["status"]), (site.ROBOTS_NO, 0))
        self.assertIn("Googlebot", result["pages"][0]["blocked_bots"])

    def test_redirects_cannot_reach_pages_the_rules_forbid(self):
        for target in ("https://e.com/private/x", "https://e.com/logout", "https://e.com/%6Cogout", "https://e.com/x?action=delete",
                       "https://other.com/unsubscribe", "https://e.com/file.pdf"):
            with self.subTest(target=target):
                result, web = crawl({"https://e.com/": (200, '<a href="/go">x</a>'), "https://e.com/go": (302, target),
                                     "https://e.com/robots.txt": (200, "User-agent: *\nDisallow: /private")})
                self.assertNotIn(target, web.asked)
                self.assertEqual(len(result["pages"]), 2)

    def test_sitemaps_and_their_redirects_follow_the_same_rules(self):
        for start, pages in {"https://e.com/account/delete?id=7": {}, "https://other.com/s.xml": {},
                             "https://e.com/private/s.xml": {}, "https://e.com/s.xml": {"https://e.com/s.xml": (302, "https://e.com/logout")}}.items():
            with self.subTest(start=start):
                web = dict({"https://e.com/": (200, "x"), "https://e.com/logout": (200, "x"),
                            "https://e.com/robots.txt": (200, "User-agent: *\nDisallow: /private\nSitemap: " + start)}, **pages)
                _, asked = crawl(web)
                self.assertFalse([u for u in asked.asked if "delete" in u or "logout" in u or "other.com" in u or "private" in u])

    def test_a_sitemap_address_may_have_a_question_mark(self):
        _, web = crawl({"https://e.com/": (200, "x"), "https://e.com/robots.txt": (200, "Sitemap: https://e.com/s.xml?from=1")})
        self.assertIn("https://e.com/s.xml?from=1", web.asked)

    def test_robots_txt_cannot_send_the_tool_to_another_site(self):
        result, web = crawl({"https://e.com/": (200, "x"), "https://e.com/robots.txt": (301, "https://other.com/robots.txt")})
        self.assertFalse(any("other.com" in url for url in web.asked))
        self.assertFalse(result["robots"]["readable"])

    def test_hostile_sitemaps_are_quick(self):
        for text in ("<loc>" + " " * 400_000, "<loc>" * 400_000, ("<loc>" + " " * 1990) * 1000, "<loc>https://e.com/a</loc>" * 100_000):
            with self.subTest(start=text[:12]):
                started = time.monotonic()
                crawl({"https://e.com/": (200, "x"), "https://e.com/sitemap.xml": (200, text)}, max_pages=2)
                self.assertLess(time.monotonic() - started, 3)

    def test_a_page_that_is_only_partly_read_is_marked(self):
        result, _ = crawl({"https://e.com/": (200, "<p>a<!-- never ends")})
        self.assertTrue(result["pages"][0]["truncated"])

    def test_links_on_other_pages_are_followed_after_the_home_page_and_sitemap(self):
        pages = {"https://e.com/": (200, '<a href="/a">A</a>'), "https://e.com/a": (200, '<a href="/deep">D</a>'),
                 "https://e.com/deep": (200, '<a href="/deeper">E</a>'), "https://e.com/deeper": (200, "x"),
                 "https://e.com/sitemap.xml": (200, "<loc>https://e.com/listed</loc>"), "https://e.com/listed": (200, "x")}
        result, _ = crawl(pages)
        self.assertEqual([p["url"][13:] for p in result["pages"]], ["/", "/a", "/listed", "/deep", "/deeper"])
        self.assertTrue(crawl(pages, max_pages=3)[0]["more_pages_found"])

    def test_links_that_were_not_opened_are_counted(self):
        result, _ = crawl({"https://e.com/": (200, "".join('<a href="/?p=%d">x</a>' % n for n in range(300)))})
        self.assertEqual(result["not_opened"], {"has a ? in it": 300})
        self.assertLessEqual(len(result["skipped"]), 200)

    def test_files_that_are_not_pages_are_not_read_as_pages(self):
        result, _ = crawl({"https://e.com/": (200, "%PDF", {"headers": {"content-type": "application/pdf"}})})
        self.assertNotIn("title", result["pages"][0])

    def test_an_unsafe_link_is_skipped_without_stopping(self):
        result, _ = crawl({"https://e.com/": (200, '<a href="/bad">x</a><a href="/ok">y</a>'), "https://e.com/bad": "blocked", "https://e.com/ok": (200, "ok")})
        self.assertIn("https://e.com/ok", [p["url"] for p in result["pages"]])
        self.assertIn({"url": "https://e.com/bad", "why": "private"}, result["skipped"])

    def test_an_unsafe_start_address_stops_at_once(self):
        with self.assertRaises(fetch.Blocked):
            site.collect("http://127.0.0.1/", fetch.Client(), wait=lambda s: None)

    def test_asks_once_for_a_page_that_cannot_exist(self):
        result, web = crawl({"https://e.com/": (200, "x")})
        made_up = [url for url in web.asked if "get-recommended-missing" in url]
        self.assertEqual((len(made_up), result["missing_page"]["status"]), (1, 404))

    def test_a_made_up_page_sent_to_the_home_page_is_recorded_as_found(self):
        class Web(FakeWeb):
            def get(self, url, allow=None):
                return super().get("https://e.com/" if "missing" in url else url, allow)
        result = site.collect("e.com", Web({"https://e.com/": (200, "x")}), wait=lambda s: None)
        self.assertEqual(result["missing_page"]["status"], 200)

    def test_the_made_up_page_is_not_asked_for_when_robots_says_no(self):
        result, web = crawl({"https://e.com/": (200, "x"), "https://e.com/robots.txt": (200, "User-agent: *\nDisallow: /get")})
        self.assertEqual((result["missing_page"], any("missing" in url for url in web.asked)), (None, False))

    def test_a_visitor_check_is_not_read_as_the_real_page(self):
        for title in ("Just a moment...", "Verifying your connection...", "Attention Required! | Cloudflare", "Access denied",
                      "Are you a robot?", "Pardon Our Interruption"):
            with self.subTest(title=title):
                result, _ = crawl({"https://e.com/": (200, "<title>%s</title><h1>Wait</h1>" % title)})
                self.assertNotIn("title", result["pages"][0])
                self.assertEqual(result["pages"][0]["error"], site.VISITOR_CHECK)

    def test_an_article_about_access_denied_errors_is_still_read(self):
        result, _ = crawl({"https://e.com/": (200, "<title>Access denied</title><p>" + "word " * 400)})
        self.assertEqual(result["pages"][0]["title"], "Access denied")
        result, _ = crawl({"https://e.com/": (200, "<title>Just a moment: our story</title>")})
        self.assertEqual(result["pages"][0]["title"], "Just a moment: our story")

    def test_waits_between_visits(self):
        waits = []
        site.collect("e.com", FakeWeb({"https://e.com/": (200, "x")}), wait=waits.append)
        self.assertTrue(waits and all(w >= 0.5 for w in waits))


if __name__ == "__main__":
    unittest.main()
