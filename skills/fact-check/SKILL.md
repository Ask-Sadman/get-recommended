---
name: fact-check
description: Checks facts, numbers, quotes and links in a draft before it is published. Use for articles, web pages, scripts, posts or AI-written text.
---

# Check the facts

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

## 1. List the claims

Read the draft. List each claim that can be checked: numbers, dates, prices, quotes, named people or companies, laws, health or safety advice, comparisons, and statements about studies or products. Leave out opinions that are clearly opinions.

Keep the exact wording, the part of the draft it came from and any source link. Mark claims about the person's own business as `ask the owner`. If there are more than 30, check the ones that could cause the most harm first and say which were not checked.

Do not send private details, unpublished plans or the whole draft to an agent or search. If a claim is private, ask the owner to check it.

## 2. Check them

Give the public claims and their source links to `get-recommended:fact-checker`, up to 10 at a time. Ask it to find the original sources.

Open the source yourself for every result marked `supported` or `wrong` that could affect health, money, safety, the law or someone's reputation. If your result is different, use `unclear` and explain why. If you cannot open the source, use `not checked`.

## 3. Check the draft itself

- Look for numbers, dates and names that do not match within the draft.
- Compare each quote with its source, word for word.
- A link that works does not prove the claim. The page it opens has to support it.
- A page that refuses an automated visit is `not checked`. It is not broken.

## 4. Give the results

Put `wrong` claims first, then `unclear`, `not checked`, `ask the owner` and `supported`. For each, give the claim, the result, the reason, the source and date, and suggested wording if needed.

Say whether anything needs to change before publishing. Do not say that the whole draft is true. Do not change it until the person agrees.
