---
name: search
description: Checks one website for Google and AI search, and lists what to fix first. Not for general web searches, finding files or looking things up. Use when someone wants an SEO audit, wants to know why Google, ChatGPT, Perplexity or Claude does not mention them, or wants to know what to fix first.
---

# Check a site

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

## 1. Get the basics

The website address normally comes right after the command, as in `/search example.com`. Use what the person already told you. Ask only if the address is missing. If you do not know the business name, area or customer questions, work them out from the saved pages and say that you did.

Only check a site the person owns or has a good reason to review. The script reads public pages slowly and follows robots.txt.

## 2. Run the script

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" check "ADDRESS" --pages 20
```

Results go in `get-recommended-results`, inside the current folder. The limit is 50 pages. The script prints the results folder. Use that full path from here on.

Read `pages/index.txt` in that folder.

- If no pages could be read, stop and explain why. Do not run the agents.
- A page marked `not read` shows the reason where its title would be. If the status is 401, 403, 429 or 503, or the reason is `timed out`, `could not connect`, `the secure connection could not be checked` or a check for automated visits, the tool may have been refused or had a problem of its own. Do not say the page or site is down.
- If `the secure connection could not be checked` appears for several sites, Python on this computer may be missing its certificates. If the person uses a Mac and got Python from python.org, suggest opening the `Install Certificates` file that came with it. It is with Python in Applications.
- If the script says the address sends visitors to another site, show the person that address and ask before you check it.

## 3. Offer the speed test

Explain that this sends the home page's address to Google. Run it only if the person agrees.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" speed "FOLDER"
```

Say "not measured" if it gives no result.

## 4. Run the agents

Read the home page file and up to 4 other useful page files. Write down the public facts: name, what it offers, places served, and public phone number and address if shown. Then choose up to 10 questions a customer would ask before buying.

Start these agents together, each with its own task:

| Agent | Give it |
|---|---|
| `get-recommended:customer-questions` | The full results folder path and the questions |
| `get-recommended:service-pages` | The full results folder path |
| `get-recommended:trust` | The full results folder path |
| `get-recommended:clear-facts` | The full results folder path |
| `get-recommended:site-structure` | The full results folder path |
| `get-recommended:structured-data-review` | The full results folder path |
| `get-recommended:listings` | Public facts only |
| `get-recommended:who-shows-up` | Public facts, up to 5 questions and one line on what the site already covers |
| `get-recommended:mentions` | Public facts only |

Do not give the web agents a folder path or any file. Skip `listings` if the business has no public place or phone number. The web agents will search for the public business name, facts and questions. Show the person what will be shared, ask if that is OK and wait for a yes. If they have already agreed to this, do not ask again. If they say no or cannot answer, run only the first six.

## 5. Save what they found

For each agent that returned valid JSON, use the Write tool to save that JSON unchanged as `FOLDER/judged/AGENT-NAME.json`. Do not add, improve or correct a finding. If the JSON is not valid, ask that agent once for valid JSON. If it fails again, do not save a file, and say that check did not finish.

Then build the report:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" report "FOLDER"
```

The script leaves out findings without enough proof. This includes quotes that are not on the saved page, and links to other sites from the first six agents. Do not put those findings back. A finding about another website has a link, but the script cannot check its words.

## 6. Tell the person

1. Give the one thing to do first, and why.
2. List up to 5 fixes in order. If agents found the same problem, list it once and say which agents found it. For each, link to its proof and say whether a script measured it or Claude judged it.
3. Say which checks did not run or could not open something (see "What Claude says it checked" in the report), how many pages were read, how many links were not opened and how many findings were left out.
4. Link to `report.html` and `report.md`.
5. Do not edit the site during this check. Offer the next step: `/get-recommended:fix` to make changes. If the person asks for changes in their own words, load that skill first. You can also offer `/get-recommended:answers` to record what AI tools say now.
