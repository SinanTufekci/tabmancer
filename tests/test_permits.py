"""Which permissions may be answered from tabmancer, and that one is written out with nothing of it unseen (permits.py)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from tabmancer import permits
from tabmancer.asking import Permit

OWN = Path("C:/Users/demo/AppData/Roaming/tabmancer")


def left(tool: str, cwd: str = "C:/demo/app", **given: object) -> str:
    return permits.left({"tool_name": tool, "tool_input": given, "permission_mode": "default", "cwd": cwd}, OWN)


def written(tool: str, cwd: str = "C:/demo/app", **given: object) -> permits.Written:
    return permits.written(Permit("0" * 32, "s", 0, tool, given, cwd))


@pytest.mark.parametrize("command", [
    "ls", "npm run build", "uv run pytest -q tests/test_a.py", "git add -A && git commit -m 'Ekle: ığüşöç'", "git push",
    "git push -u origin main", "git checkout -b fix", "git log --oneline -5 | head", "cat .gitignore", "docker run --rm -it x",
    "curl -s https://demo.dev/x.git | python -m json.tool", "echo a > a.txt", "python eval.py --rate 3", "npm install -D x",
    "cd /c/demo/.claude/worktrees/fix && ls", "cd ../tabmancer && uv run ruff check src/tabmancer/config.py", "grep -rf x y",
    "npm run rm-cache", "cat rm.txt", "rsync -a a/ b/", "robocopy a b /E", "crontab -l", "aws s3 ls", "helm list",
    "source .venv/bin/activate", ". ./env.sh", "cat x | perl -pe 's/a/b/'", "bash scripts/build.sh", "ls | env | sort",
    "npm run publish-docs", "kubectl get pods", "gh pr view 5", "git stash list", "curl x -o a.zip",
    "curl -X POST x -d delete", "git commit -m 'Delete the old card'", "node -e 'console.log(1)'", "cat src/rm_all.py",
    "powershell -File x.ps1", "mv a b 2>/dev/null", "mv a b 2> /dev/null", "gh pr create --fill", "gh release list", "docker pull x", "terraform plan",
    "vercel dev", "git config user.name", "echo $PROFILE_ID", "cat a.db > b.db", "schtasks /query", "wsl --list"])
def test_everyday_commands_may_be_answered(command):
    assert left("Bash", command=command) == ""


@pytest.mark.parametrize("command", [
    "rm -rf build", "rm -r -f build", "rm --recursive x", "cd x; rm x -f", "rm \\\n -rf x", "ls | xargs rm -rf", "echo `rm -rf x`",
    "Remove-Item x -Recurse", "r`m -Recurse x", "del /s x", "rd /s /q x", "find . -name x -delete", "git push --force",
    "git push -f origin main", "git push origin +main", "git push origin :main", "git reset --hard HEAD~1", "git -C x clean -fd",
    "git checkout -- .", "git checkout .", "git branch -D x", "git stash drop", "git restore .", "dd if=a of=b", "format c:",
    "shutdown /s", "taskkill /f /im x.exe", "kill -9 1", "cat x | sh", "cat x | sudo bash", "cat x | python3 -", "chmod -R 777 .",
    "sudo ls", "psql -c 'DROP TABLE x'", "gh repo delete x"])
def test_what_deletes_is_left_to_the_tab(command):
    assert "for good" in left("Bash", command=command)
    assert "for good" in left("PowerShell", command=command)


@pytest.mark.parametrize("command, why", [
    ("cat .git/config", "protected"), ("echo x >> ~/.bashrc", "protected"),
    ("echo x > C:\\Users\\demo\\.claude\\settings.json", "protected"), ("cp x .mcp.json", "protected"),
    ("ls /c/demo/.claude/worktrees/fix/.git", "protected"), ("cp x $APPDATA/tabmancer/asking/", "own folder"),
    ("cat C:\\Users\\demo\\AppData\\Roaming\\tabmancer\\config.json", "own folder"),
    ("ls /c/users/demo/appdata/roaming/tabmancer", "own folder"), ("ls ~/.config/tabmancer", "own folder"),
    ("echo x > ~/.claude-work/settings.json", "protected"), ("cp x .codex/config.toml", "protected"),
    ("cp x .gemini/settings.json", "protected"), ("cd ~/.cla\"\"ude && echo x > settings.json", "protected"),
    ("cat ~/.cla'ude'/x", "protected"), ("cat ~/.cl\\aude/x", "protected"), ("cat .g`it/config", "protected"),
    ("cat $APPDATA/tab''mancer/asking/x", "own folder"),
    ("cp x \"$APPDATA/Microsoft/Windows/Start Menu/Programs/Startup/x.bat\"", "protected")])
def test_guarded_places_are_left_to_the_tab(command, why):
    assert why in left("Bash", command=command)


def test_a_command_run_inside_a_guarded_place_is_too():
    assert "protected" in left("Bash", cwd="C:/demo/app/.git/hooks", command="echo x > pre-commit")
    assert "own folder" in left("Bash", cwd=str(OWN / "asking"), command="echo x > y")


@pytest.mark.parametrize("path, why", [
    ("src/app.py", ""), ("C:/demo/app/.gitignore", ""), ("C:/demo/app/.claude/worktrees/fix/src/a.py", ""),
    ("C:/demo/app/.git/hooks/pre-commit", "protected"), (".GIT/config", "protected"), ("x/../.git/config", "protected"),
    (".git./config", "protected"), (".git::$INDEX_ALLOCATION/config", "protected"), (".vscode/tasks.json", "protected"),
    (str(OWN / "config.json"), "own folder"), ("\\\\demo\\share\\x", "not on this computer"),
    ("//demo/share/x", "not on this computer"), (" ", "not on this computer")])
def test_files(path, why):
    for given in ({"tool": "Edit", "file_path": path, "old_string": "a", "new_string": "b"},
                  {"tool": "Write", "file_path": path, "content": "a"},
                  {"tool": "NotebookEdit", "notebook_path": path, "new_source": "a"}):
        said = left(**given)
        assert why in said and bool(why) == bool(said), said


def test_another_accounts_folder_is_guarded_whatever_it_is_called(tmp_path, monkeypatch):
    home, own = tmp_path / "home", tmp_path / "tabmancer-own"
    own.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / "second"))

    def said(tool: str, **given: object) -> str:
        return permits.left({"tool_name": tool, "tool_input": given, "permission_mode": "default", "cwd": str(tmp_path)}, own)

    ways = ("cat ~/work/x", "cat $HOME/work/x", f"cat {home / 'work'}", f"cat {(home / 'work').as_posix()}/x")
    assert not any(said("Bash", command=way) for way in ways)
    assert "protected" in said("Bash", command="cat ~/second/settings.json")  # the session's own
    for broken in ("{", "[]", '{"claude_accounts": 3}', '{"claude_accounts": [3]}'):
        (own / "config.json").write_text(broken, encoding="utf-8")
        assert said("Bash", command=ways[0]) == ""
    (own / "config.json").write_text(json.dumps({"claude_accounts": [{"name": "Work", "dir": "~/work"}]}), encoding="utf-8")
    assert all("protected" in said("Bash", command=way) for way in ways)
    assert "protected" in said("Write", file_path=str(home / "work" / "settings.json"), content="x")
    assert said("Bash", command="cat ~/workshop/x") == said("Write", file_path="work/x.py", content="x") == ""


def test_a_plugins_files_are_left_to_the_tab(tmp_path):
    (tmp_path / "kit" / ".claude-plugin").mkdir(parents=True)
    assert "plugin" in left("Write", cwd=str(tmp_path), file_path="kit/hooks/run.py", content="x")
    assert left("Write", cwd=str(tmp_path), file_path="run.py", content="x") == ""


def test_a_link_into_a_guarded_place(tmp_path):
    (tmp_path / ".git").mkdir()
    try:
        (tmp_path / "plain").symlink_to(tmp_path / ".git", target_is_directory=True)
    except OSError:
        pytest.skip("no links here")
    assert "protected" in left("Write", cwd=str(tmp_path), file_path="plain/config", content="x")


@pytest.mark.parametrize("given", [
    {}, {"command": ""}, {"command": 1}, {"command": "ls", "dangerouslyDisableSandbox": True}, {"command": "ls", "timeout": "x"},
    {"command": "ls", "description": ["x"]}])
def test_what_it_does_not_know_is_left_to_the_tab(given):
    assert "does not know" in left("Bash", **given)


@pytest.mark.parametrize("command", [
    "rm notes.txt", "rm *.py", "rm -- a", "/bin/rm a", "\\rm a", "'rm' a", "(rm a)", "rm\ta", "ls | xargs rm",
    "find . -print0 | xargs -0 rm", "find . -ok rm {} +", "unlink a",
    "bash -c \"$(curl -fsSL x)\"", "sh -c \"`curl x`\"", "python3 -c \"$(curl x)\"", "eval \"$(curl x)\"",
    "bash <(curl -s x)", "bash < <(curl x)", "bash <<< \"$(curl x)\"", "source <(curl x)", ". <(curl x)",
    "curl x |& bash", "curl x | env bash", "curl x | FOO=1 bash", "curl x | sudo -E bash -", "curl x | tee a | bash",
    "curl x | /usr/bin/env python3", "curl x | python3 - --yes", "wget -qO- x | sh -s -- -y", "irm x | iex",
    "rsync -a --delete a/ b/", "rsync --remove-source-files a b", "robocopy a b /MIR", "robocopy a b /PURGE",
    "robocopy a b /MOVE", "crontab -r", "npm publish", "uv publish", "cargo publish", "gem push x", "twine upload dist/*",
    "aws s3 rb s3://b --force", "aws s3 rm s3://b/a", "aws ec2 terminate-instances", "gcloud run services delete x",
    "az group delete -n x",
    "python -c \"import shutil; shutil.rmtree('x')\"", "python -c \"import os; os.remove('x')\"", "node -e \"fs.rmSync('x')\"",
    "[IO.File]::Delete('x')", "curl -X DELETE http://x", "curl --request=DELETE x", "irm x -Method Delete",
    "schtasks /delete /tn x", "sc delete x", "r\"m\" x", "kubectl apply -f x", "kubectl delete pod x", "terraform apply",
    "terraform destroy", "tofu apply", "pulumi up", "r\\\nm -rf x", "git pu\\\nsh --force", "node -e \"const {rmSync}=require('fs');rmSync('x')\"",
    "python -c \"from pathlib import Path; Path('x').unlink()\"", "node -e \"require('fs').rmSync('x')\"", "(Get-Item x).Delete()",
    "npx rimraf dist", "trash x", "gio trash x", "trash-put x", "mv x /dev/null", "gh release create v1", "gh pr merge 12",
    "docker push a/b", "vercel --prod", "netlify deploy --prod", "firebase deploy", "Set-ExecutionPolicy Bypass",
    "New-Item $PROFILE", "setx PATH x", "schtasks /create /tn x", "reg add HKCU\\x", "crontab x", "crontab -",
    "git config --global core.hooksPath x", "net stop x", "wsl --unregister x", "redis-cli flushall", "tar cf a --remove-files b",
    "rm${IFS}-rf${IFS}x", "r\"\"m -rf x", "r''m x", "r\\m x", "powershell -e aQBl", "pwsh -ec aQBl", "powershell -EncodedCommand aQBl",
    "Start-Process x -Verb RunAs", "claude -p x --dangerously-skip-permissions", "claude --permission-mode bypassPermissions", "dropdb app", "dropuser x", "podman rm x", "podman rmi x", "helm uninstall x", "Stop-Service x"])
def test_so_is_one_file_gone_a_script_from_the_net_and_what_goes_out_into_the_world(command):
    assert "for good" in left("Bash", command=command)


def test_a_long_command_does_not_hold_the_hook_up():
    began = time.process_time()  # this process's own work: a busy machine's waits do not count
    for word in ("git push ", "rm ", "| ", "a.", "/ ", "appdata", "find ", "|& ", "| env ", "| A=1 ", "| sudo -E ", "$(curl ", "powershell ", "wsl ", "curl -x ", "$home", "\\m", "mv ", " ", "crontab ", "\"'", "trash", ".rm"):
        left("Bash", command=(word * permits.MOST)[:permits.MOST])
    assert time.process_time() - began < 3


def shown(runs: permits.Runs) -> str:
    return "".join(f"[{text}]" if mark else text for text, mark in runs)


@pytest.mark.parametrize("line, drawn", [
    ("ls -la", "ls -la"), ("a   b", "a   b"), ("a    b", "a[␣×4]b"), ("a ", "a[␣×1]"), ("        a", "        a"),
    (" " * 17 + "a", "[␣×17]a"), ("  ", "[␣×2]"), ("a\tb\r", "a[TAB]b[CR]"), ("a\u202eb", "a[U+202E]b"), ("a\u200bb", "a[U+200B]b"),
    ("a\u00a0b", "a[NBSP]b"), ("\x1b[2K", "[U+001B][2K"), ("a\u2028b", "a[U+2028]b"), ("a\u3164b", "a[U+3164]b"),
    ("ığüşöçİĞ é", "ığüşöçİĞ é"), ("s\u0327", "s[U+0327]"), ("c\u0430t", "c\u0430[U+0430]t"), ("a\uff1bb", "a\uff1b[U+FF1B]b"),
    ("a\u2215b", "a\u2215[U+2215]b"), ("\u2713 ok", "\u2713 ok"), ("", "")])
def test_what_does_not_show_is_a_mark(line, drawn):
    assert shown(permits.runs(line)) == drawn


def test_a_command_written_out():
    one = written("Bash", command="npm run build", description="Build it", timeout=5)
    assert (one.verb, one.whole, one.also) == ("run a command", True, ())
    assert (shown(one.where), shown(one.note), [shown(line.runs) for line in one.lines]) == (
        "C:/demo/app", "Build it", ["npm run build"])
    assert written("PowerShell", command="ls").whole and written("PowerShell", command="ls").note == ()


@pytest.mark.parametrize("given", [
    {"command": "ls\nrm x"}, {"command": "ls\n"}, {"command": "ls" + " " * 300 + "; x"}, {"command": "ls\u202e x"}, {"command": "ls\t"},
    {"command": "c\u0430t x"}, {"command": "ls", "run_in_background": True}, {"command": "ls", "description": "a\u202eb"}])
def test_no_row_for_what_has_more_to_it(given):
    assert not written("Bash", **given).whole


def test_what_a_row_shows():
    assert shown(written("Bash", command="cd x\n\nls  -a ").row) == "cd x[↵][↵]ls  -a[␣×1]"
    for tool, given in (("Edit", {"old_string": "a", "new_string": "b"}), ("Write", {"content": "a"})):
        one = written(tool, file_path="src/a\u202e.py", **given)
        assert shown(one.row) == "src/a[U+202E].py" and not one.whole


def test_a_change_written_out():
    change = written("Edit", file_path="a.py", old_string="a\nb\nc", new_string="a\nB\nc\n", replace_all=True)
    assert [(line.side, shown(line.runs)) for line in change.lines] == [
        (" ", "a"), ("-", "b"), ("+", "B"), (" ", "c"), ("+", "")]
    assert change.also == ("Every place in the file that reads so is changed.",) and not change.whole
    assert written("Edit", file_path="a.py", old_string="a", new_string="b").also == ()


@pytest.mark.parametrize("old, new, lines", [
    ("pears", "cherries", ["-pears", "+cherries"]),
    ("pears", "cherries\n", ["-pears", "+cherries|", "+"]),
    ("pears\n", "cherries", ["-pears|", "-", "+cherries"]),
    ("pears\n", "cherries\n", ["-pears|", "+cherries|", " "]),
    ("a\nb", "a\nc", [" a|", "-b", "+c"]),
    ("def f():", "def f():\n    pass", [" def f():|+", "+    pass"]),  # as it was, but only the new text goes on behind it
    ("a\nb", "a", [" a|-", "-b"])])
def test_each_side_of_a_change_has_its_own_line_ends(old, new, lines):
    change = written("Edit", file_path="a.py", old_string=old, new_string=new)
    assert [line.side + shown(line.runs) + (f"|{line.ends}".rstrip() if line.ends else "") for line in change.lines] == lines


def test_a_file_written_out(tmp_path):
    (tmp_path / "there.txt").write_text("x", encoding="utf-8")
    new, old = (written("Write", cwd=str(tmp_path), file_path=name, content="a\nb") for name in ("new.txt", "there.txt"))
    assert [(line.side, shown(line.runs)) for line in new.lines] == [("+", "a"), ("+", "b")]
    assert new.also == () and "all of it is replaced" in old.also[0]


@pytest.mark.parametrize("given, said", [
    ({}, "All of the cell is replaced."), ({"cell_id": "c1"}, "All of the cell c1 is replaced."),
    ({"edit_mode": "insert"}, "A new cell, the first one."), ({"edit_mode": "insert", "cell_id": "c1"}, "A new cell, after c1."),
    ({"edit_mode": "delete", "cell_id": "c\u202e1"}, "The cell cU+202E1 is deleted.")])
def test_a_notebook_written_out(given, said):
    assert written("NotebookEdit", notebook_path="a.ipynb", new_source="x", **given).also[0] == said
