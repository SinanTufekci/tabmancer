"""Whether a command makes a commit (sessions.commits), for the commands sessions really run, and quickly for any."""

import time

import pytest

from tabmancer import sessions


@pytest.mark.parametrize("command", [
    "git commit -m 'x'", 'git add a && git commit -q -m "Fix; it"', "cd x; git -C y commit -F msg.txt", "git add . && \\\n git commit -m x",
    "git commit -m \"$(cat <<'EOF'\nTitle\n\nit's done\nEOF\n)\"", "& git commit -m x", "git commit --amend --no-edit", "git --no-pager commit -m x",
    "GIT_AUTHOR_DATE=1 git commit -m x", "git.exe commit -m x"])
def test_these_make_one(command):
    assert sessions.commits(command)


@pytest.mark.parametrize("command", [
    "git log --grep commit", "echo 'git commit -m x'", "git commit --dry-run", "git show commit", "git help commit", "git merge --no-ff x",
    "git rev-parse HEAD^{commit}", "git commit-tree abc", "git commit-graph write"])
def test_these_make_none(command):
    assert not sessions.commits(command)


@pytest.mark.parametrize("command", [
    "git diff " + "--a " * 23 + "x commit", "git " + "--stat " * 23 + "&& commit", "git " + "-c " * 36 + "x commit",
    "git commit " + "<<a b\n" * 1000, 'git commit "' + "a\\" * 4000])
def test_no_command_holds_the_window_up(command):
    began = time.perf_counter()
    sessions.commits(command)
    assert time.perf_counter() - began < 0.5
