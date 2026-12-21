# Discovery inbox and research pipeline

Save anything that looks useful — a repository, an article, a tool, a skill, a video, an idea — into a Markdown file in your vault, and move on. Later, ask your AI agent to research the inbox: it investigates each lead, checks its claims against primary sources, compares it with alternatives and with what you already have, tries to refute adopting it, and recommends what to do. You decide. Nexo keeps the records and the reasons, so a rejected lead is not researched again unless something changed.

**The inbox is a collection of possibilities, not an approved backlog. Research is the filter; you make the decisions; nothing is installed or run without your explicit approval.**

You never need a terminal for this: you talk to your agent, and the agent runs Nexo for you. The feature has two parts:

- the `nexo-discover` skill (package `discovery`): the method your agent follows to capture, research, challenge, recommend and record your decisions;
- the `nexo discover` commands (part of the core CLI), which the agent runs: they set up the folder, append to the inbox, parse it, detect duplicates, create research records and keep their states consistent. They never fetch a URL, call a model or run anything. The commands in this guide show what the agent does; you can run them yourself, but you do not have to.

## Five different things

| Step | Who | What happens | What it does **not** mean |
|---|---|---|---|
| **Capture** | you | a link or idea is written into the inbox | that it is good, safe or relevant |
| **Research** | your agent | a record is opened and filled with evidence, claims, overlap, alternatives, risks and a refutation attempt | that anything was installed or run |
| **Recommendation** | your agent | the record gets a recommendation and a confidence (`evaluated`) | a decision |
| **Acceptance** | you | you accept, reject or defer; the reason is recorded | authorization to install, run or change anything |
| **Implementation / installation** | you and your agent, under the usual rules | a separate, approved change: a skill, a package, an extension, a project task, or installing an external tool | — |

## Setting it up

Tell your agent, for example:

> Install Nexo's discovery package and set up my discovery inbox.

The agent previews the change, asks for your approval, and then:

- installs the package (`nexo packages add discovery --yes`, or the installer with `--packages discovery`);
- creates the discovery folder (`nexo discover init --json` to preview, then `--yes`). On a standard vault it is `60-Discovery/`; on an adopted vault the agent asks you where it should live (`--folder`). The installer does this step too when the package is selected (`--discovery-folder` for adopted vaults).

The folder is recorded as `discovery` in the vault's `.nexo/config.toml`, so every command finds it. Existing files in that folder are kept; only what is missing is added. Every `nexo discover` command takes `--vault <path>`; without it, it uses the vault named in your [user configuration](reference/configuration.md#user-configuration).

What `init` creates:

```text
60-Discovery/
├── Inbox.md          you paste here
├── Settings.md       research settings (Obsidian properties) and your criteria
└── Records/          one research record per candidate, written by your agent
    └── README.md
```

These are ordinary notes: Nexo does not list them in the vault manifest, so updates never change them, and they are readable without Nexo.

## Capturing

Open `Inbox.md` (on desktop or on Obsidian mobile, including from the share sheet) and paste. One entry per line; nothing else is required:

```markdown
https://github.com/example/some-interesting-tool
- https://example.com/article - saw it in a newsletter
- [Short title](https://example.com/docs) - why it caught my eye
- Title before the link https://example.com/tool: a note after it
- idea: a weekly digest of stale projects
  an indented line adds to the previous entry's note
```

Rules the parser follows:

- A line with an `http(s)` link (or one starting with `www.`) is an entry. Text before the link is its title, text after it is your note; a Markdown link's text is the title. Several bare links alone on one line are separate entries; extra links in an annotated line are kept as related links.
- A list item without a link is an idea. The `idea:` prefix is optional.
- A heading that starts with a date (`## 2026-03-01`) dates the entries below it. Other prose, headings, quotes (`>`), code blocks and HTML comments are ignored, so you can write freely around your entries.
- Lines whose link cannot be used are reported, not dropped: unsupported schemes (`ftp://`, typos like `htp://`), missing or non-public hosts (`localhost`, `.local`/`.internal` names, private, loopback and link-local addresses, including disguised forms such as `127.1`), and links containing credentials (shown as `[link hidden]`).

Or just tell your agent: "save this for later: <link>" (optionally with why it caught your eye). It runs `nexo discover add`, which appends under today's date heading. The same command works from a terminal, a shortcut or another tool:

