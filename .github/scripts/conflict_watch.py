#!/usr/bin/env python3
"""Ask Cursor to fix ready pull requests that have a merge conflict.

Runs from .github/workflows/conflict-watch.yml. This is a copy, because a public
repository cannot use an action from a private one. Change the original first.

GitHub sends no event when a merge to the base branch puts an open pull
request in conflict, so this runs after every push to the base branch and looks
at each one. It only comments. It never pushes, approves or merges.

Standard library plus the `gh` CLI, both present on GitHub's runners.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime

CURSOR = "cursor[bot]"
CURSOR_CHECK = "Cursor Automation"
HOLD_LABELS = {"hold", "do-not-merge"}
# Releases, hotfixes and merge-backs carry history that a person handles.
SKIP_HEADS = re.compile(r"^(deploy|release|hotfix|merge)/")
# Whoever pushed this recently is probably still working on the branch.
QUIET_MINUTES = 15
# Cursor's runs take a few minutes. After this long it did not fix it.
CURSOR_MINUTES = 60
# One merge can put many in conflict. The rest get their turn in the next pass.
MAX_ASKS = 5
INSIDERS = {"OWNER", "MEMBER", "COLLABORATOR"}

ASK = """review-pr

This pull request has a merge conflict with `{base}`. Fix that before the review:

- Merge `{base}` into this branch. Do not rebase or force-push.
- Keep what both sides set out to do. Rebuild lockfiles and generated files with the repository's own commands instead of editing them by hand.
- If the two sides contradict each other, or the conflict is in a hand-written database migration, do not push. Comment what a person has to decide.
- After a push, wait for its checks to finish before you give your verdict.
- Do not merge this pull request.

<!-- conflict-watch asked {sha} -->"""

STUCK = """This pull request still has a merge conflict with `{base}`, {minutes} minutes after Cursor was asked to fix it. It needs a person. If Cursor replied above, its comment says what to decide.

