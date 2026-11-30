import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import checks, fetch  # noqa: E402

PAGE = {"url": "https://e.com/", "asked": "https://e.com/", "status": 200, "redirects": [], "error": "", "left_site": False,
        "truncated": False, "header_robots": [], "robots": [], "blocked_bots": [], "title": "Joe's Plumbing", "description": "Help",
        "canonicals": ["https://e.com/"], "lang": "en", "viewport": True, "headings": [[1, "Joe's"]], "links": [],
        "phones": [], "images": 0, "images_without_alt": 0, "words": 200, "text": "Joe's Plumbing",
        "jsonld": ['{"@type":"Organization","name":"Joe\'s Plumbing"}']}


def site(*changes, **top):
    pages = []
    for number, change in enumerate(changes or [{}]):
        entry = copy.deepcopy(PAGE)
        if number:
            url = "https://e.com/%d" % number
            entry.update(url=url, asked=url, canonicals=[url], title="Page %d" % number, description="About %d" % number)
        entry.update(change)
        pages.append(entry)
    data = {"host": "e.com", "start": "https://e.com/", "robots": {"status": 200, "readable": True, "bots": []},
            "sitemaps": [{"url": "https://e.com/sitemap.xml", "status": 200, "error": ""}], "pages": pages}
    data.update(top)
    return data


def found(*changes, **top):
    return {f["id"]: f for f in checks.run(site(*changes, **top))}