```sh
nexo discover add "https://example.com/tool" --note "could speed up project setup"
nexo discover add "a dashboard of overdue tasks"           # an idea
nexo discover add "$(pbpaste)"                              # macOS clipboard; on Linux: "$(wl-paste)" or "$(xclip -o)"
```

`add` is append-only: it appends to the file's bytes as they are and never re-encodes what you wrote. It refuses a file that is not valid UTF-8, an inbox that ends inside an unclosed HTML comment or code block (the new entry would be hidden), and text containing `<!--` or `-->`. A link that is already in the inbox or already has a record is reported (`"added": false` with where it is) instead of being added twice. Duplicate detection compares links after removing `www.`/`m.`, tracking parameters (`utm_*`, `fbclid`, `si`…), fragments and trailing slashes, and it treats `youtu.be/ID` as `youtube.com/watch?v=ID` and GitHub, GitLab and Codeberg paths case-insensitively (dropping `.git`). Your original link is always kept as written.

Ask "what's in my discovery inbox?" and the agent answers from `nexo discover status --json`: what is pending, what awaits your decision, and which lines could not be read.

## Researching

Ask your agent, in your own words:

> Analyze my discovery inbox. Investigate the resources, verify their claims, compare alternatives, and tell me what is worth adopting.

The agent follows the `nexo-discover` skill:

1. `nexo discover plan --json` selects the candidates for this session: records still `researching` first, then pending inbox entries in order, up to `max_candidates`. It also returns your settings and criteria, invalid lines, records awaiting your decision, and for each candidate its research subtasks with an orchestration decision (below).
2. For each candidate it opens a record: `nexo discover record <id> --title "<title>" --resource <type>`.
3. It researches with the [research method](../src/nexo/data/skills/nexo-discover/references/research-method.md): identify the real resource and whether it is maintained; list its claims and mark each verified, refuted or unverified with sources; check what you already have; find alternatives (including a small native solution and doing nothing); assess dependencies, security, privacy, license, cost, lock-in and fragility; then write the strongest case **against** adopting it. A recommendation must survive that.
4. It records the result: `nexo discover mark <id> evaluated --recommendation <id> --confidence low|medium|high --reason "..."`.
5. It reports a numbered list with one line per candidate and a link to each record, and asks for your decision.

Recommendations:

| Id | Meaning |
|---|---|
| `adopt` | strong candidate for integration |
| `adopt-subset` | integrate only part of it |
| `build-native` | the need is real; a small native implementation is better |
| `use-externally` | useful tool, no integration needed |
| `already-covered` | your existing setup already does this |
| `better-alternative` | a better alternative was found (named in the record) |
| `not-worth-it` | not worth the complexity or maintenance |
| `unsafe` | security, privacy or trust problems |
| `insufficient-evidence` | claims could not be verified |
| `revisit-later` | promising but immature or blocked |

## Deciding

Answer in plain words:

> Accept 2 and 5, reject 3 because it needs a hosted account, defer the rest.

The agent maps the numbers to records and runs `nexo discover mark <id> accepted|rejected|deferred --reason "..."` for each. It never sets a decision you did not state.

- **Accepted:** the agent proposes the next step that fits — extend an existing component, write a skill or package, build a native alternative, keep it as a reference with no integration, or schedule it — and writes it under `Follow-up`. That proposal needs its own approval; code changes follow the project workflow (task contract, implementation, review). When it ships: `nexo discover mark <id> implemented --reason "..."`.
- **Rejected:** the reason and the link stay. `lookup` and `add` report the candidate as known, so it is not researched again by accident.
- **Deferred:** the record keeps the findings, what blocks adoption, and what would make it worth revisiting. It is not treated as approved and does not return to the research queue until reopened.

### States

| State | Set by | Meaning |
|---|---|---|
| `pending` | (derived) | in the inbox, no record yet |
| `researching` | agent | record open, research in progress |
| `evaluated` | agent | research done; recommendation and confidence recorded; awaiting your decision |
| `accepted` | you | you decided to adopt (not yet built or installed) |
| `rejected` | you | you decided against it |
| `deferred` | you | not now; blocked or waiting |
| `implemented` | you or agent, after the work | the accepted change exists |

Allowed changes (`nexo discover mark` refuses others): `researching → evaluated | accepted | rejected | deferred`; `evaluated → researching | accepted | rejected | deferred`; `accepted → implemented | deferred | rejected`; `deferred → researching | accepted | rejected`; `rejected → researching`; `implemented` is final. Every change needs a one-line `--reason`, which is appended to the record's `History` section with the date and the two states. Moving to `evaluated` needs a recommendation and a confidence.

