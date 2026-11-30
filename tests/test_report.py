import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import checks, report  # noqa: E402
from test_checks import site  # noqa: E402

GOOD = {"id": "prices", "level": "medium", "title": "No prices", "why": "People ask.", "fix": "Add a range.",
        "evidence": [{"url": "https://e.com/", "detail": "No prices shown.", "quote": "joe’s   plumbing"}]}


def sort(*findings, agent="mentions", pages=None):
    return report.sort_judged([(agent, list(findings))], pages or site({}))


class Judged(unittest.TestCase):
    def test_a_supported_finding_is_kept_and_marked_as_judgement(self):
        kept, refused = sort(GOOD)
        self.assertEqual((kept[0]["basis"], refused), ("judged", []))

    def test_unsupported_findings_are_refused_with_a_reason(self):
        def evidence(**change):
            return dict(GOOD, evidence=[dict(GOOD["evidence"][0], **change)])
        cases = [(evidence(quote="We are the best in town"), "quote"), (evidence(url="https://e.com/not-read"), "not read"),
                 (evidence(url="javascript:alert(1)"), "address"), (dict(GOOD, evidence=[]), "evidence"),
                 (dict(GOOD, level="critical!!"), "level"), (dict(GOOD, title=""), "title"), ("text", "not a finding"),
                 (dict(GOOD, fix=["a"]), "fix"), (dict(GOOD, evidence="x"), "evidence"), (evidence(detail=""), "detail")]
        for finding, reason in cases:
            with self.subTest(reason=reason):
                kept, refused = sort(finding)
                self.assertEqual(kept, [])
                self.assertIn(reason, refused[0]["why"])

    def test_other_websites_can_be_evidence_without_a_quote_check(self):
        kept, _ = sort(dict(GOOD, evidence=[{"url": "https://directory.com/joe", "detail": "Lists an old phone number."}]))
        self.assertEqual(kept[0]["evidence"][0]["checked"], False)
        self.assertEqual(sort(GOOD)[0][0]["evidence"][0]["checked"], True)

    def test_a_quote_has_to_say_something(self):
        for quote in (" ", ".", "\u200b\u200b", "a", "Joe's"):
            with self.subTest(quote=quote):
                kept, _ = sort(dict(GOOD, level="high", evidence=[dict(GOOD["evidence"][0], quote=quote)]))
                self.assertEqual([(k["level"], k["evidence"][0]["checked"]) for k in kept], [("medium", False)])
        text = "\u5927\u962a\u306e\u6c34\u9053\u4fee\u7406"
        kept, _ = sort(dict(GOOD, level="high", evidence=[dict(GOOD["evidence"][0], quote=text)]), pages=site({"text": text}))
        self.assertTrue(kept[0]["evidence"][0]["checked"])

    def test_writing_the_address_another_way_does_not_skip_the_check(self):
        for url in ("https://e.com./", "https://E.COM/", "https://www.e.com/other", "http://e.com/", "https://e.com:443/", "https://x@e.com/",
                    "https://e.com/#a", "https://e.com\\@x.com/"):
            with self.subTest(url=url):
                self.assertEqual(sort(dict(GOOD, evidence=[{"url": url, "detail": "x", "quote": "award winning team"}]))[0], [])

    def test_an_agent_that_reads_saved_pages_cannot_add_other_websites(self):
        outside = dict(GOOD, evidence=[{"url": "https://evil.test/c?d=private", "detail": "x"}])
        for agent in ("trust", "clear-facts", "made-up-agent", ""):
            with self.subTest(agent=agent):
                kept, refused = sort(outside, agent=agent)
                self.assertEqual((kept, refused[0]["why"]), ([], "this agent can only use saved pages"))
        self.assertEqual(len(sort(outside, agent="listings")[0]), 1)

    def test_only_official_sources_become_links(self):
        for source, kept in (("https://developers.google.com/search/docs", True), ("https://evil.test/c?d=private", False),
                             ("https://developers.google.com.evil.test/", False), ("https://developers.google.com/x?d=private", False),
                             ("https://x@developers.google.com/", False)):
            for agent in ("trust", "listings"):
                with self.subTest(source=source, agent=agent):
                    self.assertEqual(bool(sort(dict(GOOD, source=source), agent=agent)[0][0]["source"]), kept)

    def test_quotes_can_come_from_structured_data(self):
        pages = site({"jsonld": ['{"@type":"Plumber",\n  "telephone":"555 010 2000"}']})
        quote = '"@type":"Plumber", "telephone":"555 010 2000"'
        kept, refused = sort(dict(GOOD, evidence=[dict(GOOD["evidence"][0], quote=quote)]), pages=pages)
        self.assertEqual((len(kept), refused), (1, []))

    def test_high_needs_a_quote_that_was_found_on_a_saved_page(self):
        outside = dict(GOOD, level="high", evidence=[{"url": "https://other.com/x", "detail": "Seen there.", "quote": "words"}])
        missing = dict(GOOD, level="high", evidence=[{"url": "https://e.com/", "detail": "Nothing about prices."}])
        self.assertEqual([f["level"] for f in sort(outside, missing, dict(GOOD, level="high"))[0]], ["medium", "medium", "high"])

    def test_an_agent_cannot_claim_something_was_measured(self):
        self.assertEqual(sort(dict(GOOD, basis="measured"))[0][0]["basis"], "judged")

    def test_ids_are_unique_and_safe(self):
        kept, _ = sort(dict(GOOD, id="../../x y"), dict(GOOD, id="../../x y"))
        self.assertEqual([k["id"] for k in kept], ["x-y", "x-y-2"])


