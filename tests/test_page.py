import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from getrec import page  # noqa: E402

HTML = """<!doctype html><html lang="en"><head><title> Joe's &amp; Sons
Plumbing </title><meta name="Description" content="Fast help."><meta name="robots" content="index, nosnippet">
<meta name="googlebot" content="max-snippet:0"><meta name="viewport" content="width=device-width">
<link rel="canonical" href="/home"><script type="application/ld+json">{"@type":"Plumber"}</script>
<script>var hidden = "not words";</script><style>.x{}</style></head><body><svg><title>Icon</title></svg>
<h1>Leaks <em>fixed</em></h1><p>Call us today.</p><h2>Prices</h2><noscript>turn on scripts</noscript>
<template>not shown</template><img src="a.jpg"><img src="b.jpg" alt=""><img src="c.jpg" alt="Van">
<a href="/prices#top">Prices</a><a href="https://other.com/x">Other</a><a href="mailto:a@b.c">Mail</a>
<a href="tel:+1-555-0100">Call</a><a href="http://[bad">Bad</a><a href="/ads" rel="nofollow">Ads</a></body></html>"""


class Reading(unittest.TestCase):
    def setUp(self):
        self.facts = page.read(HTML, "https://joes.com/")

    def test_head_details(self):
        self.assertEqual(self.facts["title"], "Joe's & Sons Plumbing")
        self.assertEqual(self.facts["description"], "Fast help.")
        self.assertEqual(self.facts["canonicals"], ["https://joes.com/home"])
        self.assertEqual((self.facts["lang"], self.facts["viewport"]), ("en", True))

    def test_robots_directives_for_everyone_and_google(self):
        self.assertEqual(self.facts["robots"], ["index", "nosnippet", "max-snippet:0"])

    def test_headings_in_order(self):
        self.assertEqual(self.facts["headings"], [[1, "Leaks fixed"], [2, "Prices"]])

    def test_only_visible_words_are_read(self):
        self.assertIn("Call us today.", self.facts["text"])
        for hidden in ("not words", "turn on scripts", "not shown", "Plumber", "Icon"):
            self.assertNotIn(hidden, self.facts["text"])
        self.assertEqual(self.facts["words"], len(self.facts["text"].split()))

    def test_links_are_complete_and_bad_ones_are_dropped(self):
        self.assertEqual(self.facts["links"], ["https://joes.com/prices", "https://other.com/x", "https://joes.com/ads"])

    def test_phone_numbers_come_from_phone_links(self):
        self.assertEqual(self.facts["phones"], ["+1-555-0100"])

    def test_an_empty_alt_is_a_choice_but_a_missing_one_is_counted(self):
        self.assertEqual((self.facts["images"], self.facts["images_without_alt"]), (3, 1))

    def test_structured_data_is_kept_as_written(self):
        self.assertEqual(self.facts["jsonld"], ['{"@type":"Plumber"}'])


class HiddenParts(unittest.TestCase):
    def words(self, html):
        return page.read(html, "https://e.com/")["text"]

    def test_parts_marked_as_hidden_are_not_read_as_visible(self):
        for start in ('<div hidden>', '<div hidden="">', '<div style="color:red; DISPLAY : none">', '<dialog>'):
            with self.subTest(start=start):
                end = "</dialog>" if "dialog" in start else "</div>"
                self.assertEqual(self.words("<p>a</p>%s<div>x<div>y</div></div><h1>z</h1>%s<p>b</p>" % (start, end)), "a b")

    def test_hidden_headings_and_images_are_not_counted(self):
        facts = page.read('<div hidden><h1>x</h1><img src="a"></div><h1>Real</h1>', "https://e.com/")
        self.assertEqual((facts["headings"], facts["images"]), ([[1, "Real"]], 0))

    def test_open_parts_are_read(self):
        self.assertEqual(self.words('<dialog open>a</dialog><div hidden="until-found">b</div><details><summary>c</summary>d</details>'),
                         "a b c d")

    def test_a_hidden_tag_with_no_end_does_not_hide_the_rest(self):
        self.assertEqual(self.words('<img hidden src="x"><br hidden><input hidden>a'), "a")
        self.assertEqual(self.words("<p hidden>x<p>a</p><div>b</div>"), "a b")
        self.assertIn("b", self.words("<ul><li hidden>x<li>a</ul><p>b</p>"))

    def test_a_hidden_part_ends_when_its_parent_ends(self):
        self.assertEqual(self.words("<div><span hidden>x</div><p>a</p>"), "a")
        self.assertEqual(self.words("<section><div hidden>x</section>a"), "a")

    def test_a_line_break_does_not_end_a_hidden_paragraph(self):
        self.assertEqual(self.words("<p hidden>x<br>y<b>z</b></p>a"), "a")

    def test_links_in_hidden_parts_are_still_found(self):
        facts = page.read('<div hidden><a href="/menu">Menu</a></div>', "https://e.com/")
        self.assertEqual((facts["links"], facts["text"]), (["https://e.com/menu"], ""))