<!-- conflict-watch stuck {sha} -->"""


def gh(path, token, method="GET", body=None):
    """One REST call through `gh api`. Returns parsed JSON, or None if empty."""
    cmd = ["gh", "api", "--method", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    env = dict(os.environ)
    if token:
        env["GH_TOKEN"] = token
    run = subprocess.run(
        cmd,
        input=json.dumps(body) if body is not None else None,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    if run.returncode != 0:
        raise RuntimeError(run.stderr.strip()[:300])
    return json.loads(run.stdout) if run.stdout.strip() else None


def gh_all(path, token):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        items = gh(f"{path}{sep}per_page=100&page={page}", token)
        out += items
        if len(items) < 100:
            return out
        page += 1


def plain(text):
    """Text that cannot break out of a Markdown table cell."""
    return re.sub(r"[|\r\n<>`]", " ", str(text))


def minutes_since(stamp, now):
    return (now - datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds() / 60


def out_of_scope(pr, repo):
    """Why this pull request is left alone, or None."""
    if pr["draft"]:
        return "draft"
    if pr["user"]["type"] == "Bot" and pr["user"]["login"] != CURSOR:
        return "opened by an app"
    if (pr["head"]["repo"] or {}).get("full_name") != repo:
        return "from a fork"
    if SKIP_HEADS.match(pr["head"]["ref"]):
        return "release, hotfix or merge-back"
    labels = {label["name"] for label in pr["labels"]} & HOLD_LABELS
    return f"labeled {sorted(labels)[0]}" if labels else None


def marked(comments, kind, sha):
    """When this job left that note for this commit, or None."""
    note = f"<!-- conflict-watch {kind} {sha} -->"
    for comment in comments:
        ours = (
            comment.get("author_association") in INSIDERS
            or comment["user"]["login"] == "github-actions[bot]"
        )
        if ours and note in (comment.get("body") or ""):
            return comment["created_at"]
    return None


def decide(sha, pushed, comments, cursor_running, now):
    """(action, reason) for a pull request in conflict. Actions: ask, stuck, wait."""
    if cursor_running:
        return "wait", "Cursor is working on it"
    if marked(comments, "stuck", sha):
        return "wait", "it needs a person"
    asked = marked(comments, "asked", sha)
    if asked:
        if minutes_since(asked, now) < CURSOR_MINUTES:
            return "wait", "Cursor was asked to fix it"
        return "stuck", "Cursor did not fix it, so a person has to"
    if minutes_since(pushed, now) < QUIET_MINUTES:
        return "wait", "someone just pushed to it"
    return "ask", "asked Cursor to fix it, then review it"


class Watch:
    def __init__(self, repo, base, token, ask_token, dry):
        self.repo, self.base, self.dry = repo, base, dry
        # Cursor ignores comments by apps, the job's own token included, so the
        # request needs a person's token. The note for a person does not.
        self.token, self.ask_token = token, ask_token
        self.api = f"repos/{repo}"
        self.rows, self.problems = [], []

    def in_conflict(self, number):
        """The pull request if GitHub says it conflicts, else None."""
        for attempt in range(6):
            pr = gh(f"{self.api}/pulls/{number}", self.token)
            # null means GitHub has only now started to work it out.
            if pr["state"] != "open" or pr["mergeable"] is not None:
                return pr if pr["state"] == "open" and pr["mergeable"] is False else None
            time.sleep(2 * (attempt + 1))
        self.problems.append(f"#{number}: GitHub did not say whether it conflicts")
        return None

    def comment(self, number, token, text, **values):
        if not self.dry:
            body = {"body": text.format(base=self.base, **values)}
            gh(f"{self.api}/issues/{number}/comments", token, "POST", body)

    def look_at(self, number, asks):
        pr = self.in_conflict(number)
        if not pr:
            return asks
        sha = pr["head"]["sha"]
        pushed = gh(f"{self.api}/commits/{sha}", self.token)["commit"]["committer"]["date"]
        runs = gh(f"{self.api}/commits/{sha}/check-runs?per_page=100", self.token)["check_runs"]
        running = any(
            r["name"].startswith(CURSOR_CHECK) and r["status"] != "completed" for r in runs
        )
        comments = gh_all(f"{self.api}/issues/{number}/comments", self.token)
        action, why = decide(sha, pushed, comments, running, datetime.now(UTC))
        if action == "ask" and asks >= MAX_ASKS:
            action, why = "wait", "its turn comes in the next pass"
        if action == "ask":
            self.comment(number, self.ask_token, ASK, sha=sha)
            asks += 1
        elif action == "stuck":
            self.comment(number, self.token, STUCK, sha=sha, minutes=CURSOR_MINUTES)
        self.rows.append((number, pr["title"], why))
        print(f"#{number} {action}: {why}")
        return asks

    def run(self):
        listed = gh_all(
            f"{self.api}/pulls?state=open&base={self.base}&sort=updated&direction=desc", self.token
        )
        asks = 0
        for pr in listed:
            why = out_of_scope(pr, self.repo)
            if why:
                print(f"#{pr['number']} skipped: {why}")
                continue
            try:
                asks = self.look_at(pr["number"], asks)
            except (RuntimeError, KeyError, TypeError) as error:
                self.problems.append(f"#{pr['number']}: {error}")

    def summary(self):
        lines = ["## Ready pull requests in conflict", ""]
        if self.dry:
            lines += ["**Report only.** Nothing was posted.", ""]
        if self.rows:
            lines += ["| Pull request | What happened |", "| --- | --- |"]
            lines += [f"| #{n} {plain(title)} | {plain(why)} |" for n, title, why in self.rows]
        else:
            lines.append("None.")
        return "\n".join(lines + [f"- {plain(p)}" for p in self.problems]) + "\n"


def main():
    env = os.environ
    ask_token = env.get("ASK_TOKEN")
    watch = Watch(
        repo=env["GITHUB_REPOSITORY"],
        base=env["BASE_BRANCH"],
        token=env.get("READ_TOKEN"),
        ask_token=ask_token,
        dry=env.get("DRY_RUN") == "true" or not ask_token,
    )
    watch.run()
    text = watch.summary()
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    for problem in watch.problems:
        print(f"::error title=Conflict watch::{problem}".replace("\n", " "))
    return 1 if watch.problems else 0


if __name__ == "__main__":
    sys.exit(main())
