<p align="center">
  <a href="https://asksadman.com">
    <picture>
      <source media="(prefers-reduced-motion: reduce)" srcset="assets/header-still.png">
      <img src="assets/header.webp" alt="Get Recommended by Ask Sadman. In a short animation, striped curtains open on a plain city made of websites. A cat brings a magnifying glass, and the city turns to color. Sadman waves as the title lands. See what Google and AI can read on your site. Then fix what gets in the way." width="100%">
    </picture>
  </a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1F3FB5?style=flat-square" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/Python-3.9%2B-1F3FB5?style=flat-square" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/extra%20packages-0-FF8A00?style=flat-square" alt="0 extra packages">
  <img src="https://img.shields.io/badge/hooks-0-FF8A00?style=flat-square" alt="0 hooks">
  <a href="https://asksadman.com"><img src="https://img.shields.io/badge/by-asksadman.com-FFD76A?style=flat-square" alt="By asksadman.com"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-you-can-ask-for">Skills</a> ·
  <a href="#the-agents">Agents</a> ·
  <a href="#why-you-can-check-its-work">Evidence</a> ·
  <a href="SECURITY.md">Security</a>
</p>

Get Recommended is a Claude Code plugin. It checks what Google, ChatGPT, Perplexity and Claude can read on your site. You get a list of what to fix first, with evidence for each finding.

No one can promise that Google or an AI assistant will name your business. This helps you fix what they can read.

<p align="center">
  <img src="assets/demo.gif" alt="Animated example with a made-up site. The check reads 2 pages. The scripts and one agent list their findings. The first one is that the page tries to give orders to an AI reviewer. The agent reports it and does not follow it." width="860">
</p>

<p align="center"><sub>This animation shows saved results from a made-up test site, checked by the scripts and one agent. <a href="examples/report.md">Read the full report.</a></sub></p>

## Install

