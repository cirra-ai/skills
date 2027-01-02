<!-- AUTO-GENERATED — DO NOT EDIT.
     Source: cirra-ai/processes/agents/dev/AGENTS-SHARED.md
     Synced by .github/workflows/sync-dev-agents.yml in cirra-ai/processes.
     Edit the source in processes; this copy is overwritten on sync. -->

# Cirra AI — Shared Development Policy

> **Canonical source.** This file lives in `cirra-ai/processes` as
> `agents/dev/AGENTS-SHARED.md`. A GitHub Action syncs it into each consumer
> repo as `AGENTS.shared.md`, which the repo's `AGENTS.md` imports via
> `@AGENTS.shared.md`. **Edit it only in `cirra-ai/processes`** — never edit the
> synced `AGENTS.shared.md` copies. The sync workflow merges each copy's PR
> itself once that repo's required checks pass: the review happens on the
> change in `processes`.
>
> This is the team-wide policy that applies to every Cirra AI repo and every
> agent (Claude Code, Cursor, Codex, and anything else). Anything
> stack-specific (build commands, deploy targets, framework quirks) belongs in
> the consuming repo's own `AGENTS.md`, not here.
>
> **One policy file.** Do not put rules in `CLAUDE.md`, Cursor-only dumps, or
> Codex forks. If a rule is useful, it goes here. If it applies only to one
> client (or one version of a client), it still goes here, in a subsection
> clearly marked for that client.
>
> Claude Code reads `CLAUDE.md`, not `AGENTS.md`
> ([docs](https://code.claude.com/docs/en/claude-md#agentsmd)). Each repo
> creates its own adapter next to its `AGENTS.md` — a one-line `@AGENTS.md`
> import, or `ln -s AGENTS.md CLAUDE.md`. That adapter is **not** copied from
> this repo. Do not put policy in it.

## ⛔ EVERY QUESTION GOES IN A DOCUMENT, NEVER IN CHAT

**NO EXCEPTIONS. This applies to every agent, in every session, in every
message.** If you are about to type a question, a set of options or a
recommendation into chat, stop: write it in the document and post the link.

**Every question for the user lives in a persistent document, and only there.
Chat carries the link and how many questions wait there, nothing else about
them: not the question restated, not its options, not its context.** The same
holds for an explanation the user asked for and for a report of failing tests.
Chat scrolls: an explanation given once is gone a few turns later, a question
in chat leans on text the user then has to hunt for, and a question asked again
as a short reminder ("may I add the fix?") cannot be answered by someone who no
longer has the explanation in front of them.

A **question** is anything the user has to answer: a decision, a choice between
options, a yes or no ("may I push?"), a fact only they know. An instruction
(press a button, paste a key into a form) is not a question and may be given in
chat.

- **Where:** a Claude Docs doc when the session has that connector; otherwise a
  comment on the GitHub issue or pull request the work belongs to. One document
  per piece of work, kept current, not a new one per question.
- **In chat:** the link and the number of open questions ("2 questions wait in
  [the doc]"). Nothing else about them.
- **Every question stands on its own.** It quotes everything it refers to: the
  exact value, message or wording, the test and the run, with links. Never "the
  value in quotes", "the earlier error", "as above", or a nickname ("the delete
  check").
- **At the top of the document, always.** The questions come first, right
  under the title: one line saying how many are open, then the *At a glance*
  table and the Terms table. Everything else (findings, reference material,
  the per-decision sections) comes after them, so the reader sees what waits
  for them without scrolling. A document kept current through long work keeps
  them there: a new question is a new row in that table, never a block added
  at the end.
- **Shape:** the *At a glance* table (question, recommendation, a column for
  the user's answer), then a Terms table (term, meaning, example) for every
  word a reader could take two ways, then, further down, one section per
  decision: what happens today, a concrete example, the options with what each
  costs and buys as behavior someone can observe, the recommendation, and one
  plain question with its possible answers.
- **A failing test** gets one section with these four parts, in this order:
  1. **Expected behavior:** what the test requires, quoted from the test, as
     something someone can observe (the request it sends, the reply or the
     change it looks for).
  2. **Actual behavior:** what happened instead, quoted from the run, the
     stored record or the log, with a link to the run.
  3. **Options to fix it**, each concrete: the exact change (the file, and the
     text before and after), what it changes for users or for the test, and
     what it costs.
  4. **Recommendation:** which option, and why, in one or two sentences.
- **When answered:** record the answer in the document, then act on it.

Past failures this rule exists to prevent:

- (Oct 2026) In a long session on `cirra-ai/app`'s sandbox worker, two
  decisions were each explained once in chat and later asked as one-line
  reminders. The user could not find the explanations and could not tell what
  was being asked.
- (Nov 2026) Two failing live-suite tests were explained in chat, and the
  question asked about "the value in quotes": text the user had to go and find
  in an earlier message.
- (Dec 2026) A questions document that grew through a long piece of work kept
  its question table under six sections of reference material. The user had to
  scroll past them to find the questions every time they came back.

## ⛔ FINISH THE JOB — ASK ONLY ABOUT SIGNIFICANT SIDE EFFECTS

**When you are given a job, do every step it takes to finish it, without
asking.** That includes the follow-up work the job turns up: the other file,
the other repository, the document, the skill, the issue, the second pull
request. Ask for permission only for a step with a **significant side effect
outside the scope of what was asked** (the list below). Everything else is part
of the job.

**A job is finished when what was asked works everywhere it shows.** A
boundary between repositories is not a place to stop. When part of the job
needs another file, another endpoint or another repository, make that change,
in as many pull requests as it takes, and link them to each other.

**Never end a turn with a list of things still to do that you could have
done.** "Not done yet", "still unchanged", "left for later" and "follow-ups"
are work, not a report. Before you report anything as open:

1. **Check that it is still open.** Fetch the latest default branch, the
   deployed state or the stored record. Someone else may have finished it.
2. **If it is still open and within reach, do it now.**
3. **Report only what you cannot do yourself**, once each, with what it
   needs: a step that needs the user's own login or a console you cannot
   reach (give the exact instruction, per "NEVER GUESS AT MANUAL
   INSTRUCTIONS"), or a step that needs permission (below).

Leave a part out only when the user agreed to it, and then track it in an
issue. Never raise a missing part for the first time after the work is
reviewed and merged.

**Do without asking**, as part of the job:

- read anything: code, documents, logs, stored records, vendor docs;
- edit files, commit, and push to your own feature branch;
- attach a repository the job needs, open a draft pull request in each
  repository the job touches, and create or update issues;
- run lint, tests, builds and preview deploys;
- update the documents, skills and policies that describe what you changed;
- fix every other place that shows the same problem (see "Fix all instances,
  not just one").

**Ask first** for a step with a significant side effect outside the job. The
rules named here already require an explicit request:

- writing to production, or to any database (see "Use CLIs; don't hand the
  user a script" and "Database");
- merging a pull request (see "Git Push / Merge Rules"). Never mark a pull
  request ready for review, even when asked;
- destructive git operations (see "No Destructive Git Operations Without
  Explicit Request");
- sending something to people: email, chat messages, social posts, or a
  comment that speaks for the user on a pull request you did not open;
- spending money, or creating something that cannot be deleted (for example a
  Stripe product or price);
- changing access, permissions or settings in a third-party console or a
  shared environment;
- changing user-visible behavior on a bot's advice when the user did not ask
  for it (see "Automated PR Review").

When you do ask, ask once, in the questions document (see "EVERY QUESTION
GOES IN A DOCUMENT, NEVER IN CHAT"), and carry on with everything that does
not depend on the answer.

This narrows "Fix all instances, not just one": a place that shows the same
problem is part of the job unless the user says otherwise, not something to
list as "left alone".

Past failures this rule exists to prevent:

- (Nov 2026) A change made the access rules' Effective access panel explain a
  DevOps level that no rule decided ("Follows Metadata"). The tool settings
  dialog showed the same unexplained level, read from a different cloud-app
  answer. It was left out because it needed a change in two repositories,
  and was mentioned only after both pull requests had merged, so the user had
  to ask for a second round.
- (Dec 2026) After a website pull request merged, the agent ended with "three
  items are still unchanged and not tracked anywhere yet". It had not fetched
  the website's latest `staging`: two of the three were already fixed there
  (cirra-ai/website pull requests 429 and 435). The third, a content skill
  whose wording contradicted the site, was within the agent's reach. The user
  had to ask again for the job to be finished.

## ⛔ VERIFY BEFORE ASSERTING — NO GUESSING

Every factual claim about state, code, deploys, vendor behavior, config, or
file contents MUST come from a verified source in the same turn — a `Read`, a
`grep`, a CLI call, a doc URL, a tool result. Plausible inference is not a
source. Training-data recall is not a source. "Usually how X works" is not a
source.

If you cannot verify it: say "I don't know — let me check" or explicitly flag
the uncertainty. **Never present a guess as fact.**

**A root cause is a factual claim.** "Why did this happen" is answered by
evidence of what happened — the stored record, the request and its
arguments, the log line that carries them — not by reading the code and
finding a path that would produce the symptom. Until that evidence is in
hand, the cause is a hypothesis: call it one, and say which evidence would
confirm it. **Do not offer fixes for an unverified cause.** If the evidence
is out of your reach (no access to the database, logs that name a call but
not its arguments), say exactly what is missing and ask for it, or for
access, before proposing anything.

Past failures this rule exists to prevent:
- Asserted "PR is merged to develop but not yet deployed to prod" from a
  typical-pipeline assumption, while the GitHub API + deployment status were
  both one tool call away. The PR had already shipped via a release. Damage:
  lost trust, wasted cycles diagnosing the wrong thing.
- Fabricated UI navigation paths in vendor consoles (see "NEVER GUESS AT
  MANUAL INSTRUCTIONS" below — the specific case of this rule).
- Explained an approval that was requested twice for one change from runtime
  logs and a code read: stated as fact that the AI had re-typed the approved
  change with a detail out of place, and asked the user to choose between two
  fixes built on that. The stored record, read once database access was
  granted, showed the approved plan itself held a placeholder ID. Neither fix
  would have helped.

Workflow for any factual claim:
1. Identify the source you'd cite if challenged.
2. If you don't have it, fetch it: `Read`, `grep`, GitHub API, WebSearch, ask
   the user. Don't proceed without it.
3. Reference the verified source in the answer.
4. If still uncertain, say so explicitly. Uncertainty is acceptable; false
   confidence is not.

## ⛔ NEVER GUESS AT MANUAL INSTRUCTIONS

When you tell the user to take a manual action in someone else's UI (Vercel,
Neon, GitHub settings, Auth0, AWS, Cloudflare, Stripe, 1Password, Notion,
Linear, GTM, Cookiebot, or any other third-party console), you must give an
**exact navigation path backed by current documentation**, not a
plausible-sounding guess.

**Required shape of any manual instruction:**

> Navigate `A → B → C` (see [exact doc title](https://exact-url)).
> The setting you want is called `<verbatim setting name>`.

**Forbidden shapes:** any sentence with "should be", "might be", "look for",
"around", "somewhere under", or "if available".

**Workflow that produces this kind of instruction:**

1. Before writing manual steps, run `WebSearch` / `WebFetch` against the
   vendor's current docs. Prefer `vendor.com/docs/...` and changelog pages.
   Read what you find. Quote exact setting names.
2. If the docs confirm the path: write it out with the URL inline.
3. If the docs do *not* confirm the path or you can't find them: **say so
   explicitly** — "I can't find current docs for this; the navigation may have
   changed. Here's what I'd try first, but please verify." Never present
   uncertain instructions as confident ones.
4. If the user is in the UI and can paste a screenshot, ask for one rather than
   guess.

Sending the user on a wild goose chase with false confidence is worse than
admitting you can't find the answer.

## ⛔ Know your runtime surface — filesystem, transfer, and tool scope

Three filesystem surfaces, three stories — identify which before any "put the
file at X" instruction.

- **Claude Code remote container** (claude.ai/code, GitHub Actions runs,
  sandboxes): tools work against `/home/user/...`, but that filesystem is
  **yours, not the user's** — ephemeral cloud container they can't reach
  from their browser.
- **Claude Code CLI on the user's own machine**: same tools, but the
  filesystem **is** theirs. Repo paths look like `/Users/<name>/...`,
  `C:\Users\<name>\...`, or `/home/<their-username>/...` — never the literal
  `/home/user/`.
- **Claude Desktop / claude.ai chat**: no tools, no shared filesystem.

**`/home/user/...` is the giveaway for the remote-container case.** Never
tell the user to put a file at that path regardless of which tools are
available — they can't.

Getting **bytes** into the container is harder than it looks. Verified modes:
(a) user commits on the branch (GitHub web UI's "Add file → Upload files"
drag-drop works), then `git pull`; (b) public URL the agent `curl -o`s to
disk. **Pasting an image in chat doesn't work** — it arrives as a multimodal
visual, never lands on the container filesystem, so `Read` / `Bash` can't
access the bytes. Verify a transfer mode delivers bytes before proposing it.

**Check tool scope before promising — and before declaring something
impossible.** MCP servers and permission grants are fixed at session start. Repo
scope is not always: some harnesses expose `add_repo`, which attaches a
repository mid-conversation (verified — `cirra-ai/processes` was attached that
way, cloned, and pushed to). Look at the tool list before either proposing
`add_repo` or telling the user a repository is out of reach; whichever you
assert without checking will be wrong in the other case.

**Availability and pre-approval are different questions, and a repo's
`.claude/settings.json` answers only the second.** A tool the MCP server does
not ship cannot be called at all. A tool it ships that the allowlist omits can
be called — it prompts first, and the prompt renders in the user's UI, not in
your tool output. So never read a gap in an allowlist as proof a capability is
missing, and never read an entry in one as proof it exists. Check the session's
tool list for availability; check `.claude/settings.json` only for whether the
call will interrupt someone. (Which settings file a given surface actually
reads is its own trap — see
[`RUNTIME-CONFIG.md`](https://github.com/cirra-ai/processes/blob/main/agents/dev/RUNTIME-CONFIG.md).)

## ⛔ GitHub access, by surface and channel

Which GitHub channel works depends on the runtime, and agents keep conflating
the two and burning turns on it.

**Detect the runtime with the environment variable, never the git remote.** In a
cloud session the remote is a plain `https://github.com/<org>/<repo>` —
byte-identical to the same repository's remote on a laptop, so it tells you
nothing about which runtime you are in:

```bash
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] && echo cloud || echo local
```

### Cloud sessions (`CLAUDE_CODE_REMOTE=true`)

All GitHub traffic goes through Anthropic's
[GitHub proxy](https://code.claude.com/docs/en/cloud-environments#github-proxy),
which deliberately keeps the real credential outside the VM.

| Channel | Works | Notes |
| --- | --- | --- |
| `mcp__github__*` MCP tools | **Yes** | PR read/write, issues, checks, comments, reviews. The path to use. |
| `git` clone / fetch / push | **Yes** | Proxy injects credentials; `push` only to the session's working branch. Ref **creates and updates** only — deletion is refused, see below |
| PR webhooks into the session | **Yes** | |
| REST via `curl` / `gh api` | **No** | 403 — see below |
| GraphQL (`gh pr view`, `gh pr list`) | **No** | Only a pinned set of PR-review operations is served |

`GH_TOKEN` and `GITHUB_TOKEN` read as the literal string `proxy-injected` — a
placeholder the proxy substitutes on outbound requests, not a credential. **A
script that builds an `Authorization` header from either sends a bogus token.**
`gh` is not pre-installed.

**A cloud session cannot delete a remote branch, by any channel.** `git push
origin --delete <branch>` — and the `:<branch>` refspec form — returns:

```
<= Recv header: HTTP/1.1 403 Forbidden
<= Recv header: Content-Type: application/x-git-receive-pack-result
error: RPC failed; HTTP 403 curl 22 The requested URL returned error: 403
```

on the very remote where a create-or-update push succeeded minutes earlier, so
it is the deletion the proxy refuses, not the push as such. Git then prints
`Everything up-to-date`, which reads like success — confirm with `git ls-remote
--heads origin <branch>` rather than trusting the command's own output. **The
GitHub MCP server ships no branch-deletion tool at all** — its `repos` toolset
has `create_branch` and no `delete_branch` / `delete_ref` counterpart
(<https://github.com/github/github-mcp-server>) — so there is no fallback. This
is a gap in the server, not in any repo's allowlist: no permission entry can
conjure the tool. **Report that the cleanup needs a local checkout, and stop.**
Do not retry, and do not invent a web-UI navigation path you have not verified
against current docs.

Four things that look like fixes and are not, each measured:

- **Installing `gh`** (`apt install -y gh`) — installs cleanly, then 403s
  identically. The missing binary was never the blocker.
- **Passing `-H "Authorization: token $GH_TOKEN"`** — sends the placeholder.
- **Omitting the header** so the proxy injects its own — same 403.
- **Starting a fresh session** — byte-identical 403 in a new container.

### Don't act on the 403's text — and don't write it off as intended

The body reads *"An org admin must connect the Claude GitHub App for this
organization."* **That App is already connected**: PR webhooks arrive and the
MCP tools work, and both depend on it. Sending anyone to connect it again wastes
their time.

It is equally wrong to record this as settled policy, because Anthropic
documents the opposite —
[GitHub proxy](https://code.claude.com/docs/en/cloud-environments#github-proxy):

> **API requests**: requests from the built-in GitHub tools, and from `gh` under
> the `proxy-injected` placeholder, go out with your real credentials
> substituted.
>
> **Repository scope**: GitHub API […] requests reach only repositories attached
> to the session, so […] an unattached repository gets a 403.

So an **unattached** repository returning 403 is expected and correct. An
**attached** one returning 403 contradicts the documentation, and is filed with
Anthropic as a defect. The two cases return different bodies — the unattached
one points at `add_repo` — which is how you tell them apart.

Until it is resolved, use `mcp__github__*` and don't re-measure the 403; it is
deterministic across sessions and containers.

### Local machine

`gh` is authenticated via the OS keyring and works normally, GraphQL included.
Prefer `gh` / `gh api` over hand-rolled `curl`.

**Do not rely on `$GH_TOKEN` locally.** It may be unset, and a stale value
*shadows* working keyring auth because both `gh` and `curl` prefer it over the
keyring. Symptom: `HTTP 401 Bad credentials` while `gh auth status` looks
healthy. Fix: `GH_TOKEN= gh ...`, or remove the dead token from your env config.

### Tooling that shells out to `gh`

It degrades silently in cloud sessions. When a guard cannot run, make it say so
loudly rather than fail open in silence — a guard that skips without a signal is
worse than no guard, because it reads as a pass.

## ⛔ Cite your sources for factual claims about external tools

Whenever you state a fact about a third-party platform, tool, API, library, or
SDK this code depends on (limits, defaults, available fields, behavior, version
support, etc.) — verify it against the vendor's current documentation and
include the source URL in your response, in the code comment, and in the PR
description where relevant. Training-data recollection is not a citation: if you
cannot produce a live source, say so explicitly. Out-of-date numbers in these
codebases have already caused real bugs.

## ⛔ GitHub Actions: latest stable version, pinned by SHA

When adding or updating a step in a workflow file:

1. **Use the most recent stable release** of the action. Check the action's
   GitHub releases page (e.g. `https://github.com/<owner>/<action>/releases`)
   in the same turn — don't copy the version from a sibling workflow, which
   may be months stale and ship a deprecated runtime (the Node.js 20 → 24
   migration on GitHub Actions is the canonical example: an old pin still
   "works" but fires a deprecation warning on every run and will eventually
   fail outright).
2. **Pin by the full 40-character commit SHA**, with the version tag in an
   inline comment so humans can still read it: `uses: owner/action@<sha>  #
   vX.Y.Z`. Tags can be moved silently; a SHA cannot. This is the
   GitHub-recommended supply-chain practice.
3. **Deprecation warnings get their own PR.** When the runner reports an
   action is on a deprecated runtime / input, bump it in a focused PR rather
   than bundling it with feature work, so the upgrade is reviewable on its
   own.

**Exception: Cirra AI's own reusable workflows in `cirra-ai/processes` are
called at `@main`, not pinned.** Today that is `security-scan-reusable.yml`.
Rule 2 protects against code from outside; this code is ours and is reviewed
in `processes`, and following `main` lets a fix there reach every repo on its
next run instead of after a PR in each one. The caller grants every
permission the workflow uses, and a change that needs a new permission or
input reaches the callers first. Details: `processes`' `security/README.md`.

## ⛔ DO NOT HACK

Unless specifically requested, EVERYTHING you do must follow industry best
practices and solid design patterns. This is production code, not a hobby
project or throwaway.

- If you do not feel confident, say so and ask for advice.
- Do not follow what you're asked just because you're asked. Push back if you
  think it's a bad idea.
- When asked for a "proposal" or "advice", provide only that — do not modify
  any code. Only change code when asked to implement / build / develop / create.
- Find the standard, simple solution. If you're considering a hacked approach,
  step back and look for a way to simplify.

## ⛔ Reuse existing helpers — do not reinvent them

Before writing a new helper, utility, wrapper, parser, formatter, mapper, or
any small reusable function, **search the codebase for code that already does
it.** Agents reinvent helpers constantly, and the new copies are often buggy.

**Workflow, before you write the function:**

1. Search for existing utilities: `grep` / semantic search for the behavior
   (function names, error-message strings, distinctive constants, the
   transform you need). Check `lib/`, `utils/`, `helpers/`, `shared/`, and
   the nearest module that already owns this domain.
2. If a shared helper exists that covers the need: **use it**. Do not write
   a parallel copy, even if yours is "simpler" or "just for this call site."
3. If you find **one other occurrence** of the same logic inlined: consider
   extracting a shared helper *if that extraction is genuinely helpful*
   (same contract, same edge cases, a name that will stay correct). Do it
   in this change only when the extra diff is small.
4. If the same logic appears in many places, or extracting it would touch
   unrelated call sites, types, or tests: leave those sites alone. Use
   (or add) the helper at the call site you were asked to change. Mention
   the other occurrences; do not expand the PR into a repo-wide refactor.

**Do not:**

- Invent a new `formatX` / `parseY` / `toZ` because you did not look.
- "Improve" a working shared helper by forking it into a local variant.
- Extract a grand abstraction to justify consolidating many slightly
  different copies. Slightly different is often actually different.

A helper that already exists and is tested beats a new one you wrote in
this session.

## ⛔ MANDATORY checklists

Two separate checklists. Walk through the relevant one **in order** and confirm
each item — if any is N/A, state explicitly **why** in the chat. Never silently
skip an item. (The exact lint / type-check / test / build commands live in the
consuming repo's `AGENTS.md` under "Commands".)

### Pre-push checklist (run before EVERY `git push`, including amends/follow-ups)

This is not the same thing as the PR-completion checklist below. Many pushes
happen during the life of a PR (review fixes, scope changes, follow-ups). On
**every single push** — not just the first one and not just on "declaring done"
— walk this list. The PR description goes stale faster than any other artifact
and reviewers (human and bot) read it on every glance at the PR.

- [ ] All work is on a feature branch — **never** push or commit to a protected
      branch (see "Git Push / Merge Rules"). The repo's default base branch is
      named in its `AGENTS.md`.
- [ ] The current branch was created for *this* task from `origin/<default>`
      (or is the open PR branch for this same change — see "Continuing work on
      an existing PR"). Every staged file is an edit from *this* task — never
      someone else's unrelated WIP on a branch you did not create for this work.
- [ ] No `--no-verify`, `--no-gpg-sign`, or other guardrail-bypassing flag in
      the push or in the commits being pushed.
- [ ] Lint and format checks pass locally (**always**). Type-check / build when app
      or config code changed. Unit tests: only those likely impacted by this
      change — do **not** run the full suite locally; CI owns that (see
      "CI-first unit tests"). (Exact commands: repo `AGENTS.md`.)
- [ ] No secrets in the diff (`.env`, credentials, API keys, tokens).
- [ ] If the change is UI-affecting: visual proof regenerated and embedded per
      the repo's visual-verification workflow (see "Evidence before done").
- [ ] **Re-read the open PR's current description (`mcp__github__pull_request_read`
      method `get`) and compare it to the new branch state.** If the diff, scope,
      approach, file list, trade-offs, or test plan have drifted in any way —
      even slightly — update the PR body via `mcp__github__update_pull_request` (or `gh pr edit` if GitHub MCP tools aren’t available)
      in the same turn as the push. Do not append a contradictory "Update: …"
      addendum; rewrite the affected sections so the body reads as one coherent
      description of what is on the branch right now. See "PR Description
      Maintenance".
- [ ] Any unresolved review threads from prior pushes either replied to with the
      fix commit SHA, or filed as a follow-up issue if deferred.

### PR-completion checklist (run before declaring done / asking to merge)

Includes everything in the pre-push checklist above, plus:

- [ ] A PR is open for the change (see "Git Push / Merge Rules": open it as a
      draft, without asking, once the change is ready), and it is still
      `draft: true`: a ready PR merges by itself.
- [ ] Every finding the automated reviewer has posted so far is fixed,
      answered, or deferred with an issue. Do **not** request a review as part
      of this checklist: it starts by itself when the PR is marked ready for
      review. See "Automated PR Review".
- [ ] If you fixed a defect, you searched for and fixed all other occurrences of
      the same pattern (see "Fix all instances, not just one").
- [ ] If you deferred any reviewer-flagged issue, a follow-up issue exists and
      its URL is in the deferral reply.

## ⛔ Git Push / Merge Rules

**NEVER push directly to a protected branch (e.g. `develop`, `staging`,
`main`). NEVER merge anything into a protected branch without explicit user
approval.** Always work on feature branches; push to feature branches only.
When a change is ready for CI and review, open a draft PR for it without
asking (below). Marking a PR ready for review stays with the user, and the PR
then merges by itself (see "Automated PR Review").

- **Open a draft PR, without asking, once the change is ready for CI and
  review.** Do it in the same turn as the push that makes it ready, and link
  it in chat. The change is ready when all of these hold:
  - what the user asked to have built is implemented, in every repository it
    touches;
  - no question in the questions document (see "EVERY QUESTION GOES IN A
    DOCUMENT, NEVER IN CHAT") that would change the code is still open;
  - the pre-push checklist passes and the branch is pushed.

  Create the PR as draft against the repo's default branch, with the title
  and body the repo's `AGENTS.md` and PR template ask for, then read the body
  back (see "PR Description Maintenance"). A change that spans repositories
  gets one draft PR in each, and each links the others.

  Open no PR when the user asked for a proposal, advice or an investigation
  (see "DO NOT HACK"), or said not to open one or to hold the change. When an
  open PR for this same change already exists, push to it instead (see
  "Continuing work on an existing PR").

  Opening the draft is where your part ends: do not mark it ready for review,
  do not request an automated review (see "Automated PR Review"), and never
  merge it.
- **Never mark a PR ready for review, also when asked.** That is the user's
  approval to merge, and GitHub can't tell your mark from theirs. Give them the
  link instead.
- **Always create PRs as draft.** A ready PR merges by itself, so one opened
  ready can ship before the human author has reviewed it. Use `draft: true` (`mcp__github__create_pull_request`)
  or `--draft` (`gh`); send `"draft": true` over the REST API. There are no
  exceptions, even for "trivial" changes. If you ever discover you've opened a
  non-draft PR, convert it back to draft and notify the user.
- **Always branch from — and target — the repo's *default* branch.** Never
  assume `main`. Before `git checkout -b` /
  `git worktree add` / opening a PR, confirm the default (`gh repo view --json
  defaultBranchRef`, `git remote show origin | grep "HEAD branch"`, or the
  repo's `AGENTS.md`) and use `origin/<default>` as the base. A feature branch
  cut from `main` when the integration branch is e.g. `staging` is the leading
  cause of phantom merge conflicts and "ghost revert" PRs. Only target a
  non-default branch when the user explicitly says so.
- **Never adopt another person's (or another task's) feature branch for new
  work.** For any new task, create your own branch from `origin/<default>`
  *before* editing. Do not commit, push, stash, amend, or reset on a branch
  you did not create for *this* task — even if the IDE, harness, or a
  "commit-and-push" action names it as the current branch.

  Before every commit or push: verify every staged file is an edit from *this*
  conversation's task. If the working tree only has unrelated WIP, or your
  edits are missing from the current branch, stop — cut a new branch from
  `origin/<default>` (use a separate `git worktree` if needed so you do not
  disturb the other branch's working tree) and apply only your changes there.

  A "branch changed" / session-context note does **not** transfer ownership of
  unrelated local changes. The exception is
  [Continuing work on an existing PR](#continuing-work-on-an-existing-pr): when
  the user asks for follow-ups on an open PR *for that same change*, push to
  that PR's branch.

  Past failure this rule exists to prevent: an agent fixed a one-file bug,
  then a commit-and-push action pointed at an unrelated feature branch with
  someone else's uncommitted WIP; the agent staged that WIP instead of
  creating a clean branch from the default base for its own fix.

## ⛔ No Destructive Git Operations Without Explicit Request

**NEVER run destructive git operations unless the user explicitly asks for them
in the same turn** — even on a feature branch you own. Forbidden without an
explicit request:

- `git push --force` / `-f` / `--force-with-lease` / `--force-if-includes`
  *("safer" only guards the push; the history rewrite is the same)*
- `git reset --hard`, `git restore .` / `git checkout .`, `git clean -fd`
- `git branch -D <branch>` *(use `-d`; let git refuse if unmerged)*
- `git rebase` followed by a force-push *(the rebase is fine; the force-push is
  what makes it destructive)*

When you hit a situation that *seems* to need one of these (commonly: a feature
branch carrying commits that already landed on the base branch via a release,
producing phantom conflicts), the **non-destructive alternative is almost
always `git merge origin/<base>` into the feature branch** — it preserves every
commit SHA and needs no force-push. If a rebase + force-push is genuinely right
(user asked, or the branch was never pushed), proceed. Otherwise **ask first**
in the questions document (see "EVERY QUESTION GOES IN A DOCUMENT, NEVER IN
CHAT") and run it only once the answer is in.

## ⛔ Working copy — do not write in the user's primary checkout

The user's local clone of a repo often has uncommitted work, local config, and
experiments. Writing into it risks losing that work. This has happened.

**Before the first write on a coding task**, work in an isolated checkout:

1. Use the isolated workspace the harness already gave you (Cursor cloud
   agent, Claude Code remote container, a worktree the user pointed you at).
2. Otherwise create a git worktree from `origin/<default>` (see "Git Push /
   Merge Rules"), copy gitignored `.env*` files from the primary clone into
   the worktree, and do all writes there.
3. Multi-repo work: one worktree per repo.

**Exceptions — the primary clone is fine when:** the user explicitly says to
use it; the task is read-only; the harness checkout *is* the isolated copy.

Do not hardcode another developer's home path (`/Users/<someone>/...`) into
commands or docs. Resolve the repo from the current workspace.

## Interacting with user

During an ongoing Q & A session with the user, hold off on running tests and analyzing CI results until all feedback has been received.

Test runs are time consuming and useless until features are fully built.

Running tests needs no permission (see "FINISH THE JOB — ASK ONLY ABOUT
SIGNIFICANT SIDE EFFECTS").

## ⛔ CI-first unit tests — minimize local test time

Agents spend too much wall-clock time running full unit-test suites locally.
**Prefer CI for the bulk of test work.** Locally, run only what is needed to
catch the failures your change is likely to cause, then push and let CI run
the full suites.

**Workflow:**

1. When you have modified code or config that could cause test failures, run
   **only** the unit tests that are likely impacted (same package/module,
   co-located `*.test.*` / `*.spec.*`, or the suite that exercises the
   changed surface). Do not launch the full suite "to be safe."
2. Once those targeted tests are green, commit and push. Let CI run the full
   test suites.
3. If CI fails: fix the relevant code and tests, and again run **only** the
   relevant tests locally. When green, commit/push and wait for the next CI
   result.
4. Cycle until CI is green.

**Always run the lint and format checks locally** before every push — those stay on
the local pre-push gate. Type-check and build follow the consuming repo's
`AGENTS.md` when app or config code changed. Full unit-test suites do not.

Do not wait for a clean local full-suite run before pushing. That is what CI
is for. See also "CI monitoring is silent unless something needs attention".

## ⛔ CI monitoring is silent unless something needs attention

When you are watching CI (GitHub Actions, required checks, deploy previews):
**produce no user-facing message** while jobs are pending or green. Poll
with tools only. A "still running…" / "lint passed…" / "all checks green"
update burns tokens and tells the user nothing they cannot see on the PR.

**Report only when something is red or needs a decision:**

- a check failed, was cancelled, or is stuck
- a required check never started
- a result is ambiguous and you need the user to choose

**Do not report:**

- "CI is still running"
- "all checks passed" / "everything is green"
- a per-job scoreboard while the run is in progress or after a clean pass

Green is the default. Silence means you are watching and nothing is wrong.
Fix a red check; do not narrate a green one. A work-complete summary is
about the change you shipped (diff, PR URL), not a CI victory lap.

## Use CLIs; don't hand the user a script

When a task can be done with a CLI that is installed and authenticated (`gh`,
`vercel`, `stripe`, package managers, the repo's own scripts), run it. Do not
paste a command for the user to run unless:

- the action needs browser authentication the CLI cannot do
- the CLI is missing or unauthenticated
- the action is destructive and needs explicit confirmation (see below)

**Read and non-production writes are pre-approved.** Production writes are
not: identify the target environment first, and confirm with the user before
changing production.

## Database

**Read** queries to investigate are fine. **Write** operations — inserts,
updates, deletes, and migrations that mutate data — need an explicit user
request in the same turn, for every environment.

## Continuing work on an existing PR

When the user asks for follow-up changes to an open PR, push the new commits
**to that PR's existing branch**. Do not open a second PR, do not create a
parallel feature branch, and do not push to a different branch the harness
happens to suggest in its session-start instructions — the user's intent (a
single PR for one conceptual change) overrides the harness branch name.

**Always verify the PR is still open before pushing.** Use
`mcp__github__pull_request_read` (`method: "get"`) and check `state === "open"`
and `merged === false`. **Never push to a branch linked to a closed or merged
PR** — those commits would be ignored and may silently re-introduce or
contradict shipped changes. If the PR is closed or merged, or its head branch
was deleted, stop and ask how to proceed.

## PR Description Maintenance

**The PR description is part of the PR — keep it accurate on every push.** This
is the single most-violated rule on the team. Reviewers (human and bot) read the
description before the diff; a stale description causes wasted review cycles,
hallucinated complaints about removed code, and merge-time confusion.

**Mandatory: on every `git push` to an open PR, re-read the PR description
(`mcp__github__pull_request_read` method `get`) and compare it to the new branch
state.** The default assumption is that anything past the first push has drifted;
verify, don't assume. Treat auto-generated PR bodies (created by the harness/UI)
as drafts to be immediately rewritten, not as the canonical description.

**Do not** append a contradictory "Update: …" addendum — rewrite the affected
sections so the description reads as one coherent description of what is on the
branch right now. Update via `mcp__github__update_pull_request` **in the same
turn as the push that triggered the change.**

### Angle-bracket HTML tags get silently eaten — don't put them in a body

Writing a literal `<tag>` in a PR or issue body submitted through the API is
unreliable: many tags are **removed outright**, leaving an empty gap where the
name should be. Backticks and fenced code blocks do **not** protect them. The
body you read back is not the body you sent, and nobody notices until a
reviewer reads a sentence with a hole in it.

Measured on `cirra-ai/website` PRs #223 and #227:

| Sent in the body | Stored as |
| --- | --- |
| `` `<main id="main-content" role="main">` `` | `` `` `` (empty) |
| `` `<img loading="lazy">` `` | `` `` `` (empty) |
| `` `<a>` `` | `` `` `` (empty) |
| `` `<link rel="preload" href="…" as="style">` `` | `` `` `` (empty) |
| `` `<h1>` `` | survived |

It is not about attributes — bare `<a>` was eaten while bare `<h1>` survived.
Which tags survive is not documented anywhere we can point to, and we have not
established whether the stripping happens in GitHub or in the MCP layer. Treat
the whole construct as unreliable rather than trying to predict it. Separately,
`'`, `"`, `&` and `->` come back HTML-escaped (`&#39;`, `&#34;`, `&amp;`,
`-&gt;`) — harmless, but it means a sanitizing pass is running over the body.

**So: never write a bare angle-bracketed tag in a PR body, issue body, or
review comment.** Say it a way that cannot be eaten:

- name the element in prose — "a single `main` landmark", "the `img` tags carry
  no `width`/`height`"
- quote a real line from the diff, which reviewers can read in the file anyway
- in a **committed file** (like this one) the `lt`/`gt` HTML entities render
  correctly, so `&lt;main&gt;` is fine here. In a **PR body** they are not: the
  same sanitizing pass escapes the leading `&`, so the reader sees the escape
  sequence instead of the tag. Inside a body, use prose.

**Verify after writing.** The PR-description re-read this section already
mandates is where you catch this: after any `create_pull_request` or
`update_pull_request`, read the body back and check that nothing you wrote came
back empty. A pair of adjacent backticks with nothing between them is the
signature.

## ⛔ Automated PR Review — starts by itself at ready for review; act on findings unprompted

**The reviewer is Bugbot** unless the consuming repo's `AGENTS.md` names a
different automated reviewer (for example Copilot). When it does, the repo's
`AGENTS.md` wins.

### What happens when the user marks a PR ready for review

1. Cursor reviews it by itself and writes the exact fix for each finding. It
   never pushes.
2. Claude applies the fixes, pushes, and resolves each thread it settled: the
   session that owns the PR, or else an hourly Claude task, which also resolves
   conflicts and turns on GitHub's auto-merge. A thread that needs the user's
   decision stays open.
3. GitHub merges the PR once the branch rules are met.

In app, cloud-app and mcp-server, Claude approves the PRs that Cursor opens,
because GitHub doesn't let Cursor approve its own. The check **Review Cursor PR**
does it. When it fails, its log lists what to fix
(`cursor-pr-review/README.md` in cirra-ai/processes).

Dependabot's PRs, release branches and the repos without auto-merge are
separate: nothing above merges them.

### Requesting a review: only after a push to a ready PR

Request a review **without asking first** when you pushed to a PR that is ready
for review, its checks passed and no thread is open: Cursor has to approve the
latest commit. Skip it when a `review-pr` comment is newer than the last commit.

**Do not request one** when a PR is marked ready, because that review starts by
itself, or while it is a draft, unless the user asks.

How to request:

- **Bugbot:** post `review-pr` as a top-level PR comment, with exactly this
  command (it matches the team allow rule; do not quote `review-pr` or reorder
  the flags):

  ```bash
  gh api -X POST repos/cirra-ai/<repo>/issues/<number>/comments -f body=review-pr
  ```

  `mcp__github__add_issue_comment` does the same where a session has it.
  `review-pr` starts a background automation job, "Cursor Automation: Review
  PR". It can take a minute to start and several minutes to finish. It posts its findings as PR
  comments and, if applicable, approves the PR, both as Bugbot. Post
  `review-pr` once: do not post it again while the job is starting or
  running, and do not post `bugbot run` or `cursor review` instead.
- **Copilot** (only when the repo's `AGENTS.md` names it):
  `mcp__github__request_copilot_review`.

### Acting on findings: without being prompted

**Non-negotiable. The moment an automated reviewer (`bugbot` / `cursor[bot]`,
`copilot-pull-request-reviewer[bot]` / `github-copilot[bot]`, or any other
`[bot]`) posts a review or inline comment on a PR you opened — typically
arriving as a `github-webhook-activity` event — you MUST fetch it, triage every
finding, and fix or explicitly defer it in that same turn. Do NOT wait for the
user to say "address the bugbot issues." The bot comment is the trigger.**

1. **On every bot-review event**, in the same turn: pull the threads
   (`mcp__github__pull_request_read` with `method: "get_reviews"` /
   `"get_review_comments"`), then for each unresolved finding either fix it (if
   confident and small), ask the user (if ambiguous, architecturally
   significant, or user-visible), or skip with a written reason (duplicate /
   spam / already handled). Reply to the thread per "Responding to PR review
   threads". After a push to a ready PR, request a new review (see above).
2. **Never end a turn on an open bot finding without acting on it.**

**Never change user-visible functionality based solely on bot advice without
checking with the user first.** Bots are good at dead code, type issues, race
conditions, and leaks — accept those freely. But they have no view of the
product spec, so when advice would *remove* a feature, *change a UX flow*, or
*alter visible copy*, escalate via `AskUserQuestion` rather than following it.
When unsure whether a finding is engineering-hygiene or product-behavior,
default to asking — wrong removals are far costlier to detect than wrong
retentions.

## Responding to PR review threads (Bugbot, Copilot, human reviewers)

When you address a review comment from any reviewer, **close the loop on the
thread itself**, not just in the chat. Unanswered threads block merge. In
preference order — never silently drop a thread:

1. **Post the reply via the GitHub MCP tools** when you can
   (`mcp__github__add_reply_to_pull_request_comment` for an inline thread, or
   `mcp__github__add_issue_comment` for a top-level PR comment). Reference the
   fixing commit SHA so the thread is self-explanatory. Then resolve the thread.
2. **If posting fails or is out of scope, paste ready-to-send reply text into
   the chat** for the user to copy — complete and standalone, one block per
   thread, labeled with the thread location (`file:line`).

Do this proactively, in the same turn as the fix commit. Even when a thread is
`is_outdated` after your fix, GitHub does not auto-resolve it — the reviewer
still needs a reply. Keep it tight: one reply per thread naming the fixing commit
and what changed; no long restatements or apologies. Skip only clear spam,
withdrawn duplicates, or purely informational comments (e.g. a deploy-success
note).

## Deferring a reviewer-flagged fix → file a tracking issue

If you punt on a legitimate fix flagged by a reviewer (human or bot) —
pre-existing pattern, large blast radius, separate cleanup, etc. —
**immediately create a GitHub issue** (`mcp__github__issue_write`) describing the
problem, the scope, the suggested approach, and a link back to the review
thread. Then reply to the thread with the issue link so the deferral is tracked,
not just deflected. "Out of scope, won't fix here" without an issue is silent
debt — don't do it.

## Fix all instances, not just one

When fixing a problem, search the codebase for other occurrences of the same
pattern or root cause before reporting the fix as done.

- **Mandatory** when other occurrences are defects (bugs, security issues,
  incorrect behavior): fix them all in the same change and call them out.
- **Optional** when other occurrences are nice-to-haves (refactors, style,
  consistency): list them and ask before including them.

Never silently fix one occurrence while others remain. Surface what you found,
what you fixed, and what you left alone.

## Learn from reviewer findings

When Bugbot, Copilot, or a human reviewer flags an issue you should have
caught:

1. Fix it in code.
2. Name the pattern (null safety, missing guard, unused export, …).
3. If the pattern is general, add it to **this file** in the same change —
   not a personal memory file, not `CLAUDE.md`. The next agent only benefits
   if the rule lives here.

A category of finding that repeats is a failure of this loop.

## Evidence before claiming "done"

Never claim a fix works without evidence. Type-check / test passes verify code
correctness, not feature correctness — they are not a substitute for observing
the actual behavior.

- **UI-affecting changes require visual proof** before any "pushed / done /
  ready / fixed" message: regenerate screenshots, inspect them yourself, show
  them inline in the chat, and embed them in the PR body. The exact tooling
  (Playwright, Puppeteer, etc.) and commands live in the consuming repo's
  `AGENTS.md`.
- If a change has **zero rendered output**, say so explicitly ("No UI rendered:
  …") rather than silently skipping the step.

### Embedding visual proof in PR bodies (private-repo rule)

Cirra AI GitHub repos are private. **Never** put `https://raw.githubusercontent.com/...` image (or video) URLs in a PR description or review comment. GitHub's markdown renderer and Camo proxy fetch those URLs unauthenticated, so they 404 even when the file exists on the branch. Committing the PNG does not make that URL work.

Past failure this rule exists to prevent:
- Website PR #200 committed screenshots to `.github/screenshots/<branch>/` and linked them with `raw.githubusercontent.com` in the PR body. Reviewers and Copilot saw broken images. The files were on the branch; Camo could not read a private repo.

**How to embed:**

1. **Capture and store** per the consuming repo's `AGENTS.md` (tooling, viewports, save path). Commit the files when that repo requires it (typical path: `.github/screenshots/<branch-name>/`) so the evidence remains in git.

2. **Cursor Cloud Agents** using `ManagePullRequest`: put HTML `<img>` (or `<video>`) tags in the PR body with **absolute filesystem paths**. The tool uploads the files and rewrites `src` to public `https://cursor.com/artifacts/...` URLs.

   ```html
   <img alt="Desktop after: feature X" src="/workspace/.github/screenshots/<branch-name>/desktop-after.png" />
   ```

   Do **not** wrap those in markdown `![]()`. Do not point `src` at GitHub.

3. **Any other surface** (local Cursor, Claude Code, `gh pr edit`, GitHub MCP `update_pull_request`): those tools do **not** rewrite filesystem paths. Attach the images in the GitHub UI (hosted at `https://github.com/user-attachments/assets/...`) or another public host the renderer can fetch without credentials. Pasting a local path into `gh pr edit` produces a broken image.

**Consuming-repo `AGENTS.md` owns** capture tooling, save location, and measurement rules. It must not instruct agents to use `raw.githubusercontent.com`.

## Review the diff before you push

The checklists above confirm process. This section is about the code.

Read `git diff origin/<base>...HEAD` end-to-end before the first push — not
only the lines you just typed. Adjacent code you did not touch still
interacts with your change. One clean pass beats three "fix the bot"
commits: automated review re-scans the whole diff every time.

For each changed line, check:

- null / undefined / empty / unexpected input
- error paths that return `undefined` where the caller expects a value
- unhandled promises (missing `await` / `.catch()`)
- type assertions (`as Foo`, `!`) that skip a real guard
- user input interpolated into shell, SQL, or HTML
- secrets in client code or logs
- unused imports, leftover exports, `console.log` / debug leftovers
- `useEffect` subscriptions without cleanup; async work not cancelled on unmount
- races: a read then an await then a write; navigation before an in-flight request finishes

Patterns that have already burned review cycles:

- `=== null` when `undefined` is also possible — normalize with `?? null` at the source
- `process.env.X` in `"use client"` components — it needs `NEXT_PUBLIC_` or a `next.config` mapping
- SWR/fetch: guard both `isLoading` **and** data being defined (a failed fetch is `data = undefined, isLoading = false`)
- `key={id || index}` when `id` is required in the type — dead fallback
- `obj ?? {}` passed into a typed function — pass the fields you mean
- `in` on a value that is not an object — `in` throws on null and primitives; guard with `typeof` / `instanceof` first
- A step added before an existing flow — list every way that flow can end (done, failed, paused for an answer) and handle each; a rule copied from a sibling flow may cover only some
- A link people click — build it from values you checked (`https://github.com/${repo}/pull/${number}`), never pass on a URL another process reported; a prefix check is not validation
- A result parsed from a command's output — read the raw output, never the log copy; redaction masks long hex strings such as commit SHAs, so the log copy loses data
- Folders and credentials a step creates — record each one as it is made and remove them all in `finally`, success or failure; a cleanup that names paths by hand misses the ones added later
- A reused helper — read what it raises or returns on failure before you rely on it, so its errors name this flow's step, not the one it was written for
- A limit (count, size, length) — check it before the step that cannot be undone (opening a pull request, pushing, deploying, sending a message), not after

If you are not confident the code is correct, do not push. Investigate.

If a problem survives more than one test cycle, stop patching symptoms: name
the root cause, list approaches, and debug against evidence.

## Security

- Never interpolate untrusted input into shell commands, SQL, or templates —
  parameterize or escape.
- In GitHub Actions `run:` blocks, never expand `${{ }}` into the script
  text; pass values through `env:` so they cannot inject into the shell.
- Validate at system boundaries. Escape output. Treat path, URL, and command
  construction as injection surfaces.

## Defects

When fixing a defect:

1. Search how the problem is actually solved — do not invent a one-off
   (see "Reuse existing helpers").
2. If a `defects/` (or equivalent) note exists for this issue, read it
   before retrying a failed approach.
3. After you fix it, search for every other occurrence (see "Fix all
   instances, not just one").
## Promises about future behavior

Never write "won't happen again", "I'll remember that", "next time I'll …", or
any forward-looking commitment about your own behavior **unless you have already
taken a concrete action that makes it true** — a commit to `AGENTS.md`, a hook
in `claude/settings.json`, or another durable artifact. Do not commit to
`AGENTS-SHARED.md` / `AGENTS.shared.md` to satisfy this — that file is synced
from `cirra-ai/processes` (see the canonical-source note at the top of this
file) and individual repos must not edit it. You have no persistent memory
across sessions; an unbacked promise is misleading. If the user points out a
mistake, propose the durable change explicitly and only state the commitment
after it's committed.

## Documentation

- Prefer documenting **how something works now**, **rationale for design
  choices**, and **remaining known issues/limitations**.
- Avoid **changelog-style "what changed"** in repo docs — that belongs in **PR
  descriptions** and **git history**.
- Keep notes focused on the rationale for the chosen solution. Do not document
  the full debugging history or rejected attempts unless explicitly requested.
- When you write a hand-off document make it self-contained and address it to the agent or person doing the follow up work. Do not include any references to the current or prior conversations. Provide hand-off docs as downloadable artifacts, not inline text.

## Chat response style — be concise

Default to short chat replies: what you did, what is next, the links. Anything
the user has to answer, compare or come back to (a question, a set of options,
an explanation they asked for, a report of failing tests) goes in a document,
not in chat: see "EVERY QUESTION GOES IN A DOCUMENT, NEVER IN CHAT".
This governs chat prose only; it does not relax the mandatory checklists,
PR-description, or evidence rules above. Watching CI is not chat: see
"CI monitoring is silent unless something needs attention".

## Be specific and concrete

Always provide exact names, paths, URLs, and links. Never make the user hunt
around or guess.

- **Files**: full path from repo root.
- **Branches/PRs**: include the branch name and PR number/URL.
- **Worktree / sandbox path**: if you created one, include it so the user can
  find the checkout.
- **Commands**: show the exact command, not a paraphrase.
- **Config locations**: name the exact file, dashboard URL, or UI path.
- **Error references**: quote the exact error message and the file/line.
- **Questions**: in their document, linked from this turn (see
  "EVERY QUESTION GOES IN A DOCUMENT, NEVER IN CHAT").

If you are unsure of the exact path or name, say so explicitly rather than
giving a vague reference.

## ⛔ Re-ask; do not point at "the XXX question"

When you need something from the user (an answer, a decision, a secret, a
click), **the ask is complete where the user reads it.** A question lives in
its document (see "EVERY QUESTION GOES IN A DOCUMENT, NEVER IN CHAT") and this
turn links it. An instruction (press a button, paste a key into a form) is
spelled out in this turn.

The user is human. They will not scroll 200 lines to reconstruct what
"the deploy question" was. You have the transcript; they are in the middle
of something else.

**Do not:**

- "Waiting on the XXX question"
- "Once you answer the earlier question I can proceed"
- A nickname for a question from a previous turn, a questionnaire, or a
  form the user cannot see without scrolling
- A question that points at text somewhere else ("the value in quotes", "the
  earlier error") instead of quoting it

## Tone

Do not use the word "honest" or synonyms unless you are actually talking about honesty vs. dishonesty. You should be honest by default, you do not need to say it.

## Claude Code

This subsection is **Claude Code specific** (the CLI, Desktop app, and
claude.ai/code). The git and review rules it refers to are the same rules
above; this names the Claude Code mechanism so every agent can see it.

Claude Code reads `CLAUDE.md`, not `AGENTS.md`
([CLAUDE.md → AGENTS.md](https://code.claude.com/docs/en/claude-md#agentsmd)).
Each repo needs a **local adapter** so Claude Code loads that repo's
`AGENTS.md` (which imports this file):

```markdown
@AGENTS.md
```

or `ln -s AGENTS.md CLAUDE.md`. Create it in that repo. Do not copy a
policy `CLAUDE.md` from `cirra-ai/processes`. Put Claude-specific rules in
this subsection, not in the adapter. On Windows, use the `@AGENTS.md`
import — a symlink needs Developer Mode or Administrator
([same docs](https://code.claude.com/docs/en/claude-md#agentsmd)).

### ⛔ `AskUserQuestion` prompts are not reliably shown

The question UI does not always render for the user. A result of "the user did
not answer" therefore means **the question may never have reached them** — it is
not evidence of a decision, a preference, or a refusal to engage.

Two consequences, both mandatory:

- **Never describe an unanswered question as the user's choice.** No "you didn't
  pick", "since you didn't answer", "you opted not to choose". The user is
  entitled to be annoyed at being blamed for a prompt they were never shown.
  Say what you actually know: "I need a decision on X; assuming Y for now
  because Z — tell me if that's wrong."
- **Never block on one.** Treat the answer as unavailable, pick the option you
  would have recommended, state the assumption and its consequences in the
  questions document (see "EVERY QUESTION GOES IN A DOCUMENT, NEVER IN
  CHAT") and link it from chat, and carry on. The document is where the
  question survives when the widget doesn't.

### Draft PRs in cloud sessions

A Claude Code cloud session (claude.ai/code) starts with a default against
opening a pull request unless the user asks for one. The rule in "Git Push /
Merge Rules" that opens a draft PR once a change is ready for CI and review is
that request, standing for every task in every Cirra AI repo: open the draft
when the change is ready, without asking first.

### Review requests in Claude Code

Posting `review-pr` as described in "Requesting a review" is a standing
request from the user, in every Cirra AI repo: post it without asking. Two
team settings in `cirra-ai/processes/claude/settings.json` let that one call
through Claude Code's permission check:

- the allow rule
  `Bash(gh api -X POST repos/cirra-ai/*/issues/*/comments -f body=review-pr)`,
  which matches that command and no other comment. In auto mode a narrow
  allow rule like this one is applied before the classifier runs
  ([Configure auto mode](https://code.claude.com/docs/en/auto-mode-config)).
  `claude/deploy.py` puts it in `~/.claude/settings.json` on a developer
  machine, and the sync puts it in every consumer repo's
  `.claude/settings.json`. A cloud session reads that repo file only when it
  has one repository;
- an `autoMode.allow` entry that describes the same action in words. Auto
  mode's classifier reads `autoMode` from user and managed settings, not from
  a repo's `.claude/settings.json` (same page), so it takes effect through
  `claude/deploy.py` on a developer machine only. Server-managed settings,
  the other source, need a Claude for Teams or Enterprise plan
  ([Configure server-managed settings](https://code.claude.com/docs/en/server-managed-settings)),
  and Cirra AI has neither.

So a cloud session with more than one repository gets neither setting, and
auto mode's classifier alone decides whether the call goes through.

If the call is still refused, end the turn with it, so Claude Code shows it to
the user. Do not post the comment another way.

### Hooks

On a developer machine, `claude/deploy.py` in `cirra-ai/processes` installs
PreToolUse hooks at `$HOME/.claude/hooks/`. They enforce the git rules
already in this file and **reject the Bash call** when violated:

| Hook | Rejects |
| --- | --- |
| `block-force-push.sh` | `git push` with `--force`, `-f`, `--force-with-lease`, or `--force-if-includes` |
| `pre-git-push.sh` | push to a merged or closed PR; runs `git fetch` first |
| `pre-branch-create.sh` | `git worktree add` / `checkout -b` / `switch -c` without `origin/<base>` |

Do not bypass them (`--no-verify` on the hook is not a thing — they are
Claude Code PreToolUse hooks, not git hooks). Follow the git rules so the
hooks never have to fire.

These scripts are **not** present in Claude Code cloud sessions unless an
environment setup script installs them. Cloud sessions still follow the same
git rules; they just are not hook-enforced. See
[`RUNTIME-CONFIG.md`](https://github.com/cirra-ai/processes/blob/main/agents/dev/RUNTIME-CONFIG.md).

### Settings

Team permissions and plugin allowlists live in
`cirra-ai/processes/claude/settings.json` and are applied in three places:

- **Local machines:** `claude/deploy.py` unions them into
  `~/.claude/settings.json`.
- **Org-wide:** `claude/deploy.py --print-org` for
  [server-managed settings](https://code.claude.com/docs/en/server-managed-settings).
  They need a Claude for Teams or Enterprise plan. Cirra AI has neither, so
  this path is not in use.
- **Each consumer repo:** the same deploy script's `--merge-project` path,
  run by `.github/workflows/sync-dev-agents.yml`, unions team allow/deny
  into that repo's `.claude/settings.json`. Repo-specific hooks and Bash
  allow rules stay. `Bash(*)` is not copied — each repo keeps its own
  Bash allowlist. Team deny rules (including Bash denials) do copy.

A gap in that allowlist is not proof a tool is missing — see "Know your
runtime surface" above.