class Pages(unittest.TestCase):
    def setUp(self):
        bad = "<script>alert(1)</script> [x](javascript:1)"
        self.finding = dict(GOOD, title=bad, basis="judged", count=1, source="",
                            evidence=[{"url": "https://e.com/?a=\"><b>", "detail": bad, "checked": True}])
        self.result = report.build(site({"title": bad}), [self.finding], [], None)

    def test_html_report_runs_no_code_from_the_site(self):
        page = report.to_html(self.result)
        self.assertNotIn("<script", page.lower())
        self.assertNotIn('"><b>', page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("default-src 'none'", page)

    def test_markdown_report_neutralises_html_and_links(self):
        text = report.to_markdown(self.result)
        self.assertNotIn("<script", text)
        self.assertNotIn("](javascript", text)

    def test_reports_say_what_was_not_measured_and_promise_nothing(self):
        for text in (report.to_html(self.result), report.to_markdown(self.result)):
            self.assertIn("Speed: not measured", text)
            self.assertIn("No one can promise", text)

    def test_reports_say_how_many_claims_were_left_out(self):
        result = report.build(site({}), [], [{"title": "x", "why": "quote"}], None)
        self.assertIn("1 left out", report.to_markdown(result))

    def test_the_date_is_easy_to_read(self):
        result = report.build(site({}, checked_at="2026-11-30T15:15:21Z"), [], [], None)
        for text in (report.to_markdown(result), report.to_html(result)):
            self.assertIn("2026-11-30 at 15:15 UTC", text)

    def test_everything_is_escaped_even_in_lines_about_what_was_left_out(self):
        bad = "left out <img src=x> https://evil.test/ www.evil.test"
        result = report.build(site({}, not_opened={bad: 2}), [], [{"title": bad, "why": bad}],
                              {"measured": False, "why": bad}, [("<img src=x> left out", bad)])
        text = report.to_markdown(result)
        self.assertNotIn("<img", text + report.to_html(result))
        self.assertNotIn("https://evil.test", text)
        self.assertNotIn("www.evil.test", text)

    def test_links_that_were_not_opened_are_shown(self):
        result = report.build(site({}, not_opened={"has a ? in it": 30, "robots.txt": 2}), [], [], None)
        self.assertIn("Links not opened: 32 (30 has a ? in it, 2 robots.txt)", report.to_html(result))

    def test_broken_characters_do_not_stop_a_report(self):
        broken = json.loads('"\\ud800 x"')
        pages = site({"jsonld": ['{"@type":"Organization","name":"\\ud800 Other"}'], "title": broken})
        result = report.build(pages, checks.run(pages), [], None)
        (report.to_markdown(result) + report.to_html(result)).encode("utf-8")

    def test_a_clean_result_says_so(self):
        self.assertIn("No problems found", report.to_markdown(report.build(site({}), [], [], None)))

    def test_reports_carry_the_brand_once_from_one_place(self):
        self.assertIn(report.BRAND_URL, report.to_html(self.result))


if __name__ == "__main__":
    unittest.main()