You need [Claude Code](https://code.claude.com/docs/en/overview) and [Python 3.9 or newer](https://www.python.org/downloads/).

In Claude Code, run these one at a time:

```text
/plugin marketplace add Ask-Sadman/get-recommended
```

```text
/plugin install get-recommended@ask-sadman
```

Start a new session, then check your site:

```text
/search yourwebsite.com
```

You do not need an API key.

If you have another skill or plugin with a `/search` command, it might run instead. This one always runs Get Recommended:

```text
/get-recommended:search yourwebsite.com
```

<details>
<summary><strong>Use your terminal instead</strong></summary>

```bash
claude plugin marketplace add Ask-Sadman/get-recommended
```

```bash
claude plugin install get-recommended@ask-sadman
```

</details>

## How it works

<p align="center">
  <img src="assets/how-it-works.png" alt="1. Read: a script reads your public pages and never changes your site. 2. Check: scripts measure what they can, and agents judge the rest. 3. Prove it: every finding needs evidence. 4. Fix: you say yes to each change, and nothing is published for you." width="100%">
</p>

## What you can ask for

| Skill | What you get |
|---|---|
| **`/search yourwebsite.com`** | A full check of your site, with what to fix first |
| `/get-recommended:fix` | Help with fixes, one approved change at a time |
| `/get-recommended:answers` | A record of what AI tools say about you, before and after |
| `/get-recommended:changes` | What changed on your site between two checks |
| `/get-recommended:search-console` | Useful searches people make, from your free Search Console export |
| `/get-recommended:page-plan` | Which pages to improve, add, combine or leave alone |
| `/get-recommended:comparison-page` | A fair comparison page with a source for each fact |
| `/get-recommended:fact-check` | A check of the claims in a draft before you publish it |
| `/get-recommended:local` | A check of your local business details, reviews and listings |
| `/get-recommended:structured-data` | Structured data that uses only facts shown on your page |

You can also ask in your own words, such as "Why doesn't ChatGPT mention my business?" For changes to your site, use `/get-recommended:fix`. It tells Claude to show you each change and wait for your yes. Keep Claude's permission prompts on too.

## The agents

Nine agents can help with a full check. A tenth checks facts before you publish.

| Agent | What it checks | Where it looks |
|---|---|---|
| `customer-questions` | Whether your site answers customers' questions | Saved pages |
| `service-pages` | Whether each thing you offer has a clear page | Saved pages |
| `trust` | Who is behind the site, and whether claims have support | Saved pages |
| `clear-facts` | Whether your main facts are clear and the same on each page | Saved pages |
| `site-structure` | Whether people can find your important pages | Saved pages |
| `structured-data-review` | Whether your structured data matches your pages | Saved pages |
| `listings` | Whether public listings show the right details | Web |
| `who-shows-up` | Which sites web search shows for customer questions | Web |
| `mentions` | What other websites say about you, and any wrong facts | Web |
| `fact-checker` | Whether sources support the claims in a draft | Web |

The agents that read your saved pages cannot use the web. The agents that use the web cannot open your files. None of them can run commands or change files.

## Why you can check its work

<p align="center">
  <img src="assets/report.png" alt="Part of a real report about a made-up site. The first finding says that the page tries to give orders to an AI reviewer. It includes why this matters, what to do, the page address and an exact quote." width="760">
</p>

- **Every finding has evidence.** The report says whether a script measured it or Claude judged it.
- **A script checks quotes from your saved pages.** If the words are not there, the whole finding is left out. It cannot check quotes from other websites.
- **It shows many of the things it could not check.** If a page refuses the tool or times out, the report says it could not be checked. It does not call the page broken.
- **There is no made-up score.** You get a list of fixes in order.
- **It skips old tricks.** For example, [Google Search does not use `llms.txt`](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide), and it [no longer shows FAQ rich results](https://developers.google.com/search/updates).
- **Training bots are your choice.** You can block GPTBot and still allow ChatGPT's search bot. The report does not count blocking training bots as a problem.

## Optional extras

| Extra | What it adds | Setup |
|---|---|---|
| Search Console export | Real searches from Google. The script does not need a key. | Export `Queries.csv` in English |
| PageSpeed key | Speed checks when Google's shared limit is used up | Set `PAGESPEED_KEY` |
| SerpApi key | Google AI Overview and AI Mode answers | Set `SERPAPI_KEY` |

You can also paste in AI answers without a key. Before it uses SerpApi, Claude shows you the most searches it could use and waits for your yes.

Never paste a key into a chat. On Mac or Linux, you can save it in `~/.get-recommended/serpapi-key` or `~/.get-recommended/pagespeed-key`, then run `chmod 600` on that file.

## Good to know

- It reads up to 20 pages unless you ask for more. The limit is 50.
- It does not run JavaScript, so it may miss words that need it.
- AI answers change. The `answers` skill needs at least 3 answers from each run before it compares them.
- It can change site files on your computer after you approve each change. If you use a site builder, you get the exact text to paste in.
- A full check can start up to 9 agents, so it uses more of your Claude plan than a normal chat.

See [SECURITY.md](SECURITY.md) for what it can do, what leaves your computer and its known limits.

## Test it yourself

Download the repo, open its folder in your terminal, then run:

```bash
python3 -m unittest discover -s tests
```

The tests cover unsafe web addresses, slow and hostile servers, huge or broken pages, redirects, robots.txt rules, hidden text, quote checks, key safety and the limits on each agent.

## Update or remove it

```bash
claude plugin marketplace update ask-sadman
```

```bash
claude plugin update get-recommended@ask-sadman
```

```bash
claude plugin uninstall get-recommended@ask-sadman
```

## Credits and license

The code uses the [MIT license](LICENSE). The Ask Sadman name, characters and pictures are [not included in it](BRAND.md). [CREDITS.md](CREDITS.md) lists the projects that helped.

<p align="center">
  Made by <a href="https://asksadman.com"><strong>Ask Sadman</strong></a><br>
  <sub>I test AI on camera so you don't burn a weekend on it.</sub>
</p>
