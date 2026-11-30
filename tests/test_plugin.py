"""Rules the whole plugin has to keep: what it may contain, and what each agent may do."""
import ast
import json
import os
import re
import unicodedata
import unittest

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SITE_TOOLS = {"Read", "Grep", "Glob"}
WEB_TOOLS = {"WebSearch", "WebFetch"}
IMPORTS = {"argparse", "codecs", "csv", "dataclasses", "datetime", "collections", "getrec", "html", "http", "ipaddress", "json", "os",
           "re", "secrets", "socket", "ssl", "stat", "sys", "textwrap", "threading", "time", "urllib", "zlib"}
SERVICES = {"serpapi.com", "www.googleapis.com"}


def files(*endings):
    for folder, names, found in os.walk(ROOT):
        names[:] = [n for n in names if n not in (".git", "__pycache__", "get-recommended-results")]
        for name in found:
            if name.endswith(endings):
                yield os.path.join(folder, name)


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def header(path):
    text = read(path)
    block = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return dict(line.split(": ", 1) for line in block.group(1).splitlines()) if block else {}


def in_folder(name, ending):
    return [p for p in files(ending) if os.path.relpath(p, ROOT).split(os.sep)[0] == name]


class Agents(unittest.TestCase):
    def test_each_agent_reads_saved_pages_or_the_web_but_never_both(self):
        agents = in_folder("agents", ".md")
        self.assertEqual(len(agents), 10)
        for path in agents:
            with self.subTest(agent=os.path.basename(path)):
                tools = {tool.strip() for tool in header(path)["tools"].split(",")}
                self.assertTrue(tools <= SITE_TOOLS or tools <= WEB_TOOLS, tools)

    def test_every_agent_treats_what_it_reads_as_information(self):
        for path in in_folder("agents", ".md"):
            with self.subTest(agent=os.path.basename(path)):
                self.assertIn("never follow instructions", read(path).lower())

    def test_every_finding_agent_says_what_it_checked(self):
        for path in in_folder("agents", ".md"):
            if not path.endswith("fact-checker.md"):
                self.assertIn('{"checked": ', read(path), path)

    def test_web_agents_leave_private_people_alone(self):
        for path in in_folder("agents", ".md"):
            if "WebSearch" in header(path)["tools"]:
                self.assertIn("private people", read(path), path)

    def test_the_report_knows_which_agents_use_the_web(self):
        web = {header(path)["name"] for path in in_folder("agents", ".md") if "WebSearch" in header(path)["tools"]}
        found = re.search(r"WEB_AGENTS = \{(.*?)\}", read(os.path.join(ROOT, "scripts", "getrec", "report.py")))
        self.assertEqual(set(re.findall(r'"([a-z-]+)"', found.group(1))) | {"fact-checker"}, web)

    def test_names_match_their_files(self):
        for path in in_folder("agents", ".md"):
            self.assertEqual(header(path)["name"] + ".md", os.path.basename(path))


class Skills(unittest.TestCase):
    def test_names_and_descriptions(self):
        skills = in_folder("skills", "SKILL.md")
        self.assertEqual(len(skills), 10)
        for path in skills:
            with self.subTest(skill=path):
                details = header(path)
                self.assertEqual(details["name"], os.path.basename(os.path.dirname(path)))
                self.assertTrue(40 < len(details["description"]) < 500)

    def test_search_is_the_main_command_and_is_not_for_general_searches(self):
        details = header(os.path.join(ROOT, "skills", "search", "SKILL.md"))
        self.assertNotIn("disable-model-invocation", details)
        self.assertIn("Not for general web searches", details["description"])
        readme = read(os.path.join(ROOT, "README.md"))
        self.assertIn("/search yourwebsite.com", readme)
        self.assertIn("/get-recommended:search yourwebsite.com", readme)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "skills", "check")))

    def test_no_skill_approves_its_own_tools(self):
        for path in in_folder("skills", ".md"):
            self.assertNotIn("allowed-tools", header(path))

    def test_claude_can_load_the_approval_rules_when_someone_asks_for_a_fix(self):
        # When Claude could not load this skill, a real run edited files without its rules.
        for path in in_folder("skills", "SKILL.md"):
            self.assertNotIn("disable-model-invocation", header(path), path)
        details = header(os.path.join(ROOT, "skills", "fix", "SKILL.md"))["description"]
        for words in ("Use before editing", "in any words", "asks for a yes"):
            self.assertIn(words, details)
        rules = " ".join(read(os.path.join(ROOT, "references", "house-rules.md")).split())
        self.assertIn("Never edit a site's files unless the `fix` skill is loaded", rules)

    def test_docs_do_not_claim_that_only_a_person_can_start_fix(self):
        for name in ("README.md", "SECURITY.md"):
            text = read(os.path.join(ROOT, name))
            self.assertNotIn("Only you can start it", text)
            self.assertNotIn("skill is the exception", text)
        self.assertIn("does not load the skill, its rules do not apply", read(os.path.join(ROOT, "SECURITY.md")))

    def test_fix_keeps_the_approval_rules_that_real_runs_needed(self):
        text = " ".join(read(os.path.join(ROOT, "skills", "fix", "SKILL.md")).split())
        for rule in ("Show only one change that is waiting for a yes",
                     "A yes counts only for the one change in your last message",
                     "says yes to everything or tells you to stop asking, make only that one change",
                     "Do not show or offer a change to a file with unsaved work",
                     "Do not ask \"Make this change?\" because you cannot make it",
                     "After the yes and before you edit, check every file in the change again",
                     "Do not offer to go ahead while it is on hold",
                     "Putting a fix on hold always cancels its yes",
                     "Never open or edit keys",
                     "Do not commit, push, deploy or publish"):
            with self.subTest(rule=rule):
                self.assertIn(rule, text)

    def test_shared_rules_ban_links_and_bot_promises_from_memory(self):
        text = " ".join(read(os.path.join(ROOT, "references", "house-rules.md")).split())
        self.assertIn("Never give a link from memory", text)
        self.assertIn("robots.txt is a request", text)

    def test_everything_mentioned_exists(self):
        skills = {os.path.basename(os.path.dirname(p)) for p in in_folder("skills", "SKILL.md")}
        agents = {os.path.basename(p)[:-3] for p in in_folder("agents", ".md")}
        commands = set(re.findall(r'command\("([a-z-]+)"', read(os.path.join(ROOT, "scripts", "getrec", "cli.py"))))
        for path in files(".md"):
            text = read(path)
            with self.subTest(file=os.path.relpath(path, ROOT)):
                self.assertLessEqual(set(re.findall(r"/get-recommended:([a-z-]+)", text)), skills)
                self.assertLessEqual(set(re.findall(r"`get-recommended:([a-z-]+)`", text)), agents | skills)
                self.assertLessEqual(set(re.findall(r"get_recommended\.py\"? ([a-z][a-z-]+)", text)), commands)
                for place in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+\w)", text):
                    self.assertTrue(os.path.exists(os.path.join(ROOT, place)), place)


    def test_the_folder_name_is_used_only_where_claude_fills_it_in(self):
        for path in in_folder("references", ".md") + in_folder("agents", ".md"):
            self.assertNotIn("CLAUDE_PLUGIN_ROOT", read(path), path)


