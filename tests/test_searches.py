import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import searches  # noqa: E402

HEAD = "Top queries,Clicks,Impressions,CTR,Position\n"


class Searches(unittest.TestCase):
    def read(self, text, names=(), encoding="utf-8"):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding=encoding) as handle:
            handle.write(text)
        self.addCleanup(os.remove, handle.name)
        return searches.find(handle.name, list(names))

    def test_near_misses_are_sorted_by_how_often_they_were_seen(self):
        result = self.read(HEAD + "a,1,50,2%,8.5\nb,2,\"1,200\",0.17%,12\ntop,9,500,2%,1.2\nfar,0,900,0%,45\nrare,0,3,0%,9\n")
        self.assertEqual([row["search"] for row in result["near_misses"]], ["b", "a"])
        self.assertEqual(result["near_misses"][0]["impressions"], 1200)

    def test_good_positions_with_few_clicks_are_found(self):
        result = self.read(HEAD + "seen,1,400,0.25%,2.0\nclicked,80,400,20%,2.0\n")
        self.assertEqual([row["search"] for row in result["seen_but_not_clicked"]], ["seen"])

    def test_questions_are_found(self):
        result = self.read(HEAD + "how much is a plumber,0,5,0%,30\nhowell plumber,0,5,0%,30\nis it open?,0,5,0%,30\n")
        self.assertEqual([row["search"] for row in result["questions"]], ["how much is a plumber", "is it open?"])

    def test_searches_for_the_business_name_are_counted_apart(self):
        result = self.read(HEAD + "joe's plumbing hours,1,90,1%,9\nplumber,1,90,1%,9\n", ["Joe’s Plumbing"])
        self.assertEqual(([r["search"] for r in result["near_misses"]], result["name_searches"]), (["plumber"], 1))

    def test_a_short_business_name_is_not_found_inside_other_words(self):
        result = self.read(HEAD + "replace a tap,1,90,1%,9\nace plumbing,1,90,1%,9\n", ["Ace"])
        self.assertEqual((result["name_searches"], [r["search"] for r in result["near_misses"]]), (1, ["replace a tap"]))

    def test_a_huge_cell_or_broken_text_is_refused_clearly(self):
        with self.assertRaisesRegex(ValueError, "Queries.csv"):
            self.read(HEAD + '"' + "a" * 200_000 + '",1,1,1%,1\n')
        with self.assertRaisesRegex(ValueError, "Queries.csv"):
            self.read(HEAD + "caf\u00e9,1,1,1%,1\n", encoding="latin-1")

    def test_rows_that_cannot_be_read_are_counted(self):
        result = self.read(HEAD + "ok,1,50,2%,9\nbad,x,y,z,\nshort\n")
        self.assertEqual((result["rows"], result["rows_not_read"]), (1, 2))

    def test_a_byte_order_mark_and_plain_heading_are_fine(self):
        self.assertEqual(self.read("Query,Clicks,Impressions,CTR,Position\na,1,50,2%,9\n", encoding="utf-8-sig")["rows"], 1)

    def test_the_wrong_file_is_refused(self):
        for text in ("", "Page,Clicks\nx,1\n"):
            with self.assertRaisesRegex(ValueError, "Queries.csv"):
                self.read(text)


if __name__ == "__main__":
    unittest.main()
