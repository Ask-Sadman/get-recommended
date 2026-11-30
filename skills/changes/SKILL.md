---
name: changes
description: Compares two saved site checks to find what changed. Use after a redesign, move or update, or when search traffic drops.
---

# Find what changed

Read `${CLAUDE_PLUGIN_ROOT}/references/house-rules.md` first and follow it.

You need two results folders made by `/get-recommended:search` for the same site, with the older one first. If there is only one, offer to run a new check. You cannot rebuild how the site looked before.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/get_recommended.py" compare "OLDER-FOLDER" "NEWER-FOLDER"
```

1. Start with `warning` items. These include new blocks, noindex or snippet rules, changed canonical links and pages that stopped working.
2. For each, show the page, what it was, what it is now and whether that looks planned. Ask if you cannot tell.
3. For `check` items, help the person decide whether the change was planned.
4. `not read this time` does not mean the page was deleted. Each check reads a limited number of pages. Open the page before you say more.
5. A status change can be temporary. Run the check again before you call the page broken.

If traffic dropped, put the date of each change next to the date of the drop. Two things happening together does not prove that one caused the other. Use Search Console to check, and look at Google's [Search Status Dashboard](https://status.search.google.com/summary) for updates on those dates.
