#!/usr/bin/env python3
"""Merge the Dependabot pull requests of one repository that pass every gate.

Runs from .github/workflows/dependabot-merge.yml. A copy of the shared script
Cirra AI uses in its other repositories: change it there first.

One pass, one repository:
  1. List the open Dependabot pull requests and evaluate each against the gates.
  2. Merge the oldest one that is green and contains the base branch.
  3. If nothing eligible is still running, merge the base branch into the next
     one, which starts its checks. Their completion starts the next pass.

No pass waits for CI. Everything fails closed: what cannot be read or
recognized is held, never merged.

Standard library plus the `gh` CLI, both present on GitHub's runners.
"""

import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime

DEPENDABOT = "dependabot[bot]"
HOLD_LABELS = {"hold", "do-not-merge"}
# Lets Dependabot overwrite the merge commits this job adds, so it keeps
# resolving conflicts by itself. Without it Dependabot stops rebasing a branch
# someone else has pushed to.
# https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/manage-your-dependency-security/managing-pull-requests-for-dependency-updates
SKIP_TAG = "[dependabot skip]"
# A red pull request that is behind gets the base branch merged in at most
# this often, so a busy base branch does not restart failing checks all day.
RED_RETRY_HOURS = 20
# Checks still missing or running after this long no longer hold up the others.
RUNNING_HOURS = 2

DEPENDENCY_FILES = re.compile(
    r"""(?x)
    (?:^|/)(?:
        package\.json | package-lock\.json | npm-shrinkwrap\.json
      | pnpm-lock\.yaml | pnpm-workspace\.yaml | yarn\.lock
      | requirements[\w.-]*\.txt | pyproject\.toml | poetry\.lock | uv\.lock
      | Pipfile | Pipfile\.lock
      | Dockerfile(?:\.[\w.-]+)?
    )$
    | ^\.github/workflows/[^/]+\.ya?ml$
    | ^(?:\.github/actions/(?:[^/]+/)+)?action\.ya?ml$
    """
)
BAD = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale"}
OK = {"success", "skipped", "neutral"}
LEVELS = ["digest", "patch", "minor", "major", "unknown"]


# --------------------------------------------------------------------------
# GitHub access
# --------------------------------------------------------------------------
class GitHubError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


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
        found = re.search(r"HTTP (\d{3})", run.stderr)
        raise GitHubError(run.stderr.strip()[:300], int(found.group(1)) if found else None)
    return json.loads(run.stdout) if run.stdout.strip() else None


def gh_all(path, token, key=None, cap=1000):
    """Every page of a list endpoint. Raises rather than return a partial list."""
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        data = gh(f"{path}{sep}per_page=100&page={page}", token)
        items = data[key] if key else data
        out += items
        if len(items) < 100:
            return out
        if len(out) >= cap:
            raise GitHubError(f"more than {cap} items at {path}")
        page += 1


# --------------------------------------------------------------------------
# Gates: pure functions, unit-tested with the shared script
# --------------------------------------------------------------------------
def plain(text):
    """Text that cannot break out of a Markdown table cell."""
    return re.sub(r"[|\r\n<>`]", " ", str(text))


def older_than(stamp, hours):
    then = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (datetime.now(UTC) - then).total_seconds() > hours * 3600


def version_tuple(text):
    found = re.match(r"^[^\d]*(\d+)(?:\.(\d+))?(?:\.(\d+))?", text)
    return tuple(int(p or 0) for p in found.groups()) if found else None


def level_between(old, new):
    if re.fullmatch(r"(?=.*\d)[0-9a-f]{7,64}", old) and re.fullmatch(
        r"(?=.*\d)[0-9a-f]{7,64}", new
    ):
        return "digest"
    a, b = version_tuple(old), version_tuple(new)
    if not a or not b:
        return "unknown"
    if a[0] != b[0]:
        return "major"
    return "minor" if a[1] != b[1] else "patch"


