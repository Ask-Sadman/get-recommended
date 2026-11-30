import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import schema  # noqa: E402


def problems(data, text="Joe's Plumbing. Call (555) 010-2000.", phones=()):
    block = data if isinstance(data, str) else json.dumps(data)
    return [p["id"] for p in schema.check([block], text, list(phones))["problems"]]


class Schema(unittest.TestCase):
    def test_types_are_found_inside_graphs_and_lists(self):
        data = [{"@graph": [{"@type": ["Plumber", "Thing"], "name": "x", "address": "y"}]}, {"@type": "https://schema.org/WebSite"}]
        self.assertEqual(schema.check([json.dumps(data)], "x", [])["types"], ["Plumber", "Thing", "WebSite"])

    def test_broken_json_is_reported(self):
        self.assertEqual(problems("{bad"), ["schema-broken"])

    def test_a_hostile_block_is_reported_not_crashed_on(self):
        self.assertEqual(problems("[" * 100_000), ["schema-broken"])

    def test_a_wide_hostile_block_is_quick(self):
        for data in ("[" + "[],[[]]," * 60_000 + "1]", '{"@graph":[' + '{"@type":"A"},' * 30_000 + "1]}"):
            started = time.monotonic()
            schema.check([data], "x", [])
            self.assertLess(time.monotonic() - started, 2)

    def test_types_inside_other_items_are_noticed(self):
        data = {"@type": "Article", "publisher": {"@type": "Organization", "name": "Elsewhere"}}
        result = schema.check([json.dumps(data)], "x", [])
        self.assertEqual((result["types"], result["inside"], result["problems"]), (["Article"], ["Organization"], []))

    def test_business_types_outside_the_list_are_recognised(self):
        for kind in ("PetStore", "TattooParlor", "MedicalClinic", "PlumbingService", "NightClub", "Organization"):
            self.assertTrue(schema.is_described({kind}), kind)
        for kind in ("Article", "WebPage", "BreadcrumbList", "Thing", "WebSite"):
            self.assertFalse(schema.is_described({kind}), kind)

    def test_odd_but_valid_json_is_fine(self):
        for data in ["5", "null", '"text"', "[]", '{"@type": 5}', '{"@graph": "x"}']:
            self.assertEqual(problems(data), [])

    def test_local_business_needs_a_name_and_address(self):
        self.assertEqual(problems({"@type": "Plumber", "name": "Joe's Plumbing"}), ["schema-missing"])
        self.assertEqual(problems({"@type": "LocalBusiness", "name": "Joe's Plumbing", "address": {"@type": "PostalAddress"}}), [])

    def test_product_needs_a_name_and_one_of_three(self):
        self.assertEqual(problems({"@type": "Product", "name": "Tap"}), ["schema-missing"])
        self.assertEqual(problems({"@type": "Product", "name": "Tap", "offers": {"price": 5}}), [])

    def test_a_name_that_is_not_on_the_page_is_reported(self):
        self.assertEqual(problems({"@type": "Organization", "name": "Other Company"}), ["schema-mismatch"])

    def test_names_match_across_quotes_case_and_spacing(self):
        self.assertEqual(problems({"@type": "Organization", "name": "JOE’S  plumbing"}), [])

    def test_phone_numbers_match_in_any_format(self):
        good = {"@type": "Organization", "name": "Joe's Plumbing", "telephone": "+1 555-010-2000"}
        self.assertEqual(problems(good), [])
        self.assertEqual(problems(dict(good, telephone="555 999 0000")), ["schema-mismatch"])
        self.assertEqual(problems(dict(good, telephone="555 999 0000"), phones=["5559990000"]), [])

    def test_phone_numbers_match_with_and_without_a_country_code(self):
        for full, local in (("+33 1 42 68 53 00", "01 42 68 53 00"), ("+34 912 345 678", "912 345 678"), ("+61 2 9374 4000", "(02) 9374 4000"),
                            ("+65 6123 4567", "6123 4567"), ("+44 (0)20 7946 0958", "020 7946 0958")):
            with self.subTest(full=full):
                data = {"@type": "Organization", "name": "Joe's Plumbing", "telephone": full}
                self.assertEqual(problems(data, text="Joe's Plumbing. Call " + local), [])

    def test_own_reviews_are_flagged_only_on_the_business_itself(self):
        self.assertEqual(problems({"@type": "Organization", "name": "Joe's Plumbing", "aggregateRating": {"ratingValue": 5}}), ["schema-own-reviews"])
        self.assertEqual(problems({"@type": "Product", "name": "Tap", "aggregateRating": {"ratingValue": 5}}), [])


if __name__ == "__main__":
    unittest.main()