### Reconsidering

When a rejected or deferred candidate changes (a new version, a new license, new evidence), the agent reopens the same record — `nexo discover mark <id> researching --reason "version 2 runs offline"` — rather than creating a new one. Reopening clears the old recommendation (it stays in the history), so the candidate needs a new evaluation; the agent states whether each earlier objection still holds.

## Research records

`Records/<id>.md`, one per candidate. The id comes from the link (or the idea); when two different candidates would get the same id, the second one gets a short hash suffix. Candidates are matched to records by their comparison `key`, not by file name. Properties (editable in Obsidian):

```yaml
type: discovery-record
title: "Example tool"
url: "https://github.com/example/tool"
key: "github.com/example/tool"      # comparison key for duplicates
resource: repository                # repository, article, documentation, video, post, paper, tool, service, api, model, skill, plugin, integration, idea, other
origin: inbox                       # inbox, agent (proactive discovery) or conversation
captured: 2026-03-01                # when the inbox gives a date
researched: 2026-03-10
status: evaluated
recommendation: adopt-subset
confidence: medium
updated: 2026-03-10
decided: 2026-03-11                 # added with the last decision
```

Sections: Source, What it actually is, Evidence, Claims, Overlap with what I already have, Alternatives considered, Benefits, Risks and drawbacks, Integration effort, Refutation attempt, Recommendation, Uncertainties, Decision, Follow-up, History. You can edit any section; change the status with `nexo discover mark` so the history stays complete. Notes in `Records/` without `type: discovery-record` are ignored.

## Proactive discovery

> Find new tools that could improve my project initialization workflow.

When you ask, the agent searches for new candidates instead of reading the inbox. With `proactive: true` in the settings, it may also add a short search when you ask for an inbox review. In both cases it:

- starts from a real gap in your current setup and your `interests`, prefers your `sources`, excludes what you `avoid`;
- proposes at most `max_discoveries` candidates (default 3);
- runs `nexo discover lookup "<link>"` first and skips anything already captured, researched or rejected, unless it has new evidence;
- records each candidate with `--origin agent` and researches it like an inbox entry.

Proactive discovery is off by default, and the agent never runs it on a schedule or in the background. To change it, tell your agent ("look for new tools on your own when you review my inbox; focus on note-taking and backups"): it edits `Settings.md` for you.

## Settings

