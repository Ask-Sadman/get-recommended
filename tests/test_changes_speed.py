import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import changes, fetch, speed  # noqa: E402
from test_answers import Service  # noqa: E402
from test_checks import site  # noqa: E402


class Changes(unittest.TestCase):
    def kinds(self, old, new):
        return [(c["kind"], c["level"]) for c in changes.compare(old, new)]

    def test_no_change(self):
        self.assertEqual(self.kinds(site({}, {}), site({}, {})), [])

    def test_each_change_is_found(self):
        cases = [({"title": "New"}, ("title", "check")), ({"description": ""}, ("description", "check")),
                 ({"headings": [[1, "New"]]}, ("main heading", "check")), ({"canonicals": ["https://e.com/x"]}, ("canonical", "warning")),
                 ({"robots": ["noindex"]}, ("search rules", "warning")), ({"header_robots": ["nosnippet"]}, ("search rules", "warning")),
                 ({"blocked_bots": ["Googlebot"]}, ("blocked bots", "warning")), ({"jsonld": []}, ("structured data", "check")),
                 ({"words": 100}, ("words", "check"))]
        for change, expected in cases:
            with self.subTest(change=change):
                self.assertEqual(self.kinds(site({}), site(change)), [expected])

    def test_small_word_changes_are_ignored(self):
        self.assertEqual(self.kinds(site({"words": 200}), site({"words": 190})), [])

    def test_a_page_that_broke_is_a_warning_and_one_that_works_again_is_not(self):
        broken = site({})
        broken["pages"][0] = {k: v for k, v in broken["pages"][0].items() if k in ("url", "asked", "redirects", "blocked_bots")}
        broken["pages"][0].update(status=500, error="", left_site=False)
        self.assertEqual(self.kinds(site({}), broken), [("status", "warning")])
        self.assertEqual(self.kinds(broken, site({})), [("status", "check")])

    def test_a_page_missing_from_one_reading_is_not_called_deleted(self):
        result = changes.compare(site({}, {}), site({}))
        self.assertEqual(result[0]["kind"], "not read this time")
        self.assertEqual(changes.compare(site({}), site({}, {}))[0]["kind"], "new in this reading")

    def test_being_refused_is_not_called_a_change_in_the_site(self):
        for broken in ({"status": 403}, {"status": 0, "error": "timed out"}):
            for pair in ((site({}), site(broken)), (site(broken), site({}))):
                self.assertEqual(self.kinds(*pair), [("could not compare", "check")])

    def test_a_page_that_now_leaves_the_site_is_a_warning(self):
        new = site({"status": 302, "left_site": True, "next_url": "https://bad.com/x"})
        found = changes.compare(site({}), new)
        self.assertEqual((found[0]["kind"], found[0]["level"], found[0]["after"]), ("status", "warning", "sends people to bad.com"))

    def test_unknown_robots_rules_are_not_called_unblocked(self):
        old = site({"blocked_bots": ["Googlebot"]})
        new = site({"blocked_bots": []}, robots={"status": 500, "readable": False, "bots": []})
        self.assertEqual(self.kinds(old, new), [("robots.txt", "check")])

    def test_long_words_are_cut(self):
        found = changes.compare(site({"title": "a" * 5000}), site({"title": "b" * 5000}))
        self.assertLessEqual(max(len(found[0]["before"]), len(found[0]["after"])), changes.MOST_WORDS)

    def test_different_sites_are_refused(self):
        with self.assertRaises(ValueError):
            changes.compare(site({}), site({}, host="other.com"))


GOOD = {"loadingExperience": {"overall_category": "FAST", "metrics": {
    "LARGEST_CONTENTFUL_PAINT_MS": {"percentile": 2100}, "INTERACTION_TO_NEXT_PAINT": {"percentile": 250},
    "CUMULATIVE_LAYOUT_SHIFT_SCORE": {"percentile": 5}}}, "lighthouseResult": {"categories": {"performance": {"score": 0.91}}}}


class Speed(unittest.TestCase):
    def test_visitor_numbers_come_first_with_googles_limits(self):
        result = speed.measure(Service(GOOD), "https://e.com/", "")
        self.assertEqual((result["measured"], result["kind"]), (True, "visitors"))
        self.assertEqual([(m["name"], m["good"]) for m in result["metrics"]], [("LCP", True), ("INP", False), ("CLS", True)])
        self.assertIn("CLS 0.05 (good)", result["summary"])

    def test_whole_site_numbers_are_labelled(self):
        data = json.loads(json.dumps(GOOD))
        data["loadingExperience"]["origin_fallback"] = True
        self.assertEqual(speed.measure(Service(data), "https://e.com/", "")["kind"], "visitors to the whole site")

    def test_a_lab_test_is_not_presented_as_visitor_data(self):
        result = speed.measure(Service({"lighthouseResult": GOOD["lighthouseResult"]}), "https://e.com/", "")
        self.assertEqual(result["kind"], "lab test")
        self.assertIn("91 of 100", result["summary"])
        self.assertIn("not real visitors", result["summary"])

    def test_failures_are_not_measured_and_never_show_the_key(self):
        for reply in [(429, "SECRET", ""), (500, "SECRET", ""), (0, "", "timed out"), (200, "nope", ""), {}, []]:
            with self.subTest(reply=reply):
                result = speed.measure(Service(reply), "https://e.com/", "SECRET")
                self.assertFalse(result["measured"])
                self.assertTrue(result["why"])
                self.assertNotIn("SECRET", json.dumps(result))

    def test_the_key_is_never_sent_on_to_another_address(self):
        service = Service(GOOD)
        speed.measure(service, "https://e.com/", "KEY")
        self.assertTrue(service.refused)

    def test_the_address_is_checked_and_encoded_before_it_is_sent(self):
        service = Service(GOOD)
        speed.measure(service, "https://e.com/a b?x=1&y=2", "K&1")
        self.assertIn("url=https%3A%2F%2Fe.com%2Fa%2520b%3Fx%3D1%26y%3D2", service.asked[0])
        self.assertIn("key=K%261", service.asked[0])
        with self.assertRaises(fetch.Blocked):
            speed.measure(service, "file:///etc/passwd", "")


if __name__ == "__main__":
    unittest.main()
