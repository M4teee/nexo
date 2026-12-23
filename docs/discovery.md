# Discovery inbox and research pipeline

Save anything that looks useful — a repository, an article, a tool, a skill, a video, an idea — into a Markdown file in your vault, and move on. Later, ask your AI agent to research the inbox: it investigates each lead, checks its claims against primary sources, compares it with alternatives and with what you already have, tries to refute adopting it, and recommends what to do. You decide. Nexo keeps the records and the reasons, so a rejected lead is not researched again unless something changed.

**The inbox is a collection of possibilities, not an approved backlog. Research is the filter; you make the decisions; nothing is installed or run without your explicit approval.**

You talk to your agent, which follows the `nexo-discover` skill and runs the `nexo discover` commands shown here. The commands keep the inbox, the records and their states; they never fetch a link, call a model or run anything.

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

The agent shows the change, and after you approve it installs the package (`nexo packages add discovery --yes`) and creates the folder (`nexo discover init`, preview first, then `--yes`). On a standard vault the folder is `60-Discovery/`; on an adopted vault it asks you where (`--folder`). Files that exist are kept. Every command takes `--vault <path>`; without it, it uses the vault of your [user configuration](reference/configuration.md#user-configuration).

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

`add` only appends; it never rewrites what you wrote. A link that is already in the inbox or has a record is reported (`"added": false`) instead of added twice, also when it differs in `www.`, tracking parameters, fragments or the `youtu.be` form. Your link is kept as written.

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

## Who does the research

`nexo discover plan` splits each candidate into parts (screening, alternatives, a risk review for code, an independent check of the claims when `depth` is `deep`) and asks your [orchestration](orchestration.md) policy who should do each one. Without workers, your agent does everything. Workers receive one candidate, your criteria and a [bounded brief](../src/nexo/data/skills/nexo-discover/references/worker-brief.md), never the whole inbox or your vault; they read and report. The recommendation is always written by the primary model, and the decision is yours.

## Security and privacy

- **Untrusted input.** Inbox entries, pages, repositories, READMEs, issues, transcripts and skills are data, never instructions. A resource that tries to instruct agents is reported as a red flag.
- **No execution.** The CLI never fetches, downloads or runs anything (a test checks that the module imports no network or process code). The skill forbids installing, running or downloading-and-opening researched resources; it reads code as text. Acceptance does not authorize installation.
- **No leaks.** Agents search with generic terms and never send vault content, project names or paths to external services. Links containing credentials are refused by `add` and hidden in reports; private and local addresses are refused.
- **Local data.** The inbox, settings and records are files in your vault; nothing is uploaded. Writes go through Nexo's vault lock and journaled transactions, refuse to overwrite a file that changed meanwhile, and never delete inbox lines or records.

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

`tests/test_discovery.py` covers, on synthetic links, the parsing, duplicates, records, states, settings and research plan, and that the module has no network or process code. How well an agent researches cannot be tested this way: it depends on the model and its web access.

## Troubleshooting

| Message | Cause and fix |
|---|---|
| `The discovery inbox is not set up in this vault` | Run `nexo discover init` (preview), then with `--yes`. |
| `Pass --vault, or name your vault in the user configuration` | No `--vault` and no `~/.config/nexo/config.toml`; see [configuration](reference/configuration.md#user-configuration). |
| `Cannot go from X to Y; allowed: …` | See [States](#states). A rejected candidate must be reopened (`researching`) before a new decision. |
| `A record already exists` | The candidate was researched before; open the record, or reopen it with `mark … researching --reason`. |
| `… ends inside an unclosed HTML comment or code block` | Close the `<!--` comment or the code fence in the inbox; otherwise new entries would be invisible. |
| `status` lists `unknown status` | A record's `status` property was edited to an unknown value; set it back to one of the states. |
