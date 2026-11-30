import json
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import answers, fetch  # noqa: E402


def record(text="", links=(), run="before", question="best plumber", engine="chatgpt", shown=True):
    return answers.make(question, engine, text, list(links), run, "pasted", shown)


class Reading(unittest.TestCase):
    def test_whole_names_count_and_parts_of_words_do_not(self):
        for text, expected in [("Try Joe’s  Plumbing!", True), ("Joe's Plumbings", False), ("MyJoe's Plumbing", False), ("", False)]:
            with self.subTest(text=text):
                self.assertEqual(answers.judge(record(text), ["Joe's Plumbing"], "joes.com")["named"], expected)

    def test_names_with_symbols_work(self):
        self.assertTrue(answers.judge(record("I like C++ Garage (UK)."), ["C++ Garage (UK)"], "e.com")["named"])

    def test_short_names_do_not_match_inside_other_words(self):
        for text, expected in (("We can replace it", False), ("Call Ace today", True), ("Ace's", True), ("Ace2", False)):
            self.assertEqual(answers.judge(record(text), ["Ace"], "e.com")["named"], expected)

    def test_links_to_the_site_or_its_subdomains_count_as_cited(self):
        for link, expected in [("https://www.joes.com/a", True), ("https://blog.joes.com/", True), ("https://notjoes.com/", False),
                               ("https://joes.com.bad.com/", False), ("https://x.com/?u=joes.com", False)]:
            with self.subTest(link=link):
                self.assertEqual(answers.judge(record("", [link]), ["Joe"], "joes.com")["cited"], expected)

    def test_other_sites_are_listed_once(self):
        result = answers.judge(record("", ["https://www.a.com/1", "https://a.com/2", "https://joes.com/"]), ["Joe"], "joes.com")
        self.assertEqual(result["others"], ["a.com"])

    def test_web_addresses_in_pasted_text_are_found(self):
        self.assertEqual(answers.links_in("See https://a.com/x). Or (https://b.com/y_(z))."), ["https://a.com/x", "https://b.com/y_(z)"])


class Comparing(unittest.TestCase):
    def compare(self, before, after):
        records = [record("Joe" if hit else "Sam", run="before") for hit in before]
        records += [record("Joe" if hit else "Sam", run="after") for hit in after]
        return answers.compare(records, ["Joe"], "joes.com", "before", "after")[0]

    def test_too_few_answers_is_not_a_result(self):
        self.assertEqual(self.compare([0, 0], [1, 1, 1])["named"]["reading"], "too few answers")

    def test_counts_are_shown_not_percentages(self):
        result = self.compare([0, 0, 1], [1, 1, 1])["named"]
        self.assertEqual((result["before"], result["after"], result["reading"]), ("1 of 3", "3 of 3", "more often in this sample"))

    def test_lower_and_equal_results(self):
        self.assertEqual(self.compare([1, 1, 1], [0, 0, 0])["named"]["reading"], "less often in this sample")
        self.assertEqual(self.compare([1, 1, 1], [1] * 5)["named"]["reading"], "about the same")

    def test_questions_and_tools_are_never_mixed(self):
        records = [record("Joe", engine="chatgpt")] * 3 + [record("Joe", engine="perplexity", run="after")] * 3
        self.assertEqual({r["named"]["reading"] for r in answers.compare(records, ["Joe"], "e.com", "before", "after")}, {"too few answers"})

    def test_an_answer_that_was_not_shown_is_counted_apart(self):
        records = [record("", shown=False)] * 2 + [record("Joe")]
        result = answers.summary(records, ["Joe"], "e.com")[0]
        self.assertEqual((result["checked"], result["shown"], result["named"]), (3, 1, 1))


class Saving(unittest.TestCase):
    def test_answers_are_added_and_read_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "answers.jsonl")
            answers.save(path, [record("one")])
            answers.save(path, [record("two \u2028 lines")])
            self.assertEqual([r["text"] for r in answers.load(path)], ["one", "two \u2028 lines"])

    def test_a_damaged_line_is_named_not_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "answers.jsonl")
            answers.save(path, [record("one")])
            with open(path, "a") as handle:
                handle.write("{bad\n")
            with self.assertRaisesRegex(ValueError, "line 2"):
                answers.load(path)


