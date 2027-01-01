#!/usr/bin/env python3
"""Start Claude on ready pull requests that need a fix before they can merge.

Runs from .github/workflows/fix-ready-prs.yml. This is a copy, because a public
repository cannot use an action from a private one. Change the original first.

A ready pull request needs a fix when it conflicts with the base branch, or when
a finding of Cursor's review is still open. Claude fixes it in a scheduled task
that this starts through its API trigger. This script itself only comments. It
never pushes, approves or merges.

Standard library plus the `gh` CLI, both present on GitHub's runners.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

CURSOR = "cursor[bot]"
# "Cursor Automation: Review PR", and "Cursor Bugbot" where that runs too.
CURSOR_CHECK = "Cursor"
# How Cursor and Claude mark a thread that only a person can settle.
FOR_A_PERSON = "**Needs a person**"
HOLD_LABELS = {"hold", "do-not-merge"}
# Releases, hotfixes and merge-backs carry history that a person handles.
SKIP_HEADS = re.compile(r"^(deploy|release|hotfix|merge)/")
# A Claude session that is still working on its own pull request reacts within
# minutes. It goes first, so that two of them never fix the same thing.
WAIT_SECONDS = 300
# After this long without a result, a person has to look.
STUCK_MINUTES = 60
# Rounds on Cursor's findings, counted from when it was last marked ready.
MAX_ROUNDS = 4
# One merge can put many in conflict. The rest get their turn in the next pass.
MAX_STARTS = 5
INSIDERS = {"OWNER", "MEMBER", "COLLABORATOR"}
WHAT = {"conflict": "the merge conflict", "findings": "Cursor's open findings"}

STARTED = """Claude is working on {what}: {url}

Other sessions: leave this branch alone until it is done.

<!-- ready-pr-fix started {reason} {sha} -->"""

AGAIN = "Answer there, then set this to draft and mark it ready again. Claude starts over with your answer."

STUCK = """@{owner} this pull request needs you. Claude could not settle {what} without you. The open review threads say what the choice is. {again}

<!-- ready-pr-fix stuck {reason} {sha} -->"""

ROUNDS = """@{owner} this pull request needs you. Cursor still has open findings after {rounds} rounds of fixes, so Claude stops here. The open review threads say what is left. {again}

<!-- ready-pr-fix stuck {reason} {sha} -->"""

THREADS = """query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){pullRequest(number:$p){
reviewThreads(first:100){nodes{isResolved comments(first:1){nodes{body author{login}}}}}}}}"""


class GitHubError(Exception):
    pass


def gh(path, token, method="GET", body=None):
    """One call through `gh api`. Returns parsed JSON, or None if empty."""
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
        raise GitHubError(run.stderr.strip()[:300])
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


def start_claude(url, token, text):
    """Start the scheduled task. Returns the address of its session.

    https://platform.claude.com/docs/en/api/claude-code/routines-fire
    """
    request = urllib.request.Request(
        url,
        data=json.dumps({"text": text}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "experimental-cc-routine-2026-04-01",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)["claude_code_session_url"]
    except urllib.error.HTTPError as error:
        # The limit is 30 starts an hour. What is left gets its turn later.
        raise GitHubError(f"Claude did not start: HTTP {error.code}") from error
    except urllib.error.URLError as error:
        raise GitHubError(f"Claude did not start: {error.reason}") from error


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


def notes(comments):
    """This job's own notes: (kind, reason, commit, when), oldest first."""
    found = []
    for comment in comments:
        if (
            comment.get("author_association") in INSIDERS
            or comment["user"]["login"] == "github-actions[bot]"
        ):
            for kind, reason, sha in re.findall(
                r"<!-- ready-pr-fix (started|stuck) (conflict|findings) (\w+) -->",
                comment.get("body") or "",
            ):
                found.append((kind, reason, sha, comment["created_at"]))
    return found


def decide(reason, sha, past, ready_since, now, person=False):
    """(action, why). Actions: start, stuck, rounds, wait."""
    mine = [n for n in past if n[1] == reason]
    here = [n for n in mine if n[2] == sha and n[3] >= ready_since]
    if any(n[0] == "stuck" for n in here):
        return "wait", "it needs a person"
    if person:
        return "stuck", "what is left needs a person"
    started = [n for n in here if n[0] == "started"]
    if started:
        if minutes_since(started[-1][3], now) < STUCK_MINUTES:
            return "wait", f"Claude is working on {WHAT[reason]}"
        return "stuck", f"Claude did not solve {WHAT[reason]}, so a person has to"
    if reason == "findings":
        rounds = [n for n in mine if n[0] == "started" and n[3] >= ready_since]
        if len(rounds) >= MAX_ROUNDS:
            return "rounds", f"Cursor still has findings after {MAX_ROUNDS} rounds"
    return "start", f"started Claude on {WHAT[reason]}"


