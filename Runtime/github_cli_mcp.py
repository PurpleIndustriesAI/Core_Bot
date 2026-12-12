"""Owner configured stdio tools for read access through the installed GitHub CLI.

Five fixed read operations. gh_version, gh_account and gh_repositories take no
arguments. gh_read_file and gh_list_dir read only the allowlisted repositories
below, through GET requests, after the active account check. Deployment copies
Runtime/transports.py and Runtime/core_bot.py beside this file.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
# Runtime/transports.py sits beside this file in the repository and in the deployed tool folder.
sys.path.insert(0, str(HERE))

from transports import strict_json  # noqa: E402


OWNER = "PurpleIndustriesAI"

# Read scope for gh_read_file and gh_list_dir. Review every change to these six constants.
READ_REPOSITORIES = ("PurpleIndustriesAI/Bot_Mind", "PurpleIndustriesAI/Bot_Rules")
READ_EXTENSIONS = (".md", ".json", ".txt", ".yaml", ".yml")
SECRET_NAMES = ("secret", "token", "credential", "password", "key", ".env", "vault", "private")
PATH_LIMIT = 200
FILE_LIMIT = 1_048_576
PAGE_LIMIT = 32_768

LIST_LIMIT = 65_536
LIST_LINES = 200
SEGMENT = re.compile(r"[A-Za-z0-9 ._-]+\Z")
RAW_ACCEPT = "Accept: application/vnd.github.raw+json"
NOT_DIRECTORY = "not a directory"
DIRECTORY = "directory"
FILE_JQ = r'if type == "object" then "\(.type)\t\(.size)\t\(.path)" else "' + DIRECTORY + '" end'
LIST_JQ = (r'if type == "array" then .[:' + str(LIST_LINES)
           + r'][] | "\(.type)\t\(.name)" else "' + NOT_DIRECTORY + '" end')

OPERATIONS = {
    "gh_version": (
        ("--version",),
        "Read the installed GitHub CLI version. Runs gh --version.",
    ),
    "gh_account": (
        ("api", "user", "--jq", ".login"),
        "Verify the active GitHub CLI account is PurpleIndustriesAI.",
    ),
    "gh_repositories": (
        ("repo", "list", OWNER, "--limit", "10"),
        "List up to ten repositories visible to the authenticated PurpleIndustriesAI account.",
    ),
}
READ_OPERATIONS = {
    "gh_read_file": (
        "Read one text file (.md, .json, .txt, .yaml or .yml, at most 1 MB) from "
        + " or ".join(READ_REPOSITORIES) + ". The path is relative to the repository root, "
        "uses forward slashes, letters, digits, space, dot, dash and underscore, and may not "
        "name hidden or secret like files or folders. Each call returns at most 32 KB starting "
        "at the byte offset (default 0). When more remains, the text ends with a line naming "
        "the offset for the next call.",
        True,
    ),
    "gh_list_dir": (
        "List up to 200 entries (type and name) of one folder in "
        + " or ".join(READ_REPOSITORIES) + ". Leave path empty for the repository root. "
        "The same path rules as gh_read_file apply, without the extension rule.",
        False,
    ),
}
PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
LIMIT = 16_384


def read_schema(file):
    path = {"type": "string", "maxLength": PATH_LIMIT, **({"minLength": 1} if file else {"default": ""})}
    offset = {"offset": {"type": "integer", "minimum": 0, "default": 0}} if file else {}
    return {
        "type": "object",
        "properties": {"repo": {"type": "string", "enum": list(READ_REPOSITORIES)}, "path": path, **offset},
        "required": ["repo", "path"] if file else ["repo"],
        "additionalProperties": False,
    }


def check_path(value, file):
    """Return the validated repository path or raise ValueError with a short reason."""
    if not isinstance(value, str):
        raise ValueError("The path must be a string.")
    if not value:
        if file:
            raise ValueError("Give the path of a file.")
        return value
    if len(value) > PATH_LIMIT:
        raise ValueError("The path is longer than 200 characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("The path contains a control character.")
    if "\\" in value:
        raise ValueError("Use forward slashes. Backslashes are refused.")
    if value.startswith("/"):
        raise ValueError("Use a path relative to the repository root.")
    if ".." in value:
        raise ValueError("Parent folder references are refused.")
    segments = value.split("/")
    for segment in segments:
        if not segment:
            raise ValueError("Empty path segments are refused.")
        if segment.startswith("."):
            raise ValueError("Hidden files and folders are refused.")
        if not SEGMENT.fullmatch(segment):
            raise ValueError("Use only letters, digits, space, dot, dash and underscore in a path.")
        if any(name in segment.lower() for name in SECRET_NAMES):
            raise ValueError("Paths with secret like names are refused.")
    if file and not segments[-1].lower().endswith(READ_EXTENSIONS):
        raise ValueError("Only .md, .json, .txt, .yaml and .yml files can be read.")
    return value


def read_arguments(name, arguments):
    """Validate exactly the declared schema and return (repo, path, offset)."""
    file = READ_OPERATIONS[name][1]
    allowed = ("repo", "path", "offset") if file else ("repo", "path")
    required = {"repo", "path"} if file else {"repo"}
    if not isinstance(arguments, dict) or not set(arguments) <= set(allowed):
        raise ValueError(f"{name} accepts only {', '.join(allowed[:-1])} and {allowed[-1]}.")
    if not required <= set(arguments):
        raise ValueError(f"{name} requires {' and '.join(sorted(required))}.")
    repo = arguments["repo"]
    if not isinstance(repo, str) or repo not in READ_REPOSITORIES:
        raise ValueError("Choose " + " or ".join(READ_REPOSITORIES) + ".")
    offset = arguments.get("offset", 0)
    if type(offset) is not int or offset < 0:
        raise ValueError("The offset must be a whole number of bytes, 0 or more.")
    return repo, check_path(arguments.get("path", ""), file), offset


def cli_environment():
    blocked = {
        "GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN",
        "GH_CONFIG_DIR", "GH_DEBUG", "GH_FORCE_TTY", "GH_PAGER", "GH_EDITOR", "GH_BROWSER",
    }
    env = {name: value for name, value in os.environ.items() if name.upper() not in blocked}
    env.update(GH_HOST="github.com", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1", NO_COLOR="1")
    return env


def cli_output(executable, args, limit=LIMIT,
               failure="The GitHub CLI request failed. Check its existing sign in and GitHub connectivity."):
    result = subprocess.run(
        [str(executable), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, cwd=executable.parent, env=cli_environment(),
        timeout=15, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        raise RuntimeError(failure)
    if len(result.stdout) > limit:
        raise RuntimeError("The GitHub CLI result exceeded the output limit.")
    return result.stdout


def cli_run(executable, args, limit=LIMIT, **kwargs):
    return cli_output(executable, args, limit, **kwargs).decode("utf-8", errors="replace").strip()


def contents_endpoint(repo, path):
    # The path is already limited to [A-Za-z0-9 ._-/]; quoting only encodes spaces.
    return f"repos/{repo}/contents/{quote(path, safe='/')}" if path else f"repos/{repo}/contents"


def check_offset(offset, size):
    # An empty file has one empty part at offset 0.
    if offset >= size and not offset == size == 0:
        raise RuntimeError(f"The offset is beyond the end of this {size} byte file.")


def page_bounds(raw, offset):
    """Return (start, end) of at most PAGE_LIMIT bytes that split no UTF-8 character."""
    def inside(index):
        return 0 < index < len(raw) and raw[index] & 0xC0 == 0x80

    start = offset
    for _ in range(3):  # A UTF-8 character has at most three continuation bytes.
        if inside(start):
            start -= 1
    end = min(start + PAGE_LIMIT, len(raw))
    for _ in range(3):
        if inside(end):
            end -= 1
    return start, end


def read_file(executable, repo, path, offset):
    endpoint = contents_endpoint(repo, path)
    missing = f"GitHub found no readable file at that path in {repo}."
    meta = cli_run(executable, ("api", "--method", "GET", endpoint, "--jq", FILE_JQ), failure=missing)
    if meta == DIRECTORY:
        raise RuntimeError("That path is a folder. Use gh_list_dir.")
    kind, size, found = (meta.split("\t", 2) + ["", ""])[:3]
    # A resolved symbolic link or submodule reports another type or path; read only plain files.
    if kind != "file" or found != path:
        raise RuntimeError("That path is not a plain file.")
    if not re.fullmatch(r"[0-9]{1,12}", size) or int(size) > FILE_LIMIT:
        raise RuntimeError("The file is larger than the 1 MB read limit.")
    check_offset(offset, int(size))
    raw = cli_output(executable, ("api", "--method", "GET", endpoint, "-H", RAW_ACCEPT), FILE_LIMIT, failure=missing)
    check_offset(offset, len(raw))  # The file can change between the two requests.
    start, end = page_bounds(raw, offset)
    try:
        text = raw[start:end].decode("utf-8")
    except UnicodeDecodeError:
        raise RuntimeError("The file is not UTF-8 text.") from None
    if end == len(raw):
        return text
    return (f"{text}\n[Core Bot: bytes {start} to {end} of {len(raw)} shown. "
            f"Call gh_read_file again with offset {end} for the next part.]")


def list_dir(executable, repo, path):
    missing = f"GitHub found no folder at that path in {repo}."
    listing = cli_run(executable, ("api", "--method", "GET", contents_endpoint(repo, path), "--jq", LIST_JQ),
                      LIST_LIMIT, failure=missing)
    if listing == NOT_DIRECTORY:
        raise RuntimeError("That path is a file. Use gh_read_file.")
    return "\n".join(listing.splitlines()[:LIST_LINES])


def audit(operation, outcome, repo=None):
    from auth_sentinel import store

    store.audit({
        "kind": "core_bot_github_cli", "app": "Core Bot",
        "operation": operation, "outcome": outcome,
        **({"repo": repo} if repo is not None else {}),
    }, strict=True)


def call(executable, name, arguments):
    repo = path = None
    offset = 0
    if isinstance(name, str) and name in READ_OPERATIONS:
        repo, path, offset = read_arguments(name, arguments)
    elif not isinstance(name, str) or name not in OPERATIONS:
        raise ValueError("Choose a listed GitHub CLI read operation.")
    elif not isinstance(arguments, dict) or arguments:
        raise ValueError("Choose a listed GitHub CLI read operation with no arguments.")
    try:
        audit(name, "requested", repo)
    except (ImportError, OSError) as exc:
        raise RuntimeError("AuthSentinel could not record this GitHub CLI request.") from exc
    try:
        if name != "gh_version":
            login = cli_run(executable, OPERATIONS["gh_account"][0])
            if login != OWNER:
                raise RuntimeError("The active GitHub CLI account does not match PurpleIndustriesAI.")
            if name == "gh_account":
                output = login
            elif name == "gh_read_file":
                output = read_file(executable, repo, path, offset)
            elif name == "gh_list_dir":
                output = list_dir(executable, repo, path)
            else:
                # Deliver repository names without descriptions that can clip the native tool transcript.
                listing = cli_run(executable, OPERATIONS[name][0])
                output = "\n".join(line.split("\t", 1)[0] for line in listing.splitlines())
        else:
            output = cli_run(executable, OPERATIONS[name][0])
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        audit(name, "failed", repo)
        raise
    audit(name, "completed", repo)
    return output


def tool_list():
    fixed = [
        {"name": name, "description": description,
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
         "annotations": {"readOnlyHint": True, "openWorldHint": True}}
        for name, (_, description) in OPERATIONS.items()
    ]
    scoped = [
        {"name": name, "description": description, "inputSchema": read_schema(file),
         "annotations": {"readOnlyHint": True, "openWorldHint": True}}
        for name, (description, file) in READ_OPERATIONS.items()
    ]
    return fixed + scoped


def dispatch(executable, request):
    method = request.get("method")
    params = request.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Invalid parameters.")
    if method == "initialize":
        version = params.get("protocolVersion")
        return {
            "protocolVersion": version if version in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "core-bot-github-cli", "version": "1.1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tool_list()}
    if method == "tools/call":
        try:
            message = call(executable, params.get("name"), params.get("arguments", {}))
            return {"content": [{"type": "text", "text": message}]}
        except (RuntimeError, ValueError) as exc:
            message = str(exc)
        except (OSError, subprocess.TimeoutExpired):
            message = "GitHub CLI or AuthSentinel is unavailable on this Windows host."
        return {"isError": True, "content": [{"type": "text", "text": message}]}
    raise ValueError("Unsupported MCP method.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gh", required=True, type=Path)
    options = parser.parse_args()
    if not options.gh.is_absolute():
        parser.error("Use the verified absolute gh.exe installation path.")
    try:
        executable = options.gh.resolve(strict=True)
    except OSError:
        parser.error("The configured GitHub CLI executable was not found.")
    if executable.name.lower() != "gh.exe" or not executable.is_file():
        parser.error("The configured GitHub CLI executable was not found.")
    while line := sys.stdin.buffer.readline(LIMIT + 1):
        if len(line) > LIMIT or not line.endswith(b"\n"):
            raise SystemExit("Invalid MCP frame.")
        request_id = None
        try:
            request = strict_json(line)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                raise ValueError("Invalid MCP request.")
            if "id" not in request:
                continue
            request_id = request["id"]
            if type(request_id) not in (int, str):
                request_id = None
                raise ValueError("Invalid request ID.")
            reply = {"result": dispatch(executable, request)}
        except ValueError:
            reply = {"error": {"code": -32600, "message": "Invalid or unsupported MCP request."}}
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, **reply}), flush=True)


if __name__ == "__main__":
    main()
