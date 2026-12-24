"""The standard start of a project: what must be settled before anyone writes code, and what the assignment still lacks.

Pure logic over a project's recorded data (``nexo work kickoff`` and ``nexo work coverage``). Nothing is stored here:
the checklist is computed every time from the project, its artifacts and its milestones, so it cannot say "ready" when
a definition was removed or an approval was withdrawn. The file checks (repository, course material) are passed in.

A **course project** is any project with a ``course``: a folder of the vault (``25-Courses/<Course>``) that owns the
assignment and the study material. The code lives in its own repository outside the vault, and the plan in the project
workspace; the project only points to the course.
"""

SOFTWARE = ("software", "infrastructure", "automation")
REQUIREMENT_KINDS = ("requirement", "story", "use-case", "nfr")
SOURCE_ROLES = ("assignment", "rubric", "theory", "practice", "reference")
RULES_TAG = "course-rules"
BLOCKING_TAG = "blocking"
_CLOSED = ("rejected", "superseded")

BRIEF_OUTLINE = ("Problem and who has it", "Goal and what success looks like", "In scope", "Out of scope",
                 "Deliverables and dates", "Constraints (technology, rules, budget)", "Risks and unknowns")


def requirements(data, milestone=None):
    """Live requirements; with a milestone, those of that delivery and those assigned to no delivery."""
    out = [a for a in data["artifacts"] if a["kind"] in REQUIREMENT_KINDS and a["status"] not in _CLOSED]
    if milestone:
        out = [a for a in out if (a.get("meta") or {}).get("milestone") in (None, "", milestone)]
    return out


def coverage(data, milestone=None):
    """For each requirement: which tasks fulfil it and how far they are."""
    rows = []
    for art in requirements(data, milestone):
        tasks = [t for t in data["tasks"] if art["id"] in (t.get("requirements") or []) and t["status"] != "cancelled"
                 and not t.get("archived")]
        if not tasks:
            state = "uncovered"
        elif all(t["status"] == "done" for t in tasks):
            state = "accepted"
        elif all(t["status"] in ("in_review", "verification", "done") for t in tasks):
            state = "implemented"
        else:
            state = "planned"
        meta = art.get("meta") or {}
        rows.append({"id": art["id"], "title": art["title"], "kind": art["kind"], "status": art["status"],
                     "source": meta.get("source"), "milestone": meta.get("milestone"), "state": state,
                     "tasks": [t["id"] for t in tasks]})
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in ("uncovered", "planned", "implemented", "accepted")}
    return {"requirements": rows, "counts": counts, "total": len(rows)}


def coverage_missing(data, level, milestone=None):
    """What a stage with ``coverage`` still lacks: "planned" (every requirement has a task) or "accepted"."""
    rows = coverage(data, milestone)["requirements"]
    if not rows:
        return ["requirements: record what must be delivered first"]
    if level == "planned":
        late = [r["id"] for r in rows if r["state"] == "uncovered"]
        return ["requirements without a task: " + ", ".join(late)] if late else []
    late = [r["id"] for r in rows if r["state"] != "accepted"]
    return ["requirements whose tasks are not all done: " + ", ".join(late)] if late else []