class Fixer:
    def __init__(self, repo, base, token, url, secret, owner, dry=False):
        self.repo, self.base, self.token, self.owner = repo, base, token, owner
        self.url, self.secret = url, secret
        self.dry = dry or not (url and secret)
        self.api = f"repos/{repo}"
        self.rows, self.problems, self.starts = {}, [], 0

    def mergeable(self, number):
        for attempt in range(6):
            pr = gh(f"{self.api}/pulls/{number}", self.token)
            # null means GitHub has only now started to work it out.
            if pr["state"] != "open" or pr["mergeable"] is not None:
                return pr
            time.sleep(2 * (attempt + 1))
        raise GitHubError("GitHub did not say whether it conflicts")

    def open_findings(self, number):
        """First comments of the open threads by Cursor, or marked for a person."""
        owner, name = self.repo.split("/")
        data = gh(
            "graphql",
            self.token,
            "POST",
            {"query": THREADS, "variables": {"o": owner, "n": name, "p": number}},
        )
        threads = data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
        first = [t["comments"]["nodes"][0] for t in threads if not t["isResolved"]]
        # GraphQL gives an app's login without the [bot] that REST adds.
        return [
            c["body"]
            for c in first
            if (c["author"] or {}).get("login") in (CURSOR, "cursor") or FOR_A_PERSON in c["body"]
        ]

    def state(self, number):
        """(pull request, reason, whether only a person can settle it)."""
        pr = self.mergeable(number)
        if pr["state"] != "open" or out_of_scope(pr, self.repo):
            return pr, None, False
        runs = gh(f"{self.api}/commits/{pr['head']['sha']}/check-runs?per_page=100", self.token)[
            "check_runs"
        ]
        if any(r["name"].startswith(CURSOR_CHECK) and r["status"] != "completed" for r in runs):
            self.rows[number] = (pr["title"], "Cursor is reviewing it")
            return pr, None, False
        if pr["mergeable"] is False:
            return pr, "conflict", False
        findings = self.open_findings(number)
        person = all(FOR_A_PERSON in text for text in findings)
        return pr, "findings" if findings else None, person

    def look_at(self, number, act):
        """Returns True when Claude should start on it. Starts it when `act` is set."""
        pr, reason, person = self.state(number)
        if not reason:
            return False
        sha = pr["head"]["sha"]
        past = notes(gh_all(f"{self.api}/issues/{number}/comments", self.token))
        events = gh_all(f"{self.api}/issues/{number}/events", self.token)
        ready = [e["created_at"] for e in events if e["event"] == "ready_for_review"]
        ready_since = ready[-1] if ready else pr["created_at"]
        action, why = decide(reason, sha, past, ready_since, datetime.now(UTC), person)
        values = {
            "reason": reason,
            "sha": sha,
            "what": WHAT[reason],
            "owner": self.owner,
            "again": AGAIN,
        }
        if action == "start" and not act:
            return True
        if action == "start" and self.starts >= MAX_STARTS:
            why = "its turn comes in the next pass"
        elif action == "start":
            self.starts += 1
            if not self.dry:
                # Only what this script worked out itself, never text from the pull request.
                url = start_claude(self.url, self.secret, f"{self.repo}#{number} {reason}")
                self.comment(number, STARTED.format(url=url, **values))
        elif action == "stuck":
            self.comment(number, STUCK.format(**values))
        elif action == "rounds":
            self.comment(number, ROUNDS.format(rounds=MAX_ROUNDS, **values))
        self.rows[number] = (pr["title"], why)
        return False

    def comment(self, number, text):
        if not self.dry:
            gh(f"{self.api}/issues/{number}/comments", self.token, "POST", {"body": text})

    def each(self, numbers, act):
        todo = []
        for number in numbers:
            try:
                if self.look_at(number, act):
                    todo.append(number)
            except (GitHubError, KeyError, TypeError) as error:
                self.problems.append(f"#{number}: {error}")
        return todo

    def run(self):
        listed = gh_all(
            f"{self.api}/pulls?state=open&base={self.base}&sort=updated&direction=desc", self.token
        )
        todo = self.each([p["number"] for p in listed if not out_of_scope(p, self.repo)], False)
        if todo:
            if not self.dry:
                time.sleep(WAIT_SECONDS)
            self.each(todo, True)

    def summary(self):
        lines = ["## Ready pull requests that need a fix", ""]
        if self.dry:
            lines += ["**Report only.** Nothing was started or posted.", ""]
        if self.rows:
            lines += ["| Pull request | What happened |", "| --- | --- |"]
            lines += [f"| #{n} {plain(t)} | {plain(w)} |" for n, (t, w) in self.rows.items()]
        else:
            lines.append("None.")
        return "\n".join(lines + [f"- {plain(p)}" for p in self.problems]) + "\n"


def main():
    env = os.environ
    url = env.get("CLAUDE_FIX_URL") or ""
    if url and not re.fullmatch(
        r"https://api\.anthropic\.com/v1/claude_code/routines/trig_\w+/fire", url
    ):
        sys.exit("CLAUDE_FIX_URL is not the Fire URL of a scheduled task")
    fixer = Fixer(
        repo=env["GITHUB_REPOSITORY"],
        base=env["BASE_BRANCH"],
        token=env.get("READ_TOKEN"),
        url=url,
        secret=env.get("CLAUDE_FIX_TOKEN"),
        owner=env.get("OWNER_LOGIN") or "jvg123",
        dry=env.get("DRY_RUN") == "true",
    )
    fixer.run()
    text = fixer.summary()
    print(text)
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    for problem in fixer.problems:
        print(f"::error title=Ready PR fix::{problem}".replace("\n", " "))
    return 1 if fixer.problems else 0


if __name__ == "__main__":
    sys.exit(main())
