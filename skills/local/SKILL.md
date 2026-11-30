---
name: local
description: Checks how a local business appears in public, including its Google Business Profile, reviews and listings. Use for local SEO, Google Maps or near-me searches.
---

# Check a local business

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

## 1. Find out what kind of business it is

Find out whether customers visit it, it visits customers, or both. Ask if you are not sure. If it only visits customers, do not suggest showing its address. Do not publish a home address.

Use only public facts. Ask the owner to confirm the official name, public phone number, public address if it has one, places served, hours and website.

## 2. Check the site

Use the newest `/get-recommended:search` results, or offer to run a check. Look for consistent facts, clear services, real places served, proof of work and an easy way to call, book or visit. If the LocalBusiness data needs work, use `/get-recommended:structured-data`.

## 3. Check the Google Business Profile with the owner

Do not sign in or change the profile. Ask the owner to look at each item and tell you what it says:

- Is the name the one used in real life, with no extra keywords?
- Does the main category fit best? Is each extra category true?
- Are the address or service area, phone number, website and hours right, including special hours?
- Are the services, description and photos real and up to date?
- Does it allow messages or bookings that no one answers?
- Are there any warnings or unexpected edits?

Before you suggest a change, open Google's current [Business Profile guidelines](https://support.google.com/business/answer/3038177). If you cannot open them, say so.

## 4. Check reviews

Ask the owner for the number of reviews, the average and some recent themes. Do not judge a business by a target number. Suggest asking all real customers in the same way. Do not offer rewards, ask only happy customers, write reviews for people or pressure anyone to change a review.

For replies, help the owner be calm and useful. Do not share private details or admit a legal fault. Show each reply before it is used, and never post it.

## 5. Check listings

Tell the person that their public business details will be used in web searches. If they agree, give those details to `get-recommended:listings`. Open the proof for each result before you report it.

## 6. Give the results

List wrong facts first, then missing basics and improvements. For each item, say whether the owner told you, a script measured it, or Claude judged it from a public page. Also list what was not checked. Do not promise a position on Google Maps.
