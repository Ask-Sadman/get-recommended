# Security

## What Get Recommended can do

| Part | What it can do |
|---|---|
| Scripts | Read public web pages, read the files you give them and write new results. They use only Python's built-in tools. They cannot run commands, delete files or send changes to a website. |
| 6 site agents | Read files with `Read`, `Grep` and `Glob`. Their instructions limit them to the saved `pages` folder. They have no web, command or editing tools. |
| 4 web agents | Use `WebSearch` and `WebFetch`. They have no file, command or editing tools. |
| `/get-recommended:fix` | Tells Claude to ask before each change to a file on your computer, and not to publish anything. Claude can load it when you ask for fixes. Loading it does not approve any change. |

Claude follows the skill instructions, and your Claude Code permission settings still apply. No skill approves its own tools. Please keep Claude's permission prompts on.

The plugin has no hooks, background tasks, MCP servers, install scripts, telemetry or extra packages. Nothing runs when you open Claude.

## When the scripts open a website

- They use only `http` on port 80 and `https` on port 443. They send no cookies or logins, and never run code from a page.
- They look up the site's address and refuse private, local and special-use ranges. They connect only to the address they checked, and check each redirect in the same way.
- Before opening each page, sitemap or redirect, they check that it is on the same site and allowed by robots.txt. The `www` version counts as the same site. If the home page sends visitors to another site, the check stops and shows you that address.
- If robots.txt cannot be read, they try only the home page.
- They skip addresses with common words for signing in or out, carts, accounts, admin pages, deleting and unsubscribing. They also skip page addresses with a `?`, but sitemap addresses can have one. Unusual addresses can still get through, so this lowers the risk but cannot remove it.
- They wait between requests, read up to 50 pages and 10 sitemaps, and limit the size of each file before and after unpacking.
- Each request has a 30-second limit after the name lookup. This covers redirects and slow replies. Your computer's own limits apply to name lookups. The optional PageSpeed and SerpApi requests have a 100-second limit.
- The page reader limits the number of tags and the amount it saves. It marks a page as partly read if it reaches a limit, and does not report missing parts on that page.

## What leaves your computer

- **Claude:** what Claude reads becomes part of your conversation. This includes saved pages, search data and script results.
- **The website you check:** receives normal page requests from your internet address.
- **Web agents:** search for public business facts and questions.
- **Google PageSpeed:** receives your home page address, plus your key if you use one. This happens only if you run the speed test.
- **SerpApi:** receives your questions and key, only if you use it. You agree to the most searches it can use first.

Keys are read from an environment variable or a file in `~/.get-recommended`. On Mac and Linux, the script refuses a key file that other people on the computer can read. The scripts do not print keys or save them in results. If PageSpeed or SerpApi tries to redirect a request, the script stops, so your key is not sent to another address.

## Known limits

- The approval steps in the `fix` skill are instructions to Claude, not a lock. If Claude edits your site and does not load the skill, its rules do not apply. Keep Claude's permission prompts on, keep a backup, and use `/get-recommended:fix` when you want changes.
- A website can include words meant to trick an AI. The agents are told not to follow them, and their tools are limited. This lowers the risk but cannot remove it. Check findings before you act on them.
- The script checks quotes only against what it saved from each page. This includes the title, description, words, phone links and structured data. Long pages are saved only in part. It does not check quotes from other websites, and a finding can have no quote.
- A finding by Claude can be marked "Fix first" only if at least one quote of 8 or more letters or numbers is on a saved page. Letters in some languages without spaces count twice.
- The 6 site agents can use only saved pages as evidence. The report keeps links to official sources only if they are on a short list of sites and have no `?`. Findings from the web agents can link to other sites, so check an address before you open it.
- A quote being on a page does not prove that the agent understood it correctly.
- The page reader does not run JavaScript or apply stylesheets. It can miss some words, or include words that show only at certain times.
- robots.txt does not show whether a firewall blocks a bot.

## Report a problem

Please use **Report a vulnerability** on the [Security tab](https://github.com/Ask-Sadman/get-recommended/security). Do not include passwords, keys or private data. For other bugs, open an issue.