def update_level(message):
    """Largest semver step in a Dependabot commit message.

    Dependabot writes `update-type` for most updates and leaves it out for some
    (requirement ranges, Docker digests, indirect dependencies). For those the
    step is read from the "from A to B" text of the same signed message.
    """
    _, _, block = message.partition("\nupdated-dependencies:\n")
    entries = [e for e in re.split(r"(?m)^- dependency-name:", block)[1:]]
    if not entries:
        return "unknown"
    # Older versions are written `7.3.8`, 7.3.8 or >=7.3.8.
    pairs = re.findall(r"from\s+`?[<>=~^ ]*([\w.+-]+)`?\s+to\s+`?[<>=~^ ]*([\w.+-]+)`?", message)
    pairs = [(a.rstrip("."), b.rstrip(".")) for a, b in pairs]
    # A long title drops its versions; the compare link still has them, as
    # tags such as v3.17.1 or google-cloud-storage-v3.17.1.
    for tags in re.findall(r"/compare/([^\s)]+?)\.\.\.([^\s)]+)", message):
        found = [re.search(r"(?:^|[v@/_-])(\d+(?:\.\d+)+)$", tag) for tag in tags]
        if all(found):
            pairs.append((found[0].group(1), found[1].group(1)))
    worst = "digest"
    for entry in entries:
        kind = re.search(r"update-type:\s*version-update:semver-(major|minor|patch)", entry)
        if kind:
            level = kind.group(1)
        else:
            found = re.search(r"dependency-version:[ \t]*(\S*)", entry)
            version = found.group(1).strip("\"'") if found else ""
            matching = [p for p in pairs if p[1] == version] if version else []
            if not matching and len(entries) == 1:
                matching = pairs
            levels = [level_between(a, b) for a, b in matching]
            level = max(levels, key=LEVELS.index) if levels else "unknown"
        worst = max(worst, level, key=LEVELS.index)
    return worst


def commit_problem(commits):
    """Why these commits are not only Dependabot's own, or None."""
    if not commits or len(commits) >= 250:
        return "its commits could not be read in full"
    for commit in commits:
        sha = commit["sha"][:7]
        if not (commit["commit"].get("verification") or {}).get("verified"):
            return f"commit {sha} has no verified signature"
        # GitHub signs what Dependabot commits and what its own merges make.
        # An author name alone proves nothing: anyone can write it in a clone.
        by_github = (commit.get("committer") or {}).get("login") == "web-flow"
        if len(commit["parents"]) > 1:
            if not by_github:
                return f"merge commit {sha} was not made by GitHub"
        elif not by_github or (commit.get("author") or {}).get("login") != DEPENDABOT:
            return f"commit {sha} is not Dependabot's"
    return None


def file_problem(files):
    if not files:
        return "it changes no files"
    for f in files:
        for name in filter(None, (f["filename"], f.get("previous_filename"))):
            if not DEPENDENCY_FILES.search(name):
                return f"it changes {name}, which is not a dependency file"
    return None


def only_actions(files):
    return all(re.search(r"(^\.github/|(^|/)action\.ya?ml$)", f["filename"]) for f in files)