class Checks(unittest.TestCase):
    def test_being_refused_is_not_the_same_as_broken(self):
        for status in (401, 403, 429, 503, 520):
            with self.subTest(status=status):
                result = found({}, {"status": status})
                self.assertNotIn("broken-pages", result)
                self.assertEqual(result["not-checked"]["level"], "low")
                result = found({"status": status})
                self.assertNotIn("home-down", result)
                self.assertEqual(result["home-not-checked"]["level"], "medium")

    def test_a_timeout_is_not_proof_that_a_page_is_broken(self):
        result = found({}, {"status": 0, "error": "timed out"})
        self.assertNotIn("broken-pages", result)
        self.assertIn("not-checked", result)

    def test_a_refused_sitemap_is_not_called_missing(self):
        self.assertNotIn("sitemap-missing", found(sitemaps=[{"url": "https://e.com/s.xml", "status": 403, "error": ""}]))

    def test_one_failed_connection_is_one_problem(self):
        for error, name in ((fetch.EXPIRED, "home-down"), (fetch.WRONG_NAME, "home-down"), (fetch.UNCHECKED, "home-not-checked"),
                            ("timed out", "home-not-checked")):
            with self.subTest(error=error):
                result = found({"status": 0, "error": error}, robots={"status": 0, "readable": False, "bots": []})
                self.assertEqual(list(result), [name])

    def test_a_page_not_opened_because_of_robots_is_not_a_problem_by_itself(self):
        self.assertEqual(found({"status": 0, "error": "robots.txt asks this tool not to open it"}).keys(), {"home-not-checked"})

    def test_a_page_that_sends_people_elsewhere_is_not_called_broken(self):
        self.assertEqual(found({}, {"status": 302, "left_site": True}), {})

    def test_other_pages_that_name_the_home_page_as_their_main_address_are_a_question(self):
        result = found({}, {"canonicals": ["https://e.com/"]}, {"canonicals": ["https://www.e.com"]})
        self.assertEqual((result["canonical-to-home"]["level"], result["canonical-to-home"]["count"]), ("medium", 2))

    def test_a_creator_can_be_described_as_a_person(self):
        self.assertEqual(found({"jsonld": ['{"@type":"ProfilePage","mainEntity":{"@type":"Person","name":"Joe"}}']}), {})
        self.assertEqual(found({"jsonld": ['{"@type":"Person","name":"Joe"}']}), {})

    def test_any_sign_of_a_business_in_structured_data_is_enough(self):
        for change in ({"jsonld": ['{"@type":"PetStore"}']}, {"jsonld": [], "other_data": ["https://schema.org/Dentist"]},
                       {"jsonld": ['{"@type":"Article","publisher":{"@type":"Organization"}}']}):
            with self.subTest(change=change):
                self.assertNotIn("business-not-described", found(change))

    def test_missing_pages_that_answer_ok_are_found(self):
        self.assertEqual(found(missing_page={"status": 200, "error": "", "url": "https://e.com/nope"})["missing-pages-look-real"]["level"], "low")
        for status in (404, 410, 403, 429, 0):
            self.assertEqual(found(missing_page={"status": status, "error": "", "url": "https://e.com/nope"}), {})

    def test_nothing_is_called_missing_from_a_page_that_was_cut_short(self):
        result = found({"truncated": True, "bytes": checks.GOOGLE_READS + 1, "headings": [], "description": "", "jsonld": [], "words": 3, "viewport": False,
                        "title": "", "images": 2, "images_without_alt": 1})
        self.assertEqual(set(result), {"page-too-large", "images-undescribed"})

    def test_a_small_page_that_was_cut_short_is_not_called_too_large(self):
        self.assertEqual(set(found({"truncated": True, "bytes": 900, "title": "", "words": 1})), {"partly-read"})

    def test_a_page_google_reads_only_part_of_is_found(self):
        self.assertEqual(found({"bytes": checks.GOOGLE_READS + 1})["page-too-large"]["level"], "medium")
        self.assertEqual(found({"bytes": checks.GOOGLE_READS}), {})

    def test_rules_found_before_the_cut_still_count(self):
        self.assertIn("hidden-from-search", found({"truncated": True, "robots": ["noindex"]}))

    def test_a_healthy_site_has_no_findings(self):
        self.assertEqual(found({}, {}), {})

    def test_every_rule_fires_on_its_own_problem(self):
        cases = {
            "home-down": ({"status": 500}, "high"), "not-https": ({"url": "http://e.com/"}, "high"),
            "google-blocked": ({"blocked_bots": ["Googlebot"]}, "high"),
            "ai-search-blocked": ({"blocked_bots": ["OAI-SearchBot"]}, "medium"),
            "hidden-from-search": ({"robots": ["noindex"]}, "high"),
            "no-preview": ({"header_robots": ["max-snippet:0"]}, "high"),
            "canonical-conflict": ({"canonicals": ["https://other.com/"]}, "high"),
            "title-missing": ({"title": ""}, "medium"), "description-missing": ({"description": ""}, "low"),
            "heading-missing": ({"headings": [[2, "x"]]}, "low"), "little-text": ({"words": 5}, "medium"),
            "phone-view": ({"viewport": False}, "medium"), "language-missing": ({"lang": ""}, "low"),
            "images-undescribed": ({"images": 3, "images_without_alt": 2}, "low"),
            "long-redirect": ({"redirects": [{"from": "a", "status": 301}, {"from": "b", "status": 301}]}, "low"),
            "schema-broken": ({"jsonld": ["{bad", '{"@type":"Organization"}']}, "medium"),
            "business-not-described": ({"jsonld": []}, "low"),
        }
        for name, (change, level) in cases.items():
            with self.subTest(name=name):
                result = found(change)
                self.assertIn(name, result)
                self.assertEqual(result[name]["level"], level)

    def test_every_finding_is_complete(self):
        for finding in found({"title": "", "words": 1, "jsonld": [], "robots": ["noindex"]}, {"status": 404}).values():
            for key in ("title", "why", "fix"):
                self.assertTrue(finding[key].strip(), key)
            self.assertTrue(finding["source"].startswith("https://"))
            self.assertTrue(finding["evidence"])
            self.assertEqual(finding["basis"], "measured")

    def test_broken_pages_are_listed(self):
        self.assertEqual(found({}, {"status": 404})["broken-pages"]["evidence"][0]["url"], "https://e.com/1")

    def test_duplicate_titles_need_two_pages(self):
        self.assertEqual(found({}, {"title": "Joe's  plumbing"})["title-repeated"]["count"], 2)

    def test_a_hidden_page_that_is_not_the_home_page_is_a_question_not_an_alarm(self):
        result = found({}, {"robots": ["noindex"], "title": "", "words": 0})
        self.assertEqual(result["hidden-from-search"]["level"], "low")
        self.assertNotIn("title-missing", result)

    def test_none_means_hidden(self):
        self.assertIn("hidden-from-search", found({"robots": ["none"]}))

    def test_blocking_training_bots_is_never_a_problem(self):
        self.assertEqual(found({"blocked_bots": ["GPTBot", "ClaudeBot", "Google-Extended"]}), {})

    def test_robots_server_error(self):
        for status in (500, 502, 504):
            self.assertEqual(found(robots={"status": status, "readable": False, "bots": []})["robots-failing"]["level"], "high")
        for status in (0, 301, 401, 403, 429, 503):
            result = found(robots={"status": status, "readable": False, "bots": []})
            self.assertNotIn("robots-failing", result)
            self.assertEqual(result["robots-not-checked"]["level"], "low")

    def test_no_working_sitemap_is_minor(self):
        self.assertEqual(found(sitemaps=[{"url": "https://e.com/sitemap.xml", "status": 404, "error": ""}])["sitemap-missing"]["level"], "low")

    def test_the_same_canonical_written_twice_is_fine(self):
        self.assertEqual(found({"canonicals": ["https://e.com/", "https://e.com/"]}), {})
        self.assertIn("canonical-conflict", found({"canonicals": ["https://e.com/", "https://e.com/x"]}))

    def test_www_canonical_is_the_same_site(self):
        self.assertEqual(found({"canonicals": ["https://www.e.com/"]}), {})

    def test_long_lists_are_cut_but_counted(self):
        result = found(*[{"description": ""} for _ in range(40)])["description-missing"]
        self.assertEqual((len(result["evidence"]), result["count"]), (checks.MOST_EVIDENCE, 40))

    def test_outdated_advice_is_never_given(self):
        words = " ".join(f["fix"] + f["why"] for f in found({"title": "", "words": 1, "jsonld": [], "description": ""}).values()).lower()
        for old in ("llms.txt", "faq schema", "faqpage", "keyword density", "chunk", "score"):
            self.assertNotIn(old, words)

    def test_worst_problems_come_first(self):
        levels = [f["level"] for f in checks.run(site({"title": "", "lang": "", "robots": ["noindex"]}, {"title": ""}))]
        self.assertEqual(levels, sorted(levels, key=checks.LEVELS.index))


if __name__ == "__main__":
    unittest.main()