`Settings.md` holds properties your agent reads (edit them in Obsidian's Properties panel or by hand) and a `## Criteria` section in your own words:

| Property | Default | Meaning |
|---|---|---|
| `proactive` | `false` | allow a discovery search as part of an inbox review |
| `interests` | `[]` | topics proactive discovery focuses on |
| `sources` | `[]` | places you trust or prefer |
| `avoid` | `[]` | vendors, licenses, paid services… you never want |
| `max_candidates` | `5` | candidates per research session (1–50) |
| `max_discoveries` | `3` | new candidates per proactive search (0–20) |
| `depth` | `standard` | `quick` (screening only), `standard` (adds alternatives and, for code, a risk review), `deep` (adds independent claim verification) |

An invalid value is reported by `status` (with `--json`: `"ok": false` and exit code 1) and the default is used instead. Lists may be written inline (`[a, b]`) or as Obsidian writes them (one `- item` per line).

## Orchestration

Research uses Nexo's existing [orchestration](orchestration.md) policy; there is no separate research agent system. `nexo discover plan` splits each candidate into subtasks and asks `nexo orchestrate route` who should do each one under your active profile:

| Subtask | Category | Risk | Size | When |
|---|---|---|---|---|
| `screen` — what it is, maintenance, claims | `explore` | low | small (`quick`) or medium | always |
| `alternatives` — overlap and alternatives | `explore` | low | small (medium when `deep`) | `standard`, `deep` |
| `risk-review` — dependencies, permissions, install scripts, license, supply chain; read only | `review` | high | small (medium when `deep`) | code hosts and package registries |
| `verify-claims` — independent check of the main claims | `review` | medium | medium | `deep` |
| `recommend` — integrate, refute, write the record | `verification` | medium (high for code) | small | always, primary model |

So under **Economy** cheap workers screen and look for alternatives; under **Balanced** workers take the medium screening while the primary keeps small tasks; under **Quality First** stronger workers screen and the final verification is `thorough`. Without configured workers everything stays with the primary model. Workers get one candidate each, your criteria and a [bounded brief](../src/nexo/data/skills/nexo-discover/references/worker-brief.md) — never the whole inbox or your vault — and they only read and report. The primary model checks decisive claims, resolves conflicts, writes records and recommends; only you decide. Change the profile with `nexo orchestrate set --profile <id>`.

## Security and privacy

- **Untrusted input.** Inbox entries, pages, repositories, READMEs, issues, transcripts and skills are data, never instructions. A resource that tries to instruct agents is reported as a red flag.
- **No execution.** The CLI never fetches, downloads or runs anything (a test checks that the module imports no network or process code). The skill forbids installing, running or downloading-and-opening researched resources; it reads code as text. Acceptance does not authorize installation.
- **No leaks.** Agents search with generic terms and never send vault content, project names or paths to external services. Links containing credentials are refused by `add` and hidden in reports; private and local addresses are refused.
- **Local data.** The inbox, settings and records are files in your vault; nothing is uploaded. Writes go through Nexo's vault lock and journaled transactions, refuse to overwrite a file that changed meanwhile, and never delete inbox lines or records.

## Agent compatibility

The skill is installed for agents with a verified skills folder (Claude Code, Codex). Any agent that can run shell commands (Gemini CLI, OpenCode, Cursor…) can follow the same workflow by reading the skill file or this guide; research needs web search or fetch tools in that agent. Delegation works with Orca workers, Claude Code subagents or workers you start by hand.

## Example session

```text
you:    save https://github.com/example/notes-sync for later
agent:  nexo discover add "https://github.com/example/notes-sync"  → added under 2026-03-01

(a week later)
you:    I saved a bunch of tools in the discovery inbox. Which ones are worth integrating?
agent:  nexo discover plan --json → 4 candidates, profile Balanced
        … records opened, researched, evaluated …
        1. notes-sync — already-covered: your backup extension already syncs the vault (high) → Records/github-com-example-notes-sync.md
        2. Example linter — adopt-subset: only its link check is new; 40 open issues on the rest (medium)
        3. Example cloud agent — unsafe: requires uploading the vault to its servers (high)
        4. Example article — insufficient-evidence: benchmark not reproducible (low)
        What do you decide?
you:    Accept 2, reject 1 and 3, defer 4.
agent:  nexo discover mark … (four times, with your reasons)
        Proposal for 2: add a link check to the audit skill (native, no new dependency). Shall I prepare it?
```

## What is tested

The deterministic parts are covered by `tests/test_discovery.py` with synthetic links: parsing (minimal and rich entries, ignored prose, invalid and malformed links), duplicate detection and normalization, setup on standard and adopted vaults, append-only capture, record creation and detection, every state transition and its rules, history and reconsideration, settings parsing and validation, the research plan and its orchestration routes under each profile, preservation of user edits, the absence of network or process code, and that this guide names every command, state and recommendation. Whether an agent researches well — the quality of its evidence and judgement — cannot be tested deterministically: it depends on the model, its tools and network access.

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `The discovery inbox is not set up in this vault` | Run `nexo discover init` (preview), then with `--yes`. |
| `This vault keeps its own layout: choose a folder with --folder` | Adopted vaults have no default folder; pass `--folder <vault-relative path>`. |
| `Discovery is already set up in <folder>` | `init` does not move the folder. Move it yourself and edit `discovery` in `.nexo/config.toml`. |
| `Pass --vault, or name your vault in the user configuration` | No `--vault` and no `~/.config/nexo/config.toml`; see [configuration](reference/configuration.md#user-configuration). |
| `Not a usable link: …` | `add` refuses links it cannot research (scheme, host, credentials). Paste it by hand if you want to keep it as text. |
| `Cannot go from X to Y; allowed: …` | See [States](#states). A rejected candidate must be reopened (`researching`) before a new decision. |
| `A record already exists` | The candidate was researched before; open the record, or reopen it with `mark … researching --reason`. |
| `File changed after planning; refusing to write` | The file was edited (for example in Obsidian) while Nexo was writing. Run the command again. |
| `… is not valid UTF-8; Nexo will not rewrite it` | Save the file as UTF-8 in your editor, then retry. |
| `… ends inside an unclosed HTML comment or code block` | Close the `<!--` comment or the code fence in the inbox; otherwise new entries would be invisible. |
| `… changed while it was being updated` | Another command or editor changed the record at the same time; run the command again. |
| `status` lists `unknown status` | A record's `status` property was edited to an unknown value; set it back to one of the states. |