def checks_state(runs, statuses, required, tests, actions_only, is_major):
    """(state, detail). States: green, pending, red, incomplete.

    `incomplete` means every check has finished but one that has to have run
    did not. A new run, started by merging the base branch in, can settle it.
    """
    by_name = {}
    for run in runs:
        by_name.setdefault(run["name"], []).append(run)

    red, pending, results = [], [], {}
    for name, group in by_name.items():
        group.sort(key=lambda r: r.get("started_at") or "")
        latest = group[-1]
        for run in group:
            if run["status"] != "completed":
                pending.append(name)
            elif run["conclusion"] in BAD:
                # Superseded only by a run that started after this one ended.
                redone = (
                    latest is not run
                    and latest["status"] == "completed"
                    and latest["conclusion"] in OK
                    and (latest.get("started_at") or "") >= (run.get("completed_at") or "~")
                )
                if not redone:
                    red.append(name)
            elif run["conclusion"] not in OK:
                red.append(name)
        conclusions = {r.get("conclusion") for r in group}
        results[name] = "success" if "success" in conclusions else (latest.get("conclusion") or "")
    for status in statuses:
        if status["state"] == "pending":
            pending.append(status["context"])
        elif status["state"] != "success":
            red.append(status["context"])
        results.setdefault(status["context"], status["state"])

    if red:
        return "red", "failing: " + ", ".join(sorted(set(red)))
    if pending:
        return "pending", "running: " + ", ".join(sorted(set(pending)))
    missing = [c for c in [*required, *tests] if c not in results]
    if missing:
        return "pending", "not reported yet: " + ", ".join(sorted(set(missing)))
    # A skipped job satisfies a required check on GitHub. That is right for a
    # test job that a workflow-file update skips, and wrong for anything else.
    must_run = [] if actions_only else list(tests)
    if is_major and not actions_only:
        must_run += list(required)
    skipped = [c for c in must_run if results[c] != "success"]
    if skipped:
        return "incomplete", "did not run: " + ", ".join(sorted(set(skipped)))
    if not any(r == "success" for r in results.values()):
        return "incomplete", "no check succeeded"
    return "green", "all checks passed"


