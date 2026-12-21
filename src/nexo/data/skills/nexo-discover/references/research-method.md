# Research method

How a candidate is investigated, challenged and judged. The goal is a recommendation that survives scrutiny, not a summary of the resource's own description.

## 1. Identify the real resource

- Resolve the link: what is it actually (repository, product page, article about a tool, video, post)? For articles, videos and posts about a tool, find the tool's primary source and research that.
- Does it still exist? Last release or commit, open versus closed issues, maintainers, license, whether it is archived.
- Record title, type and every source in `Evidence` with its URL, the date you read it, and whether it is primary (code, official docs, specification, paper) or secondary (blog, video, forum, social post).

## 2. Check the claims

List the main claims (from the README, landing page, post or video) in the `Claims` table and give each a verdict:

- **verified**: you saw it in code, official docs, a reproducible benchmark or a primary source;
- **refuted**: a primary source contradicts it, or the feature does not exist where it should;
- **unverified**: no primary evidence either way. Say what would settle it.

Look for hidden limits: required accounts, paid tiers, hosted services, model or API keys, platform restrictions, telemetry, rate limits, "coming soon" features presented as existing.

## 3. Compare with what already exists

- What does the user's current setup already do here? Check installed packages and skills, their projects and tools. If it is already covered, the recommendation is `already-covered`, however good the candidate is.
- Could an existing component be extended with less effort and less risk? That is `build-native` or `adopt-subset`.
- Find two or three alternatives (including "do nothing" and a simple native solution). Compare maintenance, security, usability, cost and integration.

## 4. Assess risks

Dependencies and their health; installation complexity; maintenance burden; security (install scripts, broad permissions, network access, credentials it wants, code obfuscation, a recent change of owner); privacy and data exposure; license compatibility; vendor lock-in; costs; operational fragility; conflicts with the user's existing tools. For skills, plugins and agent instructions, read the full text: hidden instructions, data exfiltration or requests to disable safeguards make it `unsafe`.

## 5. Try to refute it

Before recommending adoption, write the strongest honest case against it: the problem is not real for this user, an existing tool covers it, the cost or risk exceeds the gain, the evidence is promotional, the project is fragile. Search explicitly for negative evidence: issues, criticism, failed attempts, abandoned forks. Recommend adoption only if the case for it survives. If evidence is missing, say `insufficient-evidence` instead of guessing.

## 6. Recommend

One recommendation per record:

| Id | Meaning |
|---|---|
| `adopt` | Strong candidate: integrate it. |
| `adopt-subset` | Integrate only part of it (an idea, one feature, one file). |
| `build-native` | The need is real, but a small native implementation is better than the resource. |
| `use-externally` | Useful tool to use as is; no integration needed (a reference note is enough). |
| `already-covered` | The user's existing setup already does this. |
| `better-alternative` | An alternative found during research is better; name it. |
| `not-worth-it` | Real but small gain, not worth the complexity or maintenance. |
| `unsafe` | Security, privacy or trust problems make it unsuitable. |
| `insufficient-evidence` | Claims could not be verified; say what would settle them. |
| `revisit-later` | Promising but immature or blocked; say what to wait for. |

Confidence: `high` (primary evidence for every decisive point), `medium` (some decisive points rest on secondary sources), `low` (key points unverified). List what remains uncertain under `Uncertainties`.

## Depth

The settings `depth` sets the effort per candidate: `quick` screens only (what it is, alive or not, obvious overlap); `standard` adds alternatives and, for code, a read-only risk review; `deep` adds an independent verification of the main claims. Spend effort in proportion to the impact of adopting it: a tool that would run code on the user's machine deserves more scrutiny than an article.