class Service:
    def __init__(self, *replies):
        self.replies, self.asked = list(replies), []

    def get(self, url, allow=None):
        self.asked.append(url)
        self.refused = allow("https://elsewhere.test/") if allow else ""
        reply = self.replies.pop(0)
        if isinstance(reply, tuple):
            return fetch.Page(url=url, status=reply[0], text=reply[1], error=reply[2])
        return fetch.Page(url=url, status=200, text=json.dumps(reply))


BLOCKS = {"text_blocks": [{"type": "paragraph", "snippet": "Try Joe."},
                          {"type": "list", "list": [{"title": "Sam", "snippet": "Open late", "list": [{"snippet": "Deep"}]}]},
                          {"type": "expandable", "text_blocks": [{"snippet": "Hidden part"}]}],
          "references": [{"link": "https://joe.com/"}, {"link": "javascript:bad"}, {"title": "no link"}]}


class Automatic(unittest.TestCase):
    def test_ai_mode_words_and_links_are_read(self):
        service = Service(BLOCKS)
        result = answers.ask_serpapi(service, "KEY", "best plumber & co", "google-ai-mode", "before")
        for words in ("Try Joe.", "Sam", "Open late", "Deep", "Hidden part"):
            self.assertIn(words, result["text"])
        self.assertEqual((result["links"], result["shown"]), (["https://joe.com/"], True))
        self.assertIn("q=best+plumber+%26+co", service.asked[0])
        self.assertIn("no_cache=true", service.asked[0])

    def test_an_overview_that_needs_a_second_call_is_followed(self):
        service = Service({"ai_overview": {"page_token": "T&1"}}, {"ai_overview": BLOCKS})
        result = answers.ask_serpapi(service, "KEY", "q", "google-ai-overview", "before")
        self.assertTrue(result["shown"])
        self.assertIn("page_token=T%261", service.asked[1])

    def test_words_in_tables_and_code_are_read(self):
        blocks = {"text_blocks": [{"type": "table", "table": [["Name", "Town"], ["Joe's", "Tulsa"]],
                                   "detailed": [[{"snippet": "Detailed"}]], "formatted": [{"x": "skip"}]},
                                  {"type": "code_block", "code": "print(1)"}]}
        result = answers.ask_serpapi(Service(blocks), "KEY", "q", "google-ai-mode", "before")
        self.assertTrue(result["shown"])
        for words in ("Joe's", "Tulsa", "print(1)"):
            self.assertIn(words, result["text"])

    def test_no_overview_is_recorded_as_not_shown(self):
        self.assertFalse(answers.ask_serpapi(Service({"organic_results": []}), "KEY", "q", "google-ai-overview", "before")["shown"])

    def test_the_key_is_never_sent_on_to_another_address(self):
        service = Service(BLOCKS)
        answers.ask_serpapi(service, "KEY", "q", "google-ai-mode", "before")
        self.assertTrue(service.refused)

    def test_failures_stop_and_never_show_the_key(self):
        for reply in [(401, '{"error":"Invalid key SECRET"}', ""), (0, "", "timed out"), (200, "<html>", ""), {"error": "Out of searches SECRET"}]:
            with self.subTest(reply=reply):
                with self.assertRaises(answers.Problem) as caught:
                    answers.ask_serpapi(Service(reply), "SECRET", "q", "google-ai-mode", "before")
                self.assertNotIn("SECRET", str(caught.exception))

    def test_googles_no_results_message_is_not_a_failure(self):
        reply = {"error": "Google hasn't returned any results for this query."}
        self.assertFalse(answers.ask_serpapi(Service(reply), "KEY", "q", "google-ai-overview", "before")["shown"])

    def test_the_most_searches_a_job_can_use_is_known_first(self):
        self.assertEqual(answers.most_searches(["google-ai-mode"] * 15), 15)
        self.assertEqual(answers.most_searches(["google-ai-mode", "google-ai-overview"] * 15), 45)


class Keys(unittest.TestCase):
    def test_a_key_file_others_can_read_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "key")
            with open(path, "w") as handle:
                handle.write(" abc123 \n")
            os.chmod(path, 0o644)
            with self.assertRaisesRegex(answers.Problem, "chmod 600"):
                answers.read_key("NOT_SET_ANYWHERE", path)
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
            self.assertEqual(answers.read_key("NOT_SET_ANYWHERE", path), "abc123")

    def test_no_key_is_an_empty_answer(self):
        self.assertEqual(answers.read_key("NOT_SET_ANYWHERE", "/no/such/file"), "")


if __name__ == "__main__":
    unittest.main()
