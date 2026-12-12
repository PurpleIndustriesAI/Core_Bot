"""GitHub CLI tool server: scope, validation, audit and environment. No network unless CORE_BOT_LIVE_GH=1."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import types
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "Runtime" / "github_cli_mcp.py"
sys.path.insert(0, str(SERVER.parent))
import github_cli_mcp as mcp  # noqa: E402
cli = mcp  # the original read operation tests use this name

GH = Path("C:/fake/gh.exe")
MIND, RULES = "PurpleIndustriesAI/Bot_Mind", "PurpleIndustriesAI/Bot_Rules"
CONTENT = "# Synthetic rule index\nMARKER_CONTENT_7f3a\n"
FAKE_SECRET = "test-value-not-a-token"
WRITE_FLAGS = {"-f", "-F", "--field", "--raw-field", "--input", "-X"}
FOOTER = re.compile(r"\[Core Bot: bytes (\d+) to (\d+) of (\d+) shown\. Call gh_read_file again with offset (\d+) for the next part\.\]")


class FakeGh:
    """Stands in for subprocess.run and answers like the installed GitHub CLI."""

    def __init__(self, login="PurpleIndustriesAI", meta=None, raw=CONTENT.encode(), listing="file\tREADME.md\ndir\tProcedures\n", code=0):
        self.login, self.meta, self.raw, self.listing, self.code = login, meta, raw, listing, code
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append((list(cmd[1:]), kwargs))
        args = list(cmd[1:])
        if args == ["api", "user", "--jq", ".login"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=(self.login + "\n").encode())
        if args == ["--version"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=b"gh version 2.0.0\n")
        if args[:2] == ["repo", "list"]:
            return subprocess.CompletedProcess(cmd, 0, stdout=b"PurpleIndustriesAI/Bot_Rules\tRules\tprivate\n")
        if args[-1] == mcp.FILE_JQ:
            meta = self.meta if self.meta is not None else f"file\t{len(self.raw)}\t{args[3].split('/contents/', 1)[1].replace('%20', ' ')}"
            return subprocess.CompletedProcess(cmd, self.code, stdout=(meta + "\n").encode())
        if args[-1] == mcp.LIST_JQ:
            return subprocess.CompletedProcess(cmd, self.code, stdout=self.listing.encode())
        if args[-2:] == ["-H", mcp.RAW_ACCEPT]:
            return subprocess.CompletedProcess(cmd, self.code, stdout=self.raw)
        raise AssertionError(f"unexpected gh call {args}")

    def scoped(self):
        return [args for args, _ in self.calls if args[:1] == ["api"] and args[1:2] != ["user"]]


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        store = types.SimpleNamespace(audit=lambda event, strict: self.events.append((dict(event), strict)))
        modules = patch.dict(sys.modules, {"auth_sentinel": types.SimpleNamespace(store=store)})
        modules.start()
        self.addCleanup(modules.stop)

    def run_tool(self, name, arguments, gh=None):
        gh = gh or FakeGh()
        self.events.clear()
        with patch.object(mcp.subprocess, "run", gh):
            result = mcp.dispatch(GH, {"method": "tools/call", "params": {"name": name, "arguments": arguments}})
        return result, gh

    def assert_refused(self, result, gh, *, audited=False):
        self.assertTrue(result.get("isError"))
        text = result["content"][0]["text"]
        self.assertLess(len(text), 200)
        self.assertNotIn("Traceback", text)
        if not audited:
            self.assertEqual(gh.calls, [])
            self.assertEqual(self.events, [])
        return text

    def test_tools_list_schemas(self):
        tools = mcp.dispatch(GH, {"method": "tools/list"})["tools"]
        self.assertEqual([t["name"] for t in tools], ["gh_version", "gh_account", "gh_repositories", "gh_read_file", "gh_list_dir"])
        for tool in tools:
            self.assertEqual(tool["annotations"], {"readOnlyHint": True, "openWorldHint": True})
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
        for tool in tools[:3]:
            self.assertEqual(tool["inputSchema"], {"type": "object", "properties": {}, "additionalProperties": False})
        read, listing = tools[3]["inputSchema"], tools[4]["inputSchema"]
        for schema in (read, listing):
            self.assertEqual(schema["properties"]["repo"], {"type": "string", "enum": [MIND, RULES]})
            self.assertEqual(schema["properties"]["path"]["maxLength"], 200)
        self.assertEqual(read["required"], ["repo", "path"])
        self.assertEqual(read["properties"]["offset"], {"type": "integer", "minimum": 0, "default": 0})
        self.assertIn("offset", tools[3]["description"])
        self.assertEqual(listing["required"], ["repo"])
        self.assertEqual(set(listing["properties"]), {"repo", "path"})
        self.assertEqual(listing["properties"]["path"]["default"], "")

    def test_allowlist_is_exact(self):
        self.assertEqual(mcp.READ_REPOSITORIES, (MIND, RULES))
        for repo in ("PurpleIndustriesAI/Other", "purpleindustriesai/bot_rules", "OtherAccount/Bot_Rules", RULES + "/x", "", None, [RULES]):
            with self.subTest(repo=repo):
                self.assert_refused(*self.run_tool("gh_read_file", {"repo": repo, "path": "README.md"}))
                self.assert_refused(*self.run_tool("gh_list_dir", {"repo": repo}))

    def test_path_validation_table(self):
        refused = {
            "../README.md": "Parent", "Procedures/../README.md": "Parent", "a..b.md": "Parent",
            "/README.md": "relative", "Procedures\\Rule.md": "Backslash", "C:\\Rules\\x.md": "Backslash",
            ".github/README.md": "Hidden", "Procedures/.draft.md": "Hidden", ".env": "Hidden", "./README.md": "Hidden",
            "secrets.md": "secret", "Token_Budget.md": "secret", "my_credentials.json": "secret", "password.txt": "secret",
            "API_Key.md": "secret", "Vault/Notes.md": "secret", "Private/Notes.md": "secret", "prod.env.txt": "secret",
            "run.py": "Only", "README": "Only", "TABLE_OF_CONTENTS.html": "Only", "notes.md.exe": "Only",
            "a" * 198 + ".md": "longer", "Rule\x00.md": "control", "Rule\n.md": "control", "Rule\x7f.md": "control",
            "Procedures//Rule.md": "Empty", "Procedures/": "Empty", "": "Give",
            "README.md?ref=other": "letters", "README.md#x": "letters", "%2e%2e/x.md": "letters",
            "{owner}.md": "letters", "R\u00e9gles.md": "letters", "a:b.md": "letters", 7: "string",
        }
        for path, reason in refused.items():
            with self.subTest(path=path):
                text = self.assert_refused(*self.run_tool("gh_read_file", {"repo": RULES, "path": path}))
                self.assertIn(reason, text)
        for path in ("README.md", "_Index/Home.md", "Procedures/Some Rule.MD", "a" * 197 + ".md", "x.json", "x.txt", "x.yaml", "x.yml"):
            with self.subTest(path=path):
                result, _ = self.run_tool("gh_read_file", {"repo": MIND, "path": path})
                self.assertNotIn("isError", result)

    def test_list_dir_path_rules_skip_extension_only(self):
        for path in ("", "Procedures", "_Index", "Rulebook_Draft/Sub Folder"):
            with self.subTest(path=path):
                self.assertNotIn("isError", self.run_tool("gh_list_dir", {"repo": RULES, "path": path})[0])
        for path in ("Vault", ".obsidian", "../x", "/Procedures", "Procedures/", "a\\b"):
            with self.subTest(path=path):
                self.assert_refused(*self.run_tool("gh_list_dir", {"repo": RULES, "path": path}))

    def test_unknown_or_missing_arguments_refused(self):
        cases = [
            ("gh_read_file", {"repo": RULES, "path": "README.md", "ref": "main"}),
            ("gh_read_file", {"repo": RULES}), ("gh_read_file", {"path": "README.md"}),
            ("gh_read_file", ["README.md"]), ("gh_list_dir", {"repo": RULES, "recursive": True}),
            ("gh_list_dir", {}), ("gh_account", {"repo": RULES}), ("gh_version", {"x": 1}),
            ("gh_repositories", []), ("gh_write_file", {}), (["gh_account"], {}),
            ("gh_list_dir", {"repo": RULES, "offset": 0}),
        ]
        for name, arguments in cases:
            with self.subTest(name=name, arguments=arguments):
                self.assert_refused(*self.run_tool(name, arguments))
        for offset in ("1", 1.5, 1.0, True, False, -1, None, [0], {"n": 1}):
            with self.subTest(offset=offset):
                text = self.assert_refused(*self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md", "offset": offset}))
                self.assertIn("offset", text)

    def test_read_file_success_is_read_only_and_audit_has_no_content(self):
        result, gh = self.run_tool("gh_read_file", {"repo": MIND, "path": "Procedures/Some Rule.md"})
        self.assertEqual(result, {"content": [{"type": "text", "text": CONTENT}]})
        self.assertEqual(gh.calls[0][0], ["api", "user", "--jq", ".login"])
        endpoint = "repos/PurpleIndustriesAI/Bot_Mind/contents/Procedures/Some%20Rule.md"
        self.assertEqual(gh.scoped(), [
            ["api", "--method", "GET", endpoint, "--jq", mcp.FILE_JQ],
            ["api", "--method", "GET", endpoint, "-H", "Accept: application/vnd.github.raw+json"],
        ])
        for args in gh.scoped():
            self.assertFalse(WRITE_FLAGS & set(args))
        self.assertEqual([e["outcome"] for e, _ in self.events], ["requested", "completed"])
        for event, strict in self.events:
            self.assertTrue(strict)
            self.assertEqual(set(event), {"kind", "app", "operation", "outcome", "repo"})
            self.assertEqual((event["operation"], event["repo"]), ("gh_read_file", MIND))
            self.assertNotIn("MARKER_CONTENT", json.dumps(event))
            self.assertNotIn("Some Rule", json.dumps(event))

    def test_account_mismatch_refused_before_any_read(self):
        result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md"}, FakeGh(login="OtherAccount"))
        self.assertIn("does not match PurpleIndustriesAI", self.assert_refused(result, gh, audited=True))
        self.assertEqual(gh.scoped(), [])
        self.assertEqual([(e["outcome"], e["repo"]) for e, _ in self.events], [("requested", RULES), ("failed", RULES)])
        result, gh = self.run_tool("gh_list_dir", {"repo": RULES}, FakeGh(login=""))
        self.assert_refused(result, gh, audited=True)
        self.assertEqual(gh.scoped(), [])

    def read_page(self, gh, offset):
        result, _ = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md", "offset": offset}, gh)
        self.assertNotIn("isError", result, result["content"][0]["text"])
        text = result["content"][0]["text"]
        body, _, last = text.rpartition("\n")
        match = FOOTER.fullmatch(last)
        if not match:
            return text, None
        start, end, total, following = map(int, match.groups())
        self.assertEqual((end, len(body.encode())), (following, end - start))
        self.assertLessEqual(end - start, 32_768)
        return body, (start, end, total)

    def test_paging_chains_offsets_across_a_100_kb_file(self):
        lines = (f"rule {i:05d} é \U0001F600 ü\n".encode() for i in range(10_000))
        raw = b"".join(lines)[:100_000]
        raw = raw[:len(raw.decode("utf-8", errors="ignore").encode())]  # end on a whole character
        gh, offset, parts, spans = FakeGh(raw=raw), 0, [], []
        while True:
            body, span = self.read_page(gh, offset)
            parts.append(body)
            self.assertEqual(set(self.events[0][0]), {"kind", "app", "operation", "outcome", "repo"})
            if span is None:
                break
            self.assertEqual((span[0], span[2]), (offset, len(raw)))
            spans.append(span)
            offset = span[1]
        self.assertEqual("".join(parts).encode(), raw)
        self.assertEqual(len(parts), 4)  # 100 KB needs four parts of at most 32 KB
        self.assertEqual(sum(1 for args in gh.scoped() if args[-2:] == ["-H", mcp.RAW_ACCEPT]), len(parts))
        first = self.read_page(FakeGh(raw=b"y" * 100_000), 0)
        self.assertEqual(first[1], (0, 32_768, 100_000))

    def test_paging_never_splits_a_multibyte_character(self):
        two = b"a" * 32_767 + "é".encode() + b"tail"
        self.assertEqual(self.read_page(FakeGh(raw=two), 0), ("a" * 32_767, (0, 32_767, len(two))))
        self.assertEqual(self.read_page(FakeGh(raw=two), 32_767), ("étail", None))
        four = b"a" * 32_766 + "\U0001F600".encode() + b"z"
        self.assertEqual(self.read_page(FakeGh(raw=four), 0), ("a" * 32_766, (0, 32_766, len(four))))
        self.assertEqual(self.read_page(FakeGh(raw=four), 32_766), ("\U0001F600z", None))
        inside = b"a" * 32_767 + "é".encode() + b"b" * 40_000
        body, span = self.read_page(FakeGh(raw=inside), 32_768)  # an offset inside the character moves back to its start
        self.assertEqual((body[0], span), ("é", (32_767, 65_535, len(inside))))

    def test_offset_beyond_size_refused(self):
        for gh, offset in ((FakeGh(raw=b"x" * 100), 100), (FakeGh(raw=b"x" * 100), 10**9), (FakeGh(raw=b""), 1)):
            with self.subTest(size=len(gh.raw), offset=offset):
                result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md", "offset": offset}, gh)
                self.assertIn("beyond the end", self.assert_refused(result, gh, audited=True))
                self.assertEqual(len(gh.scoped()), 1)
        shrunk = FakeGh(meta="file\t1000\tREADME.md", raw=b"x" * 10)
        result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md", "offset": 500}, shrunk)
        self.assertIn("beyond the end", self.assert_refused(result, gh, audited=True))
        self.assertEqual(self.read_page(FakeGh(raw=b""), 0), ("", None))

    def test_one_megabyte_file_limit(self):
        big = FakeGh(meta="file\t1048577\tREADME.md")
        result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md"}, big)
        self.assertIn("1 MB", self.assert_refused(result, gh, audited=True))
        self.assertEqual(len(gh.scoped()), 1)
        raced = FakeGh(meta="file\t100\tREADME.md", raw=b"x" * 1_048_577)
        result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md"}, raced)
        self.assertNotIn("xxxx", self.assert_refused(result, gh, audited=True))
        self.assertEqual(self.events[-1][0]["outcome"], "failed")
        result, _ = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md"}, FakeGh(raw=b"y" * 1_048_576))
        self.assertEqual(result["content"][0]["text"], "y" * 32_768 + "\n[Core Bot: bytes 0 to 32768 of 1048576 shown. "
                         "Call gh_read_file again with offset 32768 for the next part.]")

    def test_read_file_refuses_folders_links_and_binary(self):
        for gh, reason in (
            (FakeGh(meta="directory"), "gh_list_dir"), (FakeGh(meta="symlink\t9\tREADME.md"), "plain file"),
            (FakeGh(meta="submodule\t0\tREADME.md"), "plain file"), (FakeGh(meta="file\t9\t.secret/key.md"), "plain file"),
            (FakeGh(meta="file\tlots\tREADME.md"), "1 MB"), (FakeGh(raw=b"\xff\xfe\x00bin"), "UTF-8"),
            (FakeGh(code=1), "found no readable file"),
        ):
            with self.subTest(reason=reason, meta=gh.meta):
                result, gh = self.run_tool("gh_read_file", {"repo": RULES, "path": "README.md"}, gh)
                self.assertIn(reason, self.assert_refused(result, gh, audited=True))

    def test_list_dir_root_truncates_and_refuses_files(self):
        listing = "".join(f"file\tRule_{i}.md\n" for i in range(250))
        result, gh = self.run_tool("gh_list_dir", {"repo": RULES}, FakeGh(listing=listing))
        lines = result["content"][0]["text"].splitlines()
        self.assertEqual((len(lines), lines[0]), (200, "file\tRule_0.md"))
        self.assertEqual(gh.scoped(), [["api", "--method", "GET", "repos/PurpleIndustriesAI/Bot_Rules/contents", "--jq", mcp.LIST_JQ]])
        self.assertIn(".[:200][]", mcp.LIST_JQ)
        result, gh = self.run_tool("gh_list_dir", {"repo": RULES, "path": "README.md"}, FakeGh(listing="not a directory\n"))
        self.assertIn("gh_read_file", self.assert_refused(result, gh, audited=True))

    def test_existing_operations_unchanged(self):
        expected = {
            "gh_version": ("gh version 2.0.0", [["--version"]]),
            "gh_account": ("PurpleIndustriesAI", [["api", "user", "--jq", ".login"]]),
            "gh_repositories": ("PurpleIndustriesAI/Bot_Rules", [["api", "user", "--jq", ".login"], ["repo", "list", "PurpleIndustriesAI", "--limit", "10"]]),
        }
        for name, (text, calls) in expected.items():
            with self.subTest(name=name):
                result, gh = self.run_tool(name, {})
                self.assertEqual((result, [args for args, _ in gh.calls]), ({"content": [{"type": "text", "text": text}]}, calls))
                self.assertEqual(self.events, [
                    ({"kind": "core_bot_github_cli", "app": "Core Bot", "operation": name, "outcome": outcome}, True)
                    for outcome in ("requested", "completed")
                ])

    def test_environment_strips_tokens_and_hides_console(self):
        secrets = {name: FAKE_SECRET for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_CONFIG_DIR")}
        with patch.dict(os.environ, secrets):
            _, gh = self.run_tool("gh_list_dir", {"repo": MIND})
        for _, kwargs in gh.calls:
            env = kwargs["env"]
            self.assertFalse(set(secrets) & {name.upper() for name in env})
            self.assertNotIn(FAKE_SECRET, env.values())
            self.assertEqual((env["GH_HOST"], env["GH_PROMPT_DISABLED"]), ("github.com", "1"))
            self.assertEqual((kwargs["stdin"], kwargs["stderr"]), (subprocess.DEVNULL, subprocess.DEVNULL))
            self.assertEqual(kwargs["creationflags"], getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_failures_return_short_errors_without_traces(self):
        for error in (OSError("boom"), subprocess.TimeoutExpired("gh", 15)):
            with self.subTest(error=type(error).__name__), patch.object(mcp.subprocess, "run", side_effect=error):
                result = mcp.dispatch(GH, {"method": "tools/call", "params": {"name": "gh_read_file", "arguments": {"repo": RULES, "path": "README.md"}}})
                self.assertEqual(result["content"][0]["text"], "GitHub CLI or AuthSentinel is unavailable on this Windows host.")
        with patch.dict(sys.modules, {"auth_sentinel": None}):
            result, gh = self.run_tool("gh_list_dir", {"repo": RULES})
        self.assertIn("AuthSentinel could not record", self.assert_refused(result, gh, audited=True))
        self.assertEqual(gh.calls, [])


@unittest.skipUnless(os.environ.get("CORE_BOT_LIVE_GH") == "1", "set CORE_BOT_LIVE_GH=1 for the live GitHub read")
class LiveSmokeTest(unittest.TestCase):
    def test_list_bot_rules_root(self):
        frames = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "gh_list_dir", "arguments": {"repo": RULES}}},
        ]
        gh = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "GitHub CLI" / "gh.exe"
        process = subprocess.run(
            [sys.executable, str(SERVER), "--gh", str(gh)], input="".join(json.dumps(f) + "\n" for f in frames).encode(),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90, check=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        replies = [json.loads(line) for line in process.stdout.decode().splitlines()]
        self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "core-bot-github-cli")
        result = replies[1]["result"]
        self.assertNotIn("isError", result, result["content"][0]["text"])
        self.assertIn("file\tREADME.md", result["content"][0]["text"].splitlines())


class OriginalReadOperationTests(unittest.TestCase):
    def setUp(self):
        self.exe = Path("gh.exe")

    def test_tools_list_has_only_the_documented_read_operations(self):
        result = mcp.dispatch(self.exe, {"method": "tools/list"})
        self.assertEqual({item["name"] for item in result["tools"]}, set(mcp.OPERATIONS) | set(mcp.READ_OPERATIONS))
        for tool in result["tools"]:
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])

    def test_rejects_injected_arguments_without_a_process_or_audit_claim(self):
        with patch.object(cli, "cli_run") as run, patch.object(cli, "audit") as audit:
            result = mcp.dispatch(self.exe, {
                "method": "tools/call", "params": {"name": "gh_repositories", "arguments": {"owner": "other"}},
            })
        self.assertTrue(result["isError"])
        run.assert_not_called()
        audit.assert_not_called()

    def test_authorized_repo_list_verifies_account_and_audits_outcome(self):
        with (
            patch.object(cli, "cli_run", side_effect=[mcp.OWNER, "fixture/repo\tA description\tprivate"]) as run,
            patch.object(cli, "audit") as audit,
        ):
            self.assertEqual(mcp.call(self.exe, "gh_repositories", {}), "fixture/repo")
        self.assertEqual(run.call_args_list, [
            call(self.exe, ("api", "user", "--jq", ".login")),
            call(self.exe, ("repo", "list", mcp.OWNER, "--limit", "10")),
        ])
        self.assertEqual(audit.call_args_list, [call("gh_repositories", "requested", None), call("gh_repositories", "completed", None)])

    def test_refuses_wrong_account_without_listing_repositories(self):
        with patch.object(cli, "cli_run", return_value="other") as run, patch.object(cli, "audit") as audit:
            with self.assertRaisesRegex(RuntimeError, "account does not match"):
                mcp.call(self.exe, "gh_repositories", {})
        run.assert_called_once_with(self.exe, ("api", "user", "--jq", ".login"))
        audit.assert_called_with("gh_repositories", "failed", None)

    def test_fails_before_running_when_authsentinel_cannot_record(self):
        with patch.object(cli, "audit", side_effect=OSError), patch.object(cli, "cli_run") as run:
            with self.assertRaisesRegex(RuntimeError, "AuthSentinel"):
                mcp.call(self.exe, "gh_version", {})
        run.assert_not_called()

    def test_environment_reuses_saved_credentials_and_stays_noninteractive(self):
        overrides = {"GH_TOKEN": "ambient", "GITHUB_TOKEN": "ambient", "GH_CONFIG_DIR": "elsewhere", "GH_HOST": "other"}
        with patch.dict(os.environ, overrides):
            env = mcp.cli_environment()
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR"):
            self.assertNotIn(name, env)
        self.assertEqual(env["GH_HOST"], "github.com")
        self.assertEqual(env["GH_PROMPT_DISABLED"], "1")

if __name__ == "__main__":
    unittest.main()