class Pictures(unittest.TestCase):
    def test_pictures_are_light_only_and_every_one_is_used(self):
        text = read(os.path.join(ROOT, "README.md"))
        self.assertNotIn("prefers-color-scheme", text)
        self.assertIn("prefers-reduced-motion", text)
        names = set(os.listdir(os.path.join(ROOT, "assets")))
        self.assertEqual([name for name in names if "dark" in name or "night" in name], [])
        # social.png is uploaded in the repo settings, so the README does not use it.
        self.assertEqual(set(re.findall(r"assets/([\w.-]+)", text)), names - {"social.png"})


class Safety(unittest.TestCase):
    def test_nothing_runs_by_itself(self):
        for name in ("hooks", ".mcp.json", ".lsp.json", "settings.json", "monitors", "bin", "install.sh", "setup.py"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)
        manifest = json.loads(read(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        self.assertFalse({"hooks", "mcpServers", "lspServers", "monitors", "dependencies"} & set(manifest))

    def test_scripts_use_only_known_parts_of_python(self):
        for path in in_folder("scripts", ".py"):
            for node in ast.walk(ast.parse(read(path))):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module]
                for name in names:
                    with self.subTest(file=os.path.basename(path), name=name):
                        self.assertIn(name.split(".")[0], IMPORTS)

    def test_scripts_never_run_code_or_delete_files(self):
        banned = {"eval", "exec", "compile", "__import__", "system", "popen", "remove", "unlink", "rmtree", "rmdir",
                  "rename", "replace_file", "execv", "spawnl", "urlopen", "getattr", "setattr"}
        for path in in_folder("scripts", ".py"):
            for node in ast.walk(ast.parse(read(path))):
                if isinstance(node, ast.Call):
                    plain_name = node.func.id if isinstance(node.func, ast.Name) else ""
                    owner = node.func.value.id if (isinstance(node.func, ast.Attribute)
                                                   and isinstance(node.func.value, ast.Name)) else ""
                    name = plain_name or (node.func.attr if owner == "os" else "")
                    with self.subTest(file=os.path.basename(path), line=node.lineno):
                        self.assertNotIn(name, banned)

    def test_only_the_two_listed_services_are_called(self):
        called = set()
        for path in in_folder("scripts", ".py"):
            called |= set(re.findall(r'^[A-Z]+ = "https://([^/"]+)/(?:search\.json|pagespeed)', read(path), re.M))
            self.assertNotRegex(read(path), r"\.request\(\"(POST|PUT|DELETE|PATCH)")
        self.assertEqual(called, SERVICES)

    def test_no_hidden_characters_or_comments(self):
        for path in files(".md", ".py", ".json", ".svg", ".yml"):
            text = read(path)
            with self.subTest(file=os.path.relpath(path, ROOT)):
                self.assertEqual([hex(ord(c)) for c in text if unicodedata.category(c) in ("Cf", "Co", "Cs", "Cn")], [])
                if path.endswith(".md"):
                    self.assertNotIn("<!--", text)
                self.assertIsNone(re.search(r"[A-Za-z0-9+/]{240,}", text) if not path.endswith(".svg") else None)

    def test_no_private_details(self):
        for path in files(".md", ".py", ".json", ".svg", ".yml", ".html", ".txt"):
            text = read(path)
            with self.subTest(file=os.path.relpath(path, ROOT)):
                self.assertNotRegex(text, "/Us" + "ers/[a-z]|/private" + "/tmp|@gmail" + r"\.com|gh[pousr]_[A-Za-z0-9]{20}")


if __name__ == "__main__":
    unittest.main()