def checklist(data, facts=None):
    """The kickoff items of a project, each with its state, the question for the user and the change that settles it.

    facts = {"repository": None | "missing" | "in_vault" | "not_git" | "ok", "sources_missing": [paths]}"""
    facts = facts or {}
    p = data["project"]
    course = bool(p.get("course"))
    light = p.get("rigor") == "light" and not course
    software = p.get("type") in SOFTWARE
    arts = [a for a in data["artifacts"] if a["status"] not in _CLOSED]
    items = []

    def item(ident, title, ok, ask, how, required=True, detail=None, waiting=()):
        entry = {"id": ident, "title": title, "state": "done" if ok else ("missing" if required else "optional"),
                 "required": required}
        if not ok:
            entry.update(ask=ask, how=how)
            if detail:
                entry["detail"] = detail
            if waiting:
                entry["waiting"] = list(waiting)  # written already: they only need the user's approval
        items.append(entry)

    def approved(kind):
        found = [a for a in arts if a["kind"] == kind]
        pending = [a["id"] for a in found if a["status"] != "approved"]
        return any(a["status"] == "approved" for a in found), (
            "waiting for the user's approval: " + ", ".join(pending)) if pending else None, pending

    if course:
        sources = p.get("sources") or []
        gone = facts.get("sources_missing") or []
        assignment = [s for s in sources if s["role"] == "assignment" and s["path"] not in gone]
        item("assignment", "The assignment is identified", assignment, "Which file in the course is the assignment?",
             "project.update with sources: [{\"path\": \"25-Courses/<Course>/practice/<file>\", \"role\": \"assignment\"}]",
             detail="not found in the vault: " + ", ".join(gone) if gone else None)
        rules = [a for a in arts if a["kind"] == "constraint" and RULES_TAG in (a.get("tags") or [])]
        item("course-rules", "The course's rules are recorded", any(a["status"] == "approved" for a in rules),
             "Is it individual or in a group (who does what)? What does the course say about using AI? Which technologies "
             "are required or forbidden? How and where is it submitted, and how is it graded?",
             "artifact.add kind constraint, tags [\"{}\"], approved by the user".format(RULES_TAG),
             detail="waiting for the user's approval: " + ", ".join(a["id"] for a in rules) if rules else None,
             waiting=[a["id"] for a in rules])
    ok, detail, waiting = approved("brief")
    item("brief", "The brief is approved", ok, "Is this what has to be done, and is this what stays out?",
         "artifact.add kind brief with the standard outline, then artifact.status to approved by the user",
         required=not (light and p.get("type") == "personal"), detail=detail, waiting=waiting)
    if course:
        reqs = requirements(data)
        pending = [a["id"] for a in reqs if a["status"] != "approved"]
        unsourced = [a["id"] for a in reqs if not (a.get("meta") or {}).get("source")]
        problems = []
        if pending:
            problems.append("waiting for the user's approval: " + ", ".join(pending))
        if unsourced:
            problems.append("without the place in the assignment they come from: " + ", ".join(unsourced))
        item("requirements", "Every item of the assignment is an approved requirement", bool(reqs) and not problems,
             "Does this list cover everything the assignment asks, with nothing invented?",
             "one artifact.add kind requirement per item, with meta {\"source\": \"<file>, <section or page>\"}",
             detail="; ".join(problems) or None, waiting=pending)
    delivery = [m for m in data["milestones"] if (m.get("criteria") or m.get("deliverables"))
                and (m.get("target") or not course)]
    item("deliveries", "Deliveries have contents" + (" and dates" if course else ""), delivery,
         "What is handed over, and when?", "milestone.add with deliverables, criteria and target", required=course)  # any other project groups its tasks when it wants to
    ok, detail, waiting = approved("dod")
    item("dod", "The definition of done is approved", ok, "What must be true to call a task finished?",
         "artifact.add kind dod, approved by the user", required=not light, detail=detail, waiting=waiting)
    if software:
        ok, detail, waiting = approved("test-strategy")
        item("test-strategy", "How it is tested is approved", ok,
             "Which command runs the tests, and what needs a manual check?",
             "artifact.add kind test-strategy (command, levels, what is manual), approved by the user",
             required=not light, detail=detail, waiting=waiting)
        repo = facts.get("repository")
        item("repository", "The code has its own Git repository, outside the vault", repo == "ok",
             "Where should the project's folder live?", "create it with the user's approval, then project.update "
             "repository", required=not light,
             detail={"missing": "the recorded folder does not exist on this machine",
                     "in_vault": "the recorded folder is inside the vault: code and notes stay apart",
                     "not_git": "the folder is not a Git repository, so workers cannot have their own branch"}.get(repo))
        item("check-commands", "The commands that prove it works are agreed", p.get("check_commands"),
             "May I count a pass of this command as proof that a task works? (show the exact command)",
             "project.update check_commands {\"test\": [\"<command>\"]} with \"by\": \"user\"; without it, passing runs "
             "verify nothing", required=False)
    blocking = [a for a in arts if a["kind"] == "open-question" and BLOCKING_TAG in (a.get("tags") or [])]
    item("questions", "No blocking question is open", not blocking, "; ".join(a["title"] for a in blocking),
         "record the answer (a requirement, constraint or decision) and mark the question superseded",
         detail=", ".join(a["id"] for a in blocking) or None)
    if software:
        item("worker-commits", "Whether workers may commit in their own branch is decided",
             p.get("worker_commits") is not None,
             "May workers commit in their own branch (never push)? Without it I integrate their uncommitted changes.",
             "project.update worker_commits true or false", required=False)
    missing = [i["id"] for i in items if i["state"] == "missing"]
    return {"ready": not missing, "course": p.get("course"), "missing": missing, "items": items,
            "brief_outline": list(BRIEF_OUTLINE)}