class Markup(unittest.TestCase):
    def words(self, html):
        return page.read(html, "https://e.com/")["text"]

    def test_attributes_are_read_in_every_common_form(self):
        for html in ('<a href="/x">', "<a href='/x'>", "<a href=/x>", "<A HREF = '/x' >", '<a class="y"href="/x">', '<a\nhref="/x"/>',
                     '<a title="a > b" href="/x">', '<a href="/x" href="/y">', "<a hidden href=/x>"):
            with self.subTest(html=html):
                self.assertEqual(page.read(html, "https://e.com/")["links"], ["https://e.com/x"])

    def test_comments_scripts_and_styles_are_not_words(self):
        for html in ("a<!-- <p>no --> b", "a<!--> b", "a<!doctype x> b", "a<?php no ?> b", "a<![CDATA[no]]> b", "a<script>no<p></script> b",
                     "a<STYLE>no</Style > b", "a<script>'</scripty>'</script> b", "a<iframe>no</iframe> b"):
            with self.subTest(html=html):
                self.assertEqual(self.words(html), "a b")

    def test_ordinary_signs_in_text_are_kept(self):
        self.assertEqual(self.words("1 < 2 & 3 &lt; 4 &amp; <3 &eacute;&#233;&#xe9;"), "1 < 2 & 3 < 4 & <3 \u00e9\u00e9\u00e9")

    def test_text_boxes_hold_words_not_tags(self):
        self.assertEqual(page.read("<textarea><h1>x</h1></textarea>", "https://e.com/")["headings"], [])

    def test_a_drawing_that_closes_itself_hides_nothing(self):
        self.assertEqual(self.words("a<svg/> b"), "a b")

    def test_languages_without_spaces_are_counted_fairly(self):
        self.assertGreater(page.read("<p>" + "\u65e5\u672c\u8a9e" * 400, "https://e.com/")["words"], 300)
        self.assertEqual(page.read("<p>one two three", "https://e.com/")["words"], 3)

    def test_other_kinds_of_structured_data_are_noticed(self):
        html = '<div itemscope itemtype="https://schema.org/PetStore"></div><div typeof="Organization"></div>'
        self.assertEqual(page.read(html, "https://e.com/")["other_data"], ["https://schema.org/PetStore", "Organization"])