def review_problem(reviews, open_threads):
    latest = {}
    for review in reviews:
        if review["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[(review.get("user") or {}).get("login")] = review["state"]
    if "CHANGES_REQUESTED" in latest.values():
        return "a reviewer requested changes"
    if open_threads:
        return "a review thread is unresolved"
    return None


# --------------------------------------------------------------------------
# One pass
# --------------------------------------------------------------------------
class Pass:
    def __init__(self, repo, base, tests, majors, read_token, app_token, update_token):
        self.repo, self.base, self.tests, self.majors = repo, base, tests, majors
        self.read, self.app = read_token, app_token
        # Who pushes the base-branch merge. Where the ruleset wants the last
        # push approved by someone else, this must not be the approving app.
        self.updater = update_token or app_token
        self.dry = not app_token
        self.api = f"repos/{repo}"
        self.rows, self.problems = [], []

    def note(self, pr, outcome, detail):
        self.rows.append((pr["number"], pr["title"], outcome, detail))
        print(f"#{pr['number']} {outcome}: {detail}")

    def rules(self):
        required, approvals = [], 0
        for rule in gh_all(f"{self.api}/rules/branches/{self.base}", self.read):
            params = rule.get("parameters") or {}
            if rule["type"] == "required_status_checks":
                required += [c["context"] for c in params["required_status_checks"]]
            if rule["type"] == "pull_request":
                approvals = max(approvals, params.get("required_approving_review_count", 0))
        if not required:
            raise GitHubError(f"{self.base} requires no status checks; refusing to merge anything")
        return required, approvals

    def open_threads(self, number):
        owner, name = self.repo.split("/")
        query = (
            "query($o:String!,$n:String!,$p:Int!){repository(owner:$o,name:$n){"
            "pullRequest(number:$p){reviewThreads(first:100){pageInfo{hasNextPage}"
            "nodes{isResolved}}}}}"
        )
        data = gh(
            "graphql",
            self.read,
            "POST",
            {"query": query, "variables": {"o": owner, "n": name, "p": number}},
        )
        threads = data["data"]["repository"]["pullRequest"]["reviewThreads"]
        return threads["pageInfo"]["hasNextPage"] or any(
            not t["isResolved"] for t in threads["nodes"]
        )

    def behind(self, sha):
        return gh(f"{self.api}/compare/{self.base}...{sha}", self.read)["behind_by"]

    def evaluate(self, number, required):
        """Returns the pull request with `gate` set to a state and a detail."""
        pr = gh(f"{self.api}/pulls/{number}", self.read)
        sha = pr["head"]["sha"]

        def held(why):
            pr["gate"] = ("held", why)
            return pr

        if (
            pr["state"] != "open"
            or pr["user"]["login"] != DEPENDABOT
            or pr["user"]["type"] != "Bot"
        ):
            return held("it is not an open Dependabot pull request")
        if (pr["head"]["repo"] or {}).get("full_name") != self.repo or pr["base"][
            "ref"
        ] != self.base:
            return held(f"it does not go from a branch of this repository to {self.base}")
        if pr["draft"]:
            return held("it is a draft")
        labels = {label["name"] for label in pr["labels"]} & HOLD_LABELS
        if labels:
            return held(f"it is labeled {sorted(labels)[0]}")
        commits = gh_all(f"{self.api}/pulls/{number}/commits", self.read)
        files = gh_all(f"{self.api}/pulls/{number}/files", self.read)
        problem = commit_problem(commits) or file_problem(files)
        if problem:
            return held(problem)
        own = [c for c in commits if len(c["parents"]) == 1]
        if len(own) != 1:
            return held(f"it has {len(own)} Dependabot commits instead of one")
        pr["message"] = own[0]["commit"]["message"]
        pr["level"] = level = update_level(pr["message"])
        actions = only_actions(files)
        if level == "unknown":
            return held("the size of the update could not be read")
        if level == "major" and not actions and self.majors != "merge":
            return held("it is a major version upgrade")
        problem = review_problem(
            gh_all(f"{self.api}/pulls/{number}/reviews", self.read), self.open_threads(number)
        )
        if problem:
            return held(problem)
        runs = gh_all(f"{self.api}/commits/{sha}/check-runs?filter=latest", self.read, "check_runs")
        statuses = gh(f"{self.api}/commits/{sha}/status?per_page=100", self.read)["statuses"]
        pr["gate"] = checks_state(runs, statuses, required, self.tests, actions, level == "major")
        pr["behind"] = self.behind(sha)
        pr["pushed"] = commits[-1]["commit"]["committer"]["date"]
        return pr

    def merge(self, pr, approvals):
        number, sha = pr["number"], pr["head"]["sha"]
        if self.dry:
            self.note(pr, "would merge", pr["gate"][1])
            return True
        if approvals:
            gh(
                f"{self.api}/pulls/{number}/reviews",
                self.app,
                "POST",
                {
                    "commit_id": sha,
                    "event": "APPROVE",
                    "body": (
                        "Approved automatically as a standard dependency update.\n\n"
                        f"- Update size: {pr['level']}\n"
                        "- Commits: Dependabot's own signed commit, plus merges of the base branch made by GitHub\n"
                        "- Files: dependency files only\n"
                        f"- Checks: every check on {sha} passed, tests included, with {self.base} merged in\n\n"
                        "The rules are in .github/scripts/dependabot_merge.py."
                    ),
                },
            )
        body = pr["message"].partition("\n")[2].strip()
        for attempt in range(4):
            try:
                gh(
                    f"{self.api}/pulls/{number}/merge",
                    self.app,
                    "PUT",
                    {
                        "merge_method": "squash",
                        "sha": sha,
                        "commit_title": f"{pr['title']} (#{number})",
                        "commit_message": body,
                    },
                )
                self.note(pr, "merged", pr["gate"][1])
                return True
            except GitHubError as error:
                # GitHub works out mergeability a moment after the approval.
                if error.status == 405 and attempt < 3:
                    time.sleep(5)
                    continue
                self.note(pr, "not merged", f"GitHub refused: {error}")
                self.problems.append(f"#{number}: GitHub refused the merge: {error}")
                return False

    def update(self, pr):
        """Merge the base branch into the pull request, which starts its checks."""
        branch = pr["head"]["ref"]
        if self.dry:
            self.note(pr, "would update", f"{pr['behind']} commits behind {self.base}")
            return True
        try:
            gh(
                f"{self.api}/merges",
                self.updater,
                "POST",
                {
                    "base": branch,
                    "head": self.base,
                    "commit_message": f"Merge branch '{self.base}' into {branch}\n\n{SKIP_TAG}",
                },
            )
        except GitHubError as error:
            if error.status == 409:
                self.note(pr, "conflict", "Dependabot rebases it by itself")
                return False
            self.note(pr, "not updated", str(error))
            self.problems.append(f"#{pr['number']}: could not merge {self.base} in: {error}")
            return False
        self.note(pr, "updated", f"merged {self.base} in; its checks are running")
        return True

    def run(self):
        required, approvals = self.rules()
        listed = gh_all(
            f"{self.api}/pulls?state=open&base={self.base}&sort=created&direction=asc", self.read
        )
        numbers = [p["number"] for p in listed if p["user"]["login"] == DEPENDABOT]
        waiting = []
        for number in numbers:
            try:
                pr = self.evaluate(number, required)
            except (GitHubError, KeyError, TypeError) as error:
                self.problems.append(f"#{number}: could not be evaluated: {error}")
                continue
            if pr["gate"][0] == "held":
                self.note(pr, "held", pr["gate"][1])
            else:
                waiting.append(pr)

        merged = None
        for pr in [p for p in waiting if p["gate"][0] == "green" and not p["behind"]]:
            # Look again just before the merge: nothing may have moved.
            fresh = self.evaluate(pr["number"], required)
            if (
                fresh["gate"][0] != "green"
                or fresh["behind"]
                or fresh["head"]["sha"] != pr["head"]["sha"]
            ):
                self.note(pr, "waiting", "it changed during this pass")
                continue
            if self.merge(fresh, approvals):
                merged = pr
                break
        rest = [p for p in waiting if p is not merged]
        if merged and not self.dry:
            for pr in rest:
                pr["behind"] = max(1, pr["behind"])

        # One branch at a time: a merge puts all the others behind again.
        running = [
            p
            for p in rest
            if p["gate"][0] == "pending"
            and not p["behind"]
            and not older_than(p["pushed"], RUNNING_HOURS)
        ]
        updated = None
        if not running:
            for pr in self.update_order(rest):
                if self.update(pr):
                    updated = pr
                    break
        reported = {row[0] for row in self.rows}
        for pr in rest:
            if pr["number"] not in reported:
                state, detail = pr["gate"]
                self.note(
                    pr, {"red": "failing", "pending": "waiting"}.get(state, "waiting"), detail
                )
        return merged, updated

    @staticmethod
    def update_order(prs):
        behind = [p for p in prs if p["behind"]]
        return [p for p in behind if p["gate"][0] != "red"] + [
            p for p in behind if p["gate"][0] == "red" and older_than(p["pushed"], RED_RETRY_HOURS)
        ]

    def summary(self):
        lines = ["## Dependabot pull requests", ""]
        if self.dry:
            lines += [
                "**Report only.** The merge app is not configured here, so nothing was changed.",
                "",
            ]
        if self.rows:
            lines += ["| Pull request | Outcome | Why |", "| --- | --- | --- |"]
            lines += [f"| #{n} {plain(t)} | {plain(o)} | {plain(d)} |" for n, t, o, d in self.rows]
        elif not self.problems:
            lines.append("None open.")
        lines += [f"- {plain(p)}" for p in self.problems]
        return "\n".join(lines) + "\n"


def main():
    env = os.environ
    job = Pass(
        repo=env["GITHUB_REPOSITORY"],
        base=env["BASE_BRANCH"],
        tests=[t.strip() for t in env["TEST_CHECKS"].splitlines() if t.strip()],
        majors=env.get("MAJORS") or "hold",
        read_token=env.get("READ_TOKEN"),
        app_token=env.get("APP_TOKEN"),
        update_token=env.get("UPDATE_TOKEN"),
    )
    if not job.tests or job.majors not in ("hold", "merge"):
        sys.exit("TEST_CHECKS must name at least one check, and MAJORS must be hold or merge")
    try:
        job.run()
    except GitHubError as error:
        job.problems.append(str(error))
    text = job.summary()
    if env.get("GITHUB_STEP_SUMMARY"):
        with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(text)
    for problem in job.problems:
        print(f"::error title=Dependabot merge::{problem}".replace("\n", " "))
    return 1 if job.problems else 0


if __name__ == "__main__":
    sys.exit(main())
