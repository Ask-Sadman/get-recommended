---
name: answers
description: Records what Google AI, ChatGPT, Perplexity, Claude or another AI tool says about a business, then compares it later. Use to track AI mentions, AI visibility or before-and-after results.
---

# Track AI answers

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

AI answers change from one try to the next. This skill saves several answers to each question and counts them. It does not turn them into a score.

## 1. Set it up once

Make the folder `get-recommended-results/HOST/answers`, where `HOST` is the site's name, such as `example.com`. Use the Write tool to create `setup.json` there:

```json
{"names": ["Business name", "Another name it uses"], "site": "example.com", "questions": ["A question a customer would ask"]}
```

Start with 5 to 10 questions. Use words from real calls, emails, reviews and searches. Mix these types:

- Finding a choice: "Who can fix a leaking pipe in Austin today?"
- A specific need: a budget, place, time or type of customer
- Comparing choices
- Trust, price and what is included

Do not name the business in most questions. Add one control question that does name it. If that answer changes a lot, the tool itself may have changed. Report the control question separately.

Show the setup to the person before you use it. Keep the same questions between runs. If one changes, treat it as a new question.

## 2. Choose how to collect answers

**By hand, free.** The person asks each tool in a new chat, with memory and personal settings off if they can. They paste in the answer and its links. Collect at least 3 answers for each question and tool. Note the place if it matters, and keep it the same each time.

Write the answers to `new.json` in the same folder:

```json
[{"question": "The exact question", "engine": "chatgpt", "run": "before", "text": "The whole answer", "links": ["https://example.com/"], "shown": true}]
```

If no AI answer appeared, use `"text": ""` and `"shown": false`. Each answer has to come from asking again. The script refuses the same answer twice. Never write, shorten, change or fill in an answer yourself. Do not use your own answer or a normal web search in place of another tool's answer. Then run:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" answers-add "PATH/new.json" --store "PATH/answers.jsonl"
```

**Google AI Overviews and AI Mode, with SerpApi.** This optional service uses the person's own account. It needs a key in `SERPAPI_KEY` or in the file `~/.get-recommended/serpapi-key`. On a Mac or Linux computer, only the owner may read that file. The questions and the key go to SerpApi. First, find the most searches it could use:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" answers-ask "PATH/setup.json" --store "PATH/answers.jsonl" --run "before"
```

Nothing is sent by that command. Show the person the number it prints. Remind them that their SerpApi plan sets the cost. Add `--max-searches NUMBER --yes` only after they agree to that number. Use `--engines google-ai-mode` to check only AI Mode. Set the command's time limit to 10 minutes. It stops after a little over a minute and tells you how many answers are `left`. To carry on, run the same command again. It asks only for the missing answers. A search that fails can still use one of the person's searches, so if it stops with an error, run it without `--yes` and ask again before you continue.

## 3. Show the results

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" answers-show "PATH/setup.json" --store "PATH/answers.jsonl"
```

For each question and tool, give the counts, such as "named in 2 of 3 answers". **Named** means the business name was in the answer. **Cited** means the answer linked to its site. Also give how often an AI answer appeared. Read the saved answer before you say whether a mention was good or bad. A short or common name can match another business, so check those answers too.

Never combine different tools, places or question sets.

## 4. Compare later

Use a new label, such as `after`, and collect answers in the same way. Wait until the changes are live and search tools have had time to visit. No one can say exactly how long that takes.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" answers-compare "PATH/setup.json" --store "PATH/answers.jsonl" --before "before" --after "after"
```

Use the script's exact wording. `too few answers` means there is no result yet. A change in a small sample can be chance, and it does not show that a fix caused it.