class Awkward(unittest.TestCase):
    def test_broken_pages_do_not_crash(self):
        for html in ["", "<", "<title>", "<h1>Open", "<script>", "<![bad", "</p></div>", "<a href>", "\x00"]:
            with self.subTest(html=html):
                page.read(html, "https://e.com/")

    def test_base_address_is_used_for_links(self):
        facts = page.read('<base href="https://e.com/shop/"><a href="x">X</a>', "https://e.com/")
        self.assertEqual(facts["links"], ["https://e.com/shop/x"])

    def test_words_in_neighbouring_blocks_stay_apart(self):
        self.assertEqual(page.read("<p>one</p><p>two</p><b>th</b>ree", "https://e.com/")["text"], "one two three")

    def test_long_text_is_cut_but_fully_counted(self):
        facts = page.read("<p>" + "word " * 9000 + "</p>", "https://e.com/")
        self.assertEqual(facts["words"], 9000)
        self.assertLessEqual(len(facts["text"]), page.TEXT_LIMIT)

    def test_header_directives_for_other_bots_are_ignored(self):
        self.assertEqual(page.header_rules(["noindex, googlebot: nosnippet, otherbot: none, noarchive"]),
                         ["noindex", "nosnippet"])

    def test_one_header_for_another_bot_does_not_hide_the_next_header(self):
        self.assertEqual(page.header_rules(["otherbot: noindex", "nosnippet"]), ["nosnippet"])

    def test_a_date_with_commas_and_colons_does_not_hide_the_next_rule(self):
        self.assertEqual(page.header_rules(["unavailable_after: Wed, 25 Jun 2030 15:00:00 PST, noindex, max-snippet: 20"]),
                         ["unavailable_after", "noindex", "max-snippet:20"])


class Hostile(unittest.TestCase):
    def test_every_hostile_page_is_read_quickly(self):
        big = 400_000
        cases = {
            "open links": "<a " * big, "open quotes": "<a b=\"" * big, "mixed quotes": "<a b='c\" " * big,
            "odd marks": "<![ ]>" + "<![" * big, "comments": "<!--" * big, "ends": "</" * big, "less than": "<" * big,
            "spaces": "<a" + " " * 3_000_000 + ">", "equals": "<a" + "=" * 2_000_000, "svgs": "<svg>" * 100_000 + "</p>" * 300_000,
            "spans": "<span hidden>" * 100_000 + "</p>" * 300_000, "deep": "<div>" * 300_000 + "</div>" * 300_000,
            "scripts": "<script>" * big, "script ends": "<script>" + "</scrip" * big, "titles": "<title>" + "&amp;" * big,
            "codes": "&#" + "9" * 2_000_000 + ";", "amps": "&" * 2_000_000, "phones": "".join('<a href="tel:%d">' % n for n in range(60_000)),
            "links": "".join('<a href="/%d">' % n for n in range(60_000)), "headings": "<h1>" * 100_000,
            "canonicals": '<link rel="canonical" href="/x">' * 60_000, "rules": '<meta name="robots" content="' + "a," * big + '">',
            "data": ('<script type="application/ld+json">' + "x" * 5000 + "</script>") * 800,
        }
        for name, html in cases.items():
            with self.subTest(name=name):
                started = time.monotonic()
                facts = page.read(html, "https://e.com/")
                self.assertLess(time.monotonic() - started, 4)
                self.assertLess(len(json.dumps(facts)), page.MOST_SAVED)

    def test_a_page_with_too_many_parts_is_marked_as_only_partly_read(self):
        self.assertTrue(page.read("<b>" * (page.MAX_TAGS + 5), "https://e.com/")["partial"])
        self.assertTrue(page.read('<script type="application/ld+json">' + "x" * (page.MAX_JSONLD + 1) + "</script>", "https://e.com/")["partial"])
        self.assertFalse(page.read(HTML, "https://e.com/")["partial"])

    def test_invisible_and_broken_characters_are_removed(self):
        hidden = "".join(map(chr, [0xE0041, 0x202E, 0x200B, 0xAD, 0xFEFF, 0xD800, 0x1, 0xE0101]))
        facts = page.read("<title>a%sb</title><h1>c%sd</h1><p>e%sf" % (hidden, hidden, hidden), "https://e.com/")
        self.assertEqual((facts["title"], facts["headings"][0][1], facts["text"][-2:]), ("ab", "cd", "ef"))

    def test_letters_that_need_joiners_are_kept(self):
        word = "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645"
        self.assertEqual(page.read("<p>" + word, "https://e.com/")["text"], word)


if __name__ == "__main__":
    unittest.main()
