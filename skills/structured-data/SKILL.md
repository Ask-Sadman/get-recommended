---
name: structured-data
description: Writes or repairs structured data (schema.org JSON-LD) using only facts shown on the page. Use for schema markup, rich results, LocalBusiness, Organization, Person, Product or Article data.
---

# Write structured data

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

Structured data is a small block of code that gives search engines facts about a page. It can make a page able to show some rich results, but it does not guarantee them. Google says its AI features need no special type.

## 1. Choose the right type

Read the page and find its main purpose. Open Google's [list of supported types](https://developers.google.com/search/docs/appearance/structured-data/search-gallery), then open the guide for the type that fits. Use its current required and recommended parts. If no Google type fits, say so. A schema.org type can still be valid, but do not say it will create a Google result.

- Use one main business on the home or contact page. Choose the most exact type that is true.
- Use Person or ProfilePage for a creator's own page if it fits.
- Use Product only on a page about that product, with what is for sale now.
- Do not add FAQPage or HowTo to get a Google rich result. Google no longer shows those.
- Do not mark up reviews a business publishes about itself to get stars.

## 2. Match every fact to the page

Make a table with each property, its value, and the exact visible words that support it. If the words are not on the page, leave the property out or ask the owner to add the fact to the page first. Never make up a rating, price, date, address, social account or ID.

Use full https addresses. Use the correct date, currency, country and opening-hours formats from the guide.

## 3. Write the code

Give one valid JSON-LD block. Do not add comments or placeholder values. If a fact is missing, list it outside the code. If a value contains `<`, write it as `\u003c` so it cannot end the script block.

Show the code and the table together. Do not edit the site here. To add it, use `/get-recommended:fix`.

## 4. Test it

Ask the person to use Google's [Rich Results Test](https://search.google.com/test/rich-results) for Google types, or the [Schema Markup Validator](https://validator.schema.org/) for others. Both can test pasted code before it is published. After it goes live, run `/get-recommended:search` again. Passing a test shows that the code can be read. It does not prove that the facts are true or that a rich result will appear.
