#!/usr/bin/env python3
"""Guard (ticket 4684, P23): telegram_unified.py must name the Claude log directory the way Claude Code does.

Claude Code stores a project's transcripts in ~/.claude/projects/<slug>, where <slug> is the absolute project
path with every non-alphanumeric character replaced by '-', so /home/aiciv -> -home-aiciv. The LEADING dash is
part of the real directory name. A `.lstrip("-")` on the slug (the old line) made LOG_ROOT point at
~/.claude/projects/home-aiciv, a directory that never exists, so the log forwarder never sent a reply to
Telegram (alexia-jordannah: 13 sendChatAction, 0 sendMessage since 11-28).

This test extracts only the PROJECT_SLUG definition from the sibling telegram_unified.py (importing the bot would
start a singleton lock and read its config) and runs it against known project roots.
Run: python3 test_telegram_slug_keeps_leading_dash.py   (exit 0 = ok, 1 = regression)
Intended home: next to telegram_unified.py (tools/ in the fork templates, packages/telegram-integration/ in the hub)."""
import ast, os, re, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "telegram_unified.py"
CASES = {
    "/home/aiciv": "-home-aiciv",
    "/home/civ": "-home-civ",
    "/home/aiciv/my_civ.v2": "-home-aiciv-my-civ-v2",
}


def load_slug_nodes():
    tree = ast.parse(SRC.read_text(encoding="utf-8"))
    keep = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_claude_project_slug":
            keep.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PROJECT_SLUG" for t in node.targets):
            keep.append(node)
    return ast.Module(body=keep, type_ignores=[])


def main():
    bad = 0
    mod = load_slug_nodes()
    if not any(isinstance(n, ast.Assign) for n in mod.body):
        print("FAIL: no top-level PROJECT_SLUG assignment found in telegram_unified.py"); return 1
    code = compile(mod, str(SRC), "exec")
    for root, want in CASES.items():
        ns = {"re": re, "Path": Path, "PROJECT_ROOT": Path(root)}
        exec(code, ns)
        got = ns.get("PROJECT_SLUG")
        if got != want:
            print(f"FAIL: project root {root!r} -> slug {got!r}, Claude Code uses {want!r} (leading dash kept)"); bad += 1
    # By effect: a home that holds the real Claude directory must resolve to an existing LOG_ROOT.
    with tempfile.TemporaryDirectory() as home:
        real = Path(home) / ".claude" / "projects" / "-home-aiciv"
        real.mkdir(parents=True)
        ns = {"re": re, "Path": Path, "PROJECT_ROOT": Path("/home/aiciv")}
        exec(code, ns)
        log_root = Path(home) / ".claude" / "projects" / ns["PROJECT_SLUG"]
        if not log_root.is_dir():
            print(f"FAIL: LOG_ROOT {log_root} does not exist although {real} does (forwarder would never find a log)"); bad += 1
    print("ok" if not bad else f"{bad} failure(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
