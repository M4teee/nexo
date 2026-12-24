"""Every change a project accepts: one handler per action (``HANDLERS``), run on records in memory.

The handlers are in ``work_plan`` (project, tasks, milestones), ``work_runs`` (documents, evidence, prompts, sessions,
runs) and ``work_library`` (templates, roles).

The rules that make progress honest are enforced here:

- a task becomes ``done`` only from review or verification, with its acceptance criteria met and verification that
  passed: a check Nexo ran, or a review or waiver by the user. A review recorded by an agent is shown as such and is
  enough only in projects with ``light`` rigor;
- automated checks (tests, builds, linters, scope checks) count as evidence only when Nexo ran the command
  (``evidence_run``); an agent's report of a passing test is stored as a claim;
- approvals (stages, requirements, decisions, prompts, milestones, waivers) must come from the user (``"by": "user"``,
  which the agent sends only after the user said so; Nexo cannot tell people from agents, so this is a protocol the
  skill enforces and the history records);
- a dependency cycle, a broken reference or an invalid transition leaves the files untouched.
"""

from . import work_library, work_plan, work_runs
from .work_model import ACTIVITY, LIBRARY, PROJECT, RUNS


class Ctx:
    """One change being applied in memory."""

    def __init__(self, ws, now, result):
        self.ws, self.now, self.result = ws, now, result
        self.data = ws.data.get(PROJECT)
        self.runs = ws.data.get(RUNS)
        self.activity = ws.data.get(ACTIVITY)
        self.library = ws.data[LIBRARY]
        self.created_project = None
        self.notes = None  # the plan of the notebook of a new project
        self.delete = None  # the notes that go with a project that is deleted: {path: state as read}

    def log(self, by, action, target, summary, **extra):
        if self.activity is None:
            return
        events = self.activity["events"]
        entry = {"n": (events[-1]["n"] + 1) if events else 1, "at": self.now, "by": by, "action": action,
                 "target": target, "summary": summary[:300]}
        entry.update({k: v for k, v in extra.items() if v is not None})
        events.append(entry)

    def warn(self, message):
        self.result.setdefault("warnings", []).append(message)


HANDLERS = {**work_plan.HANDLERS, **work_runs.HANDLERS, **work_library.HANDLERS}
# Fields that name something and are looked up as they come.
REFERENCES = ("id", "task", "run", "stage", "session", "kind", "template", "prompt", "milestone", "parent", "role", "to",
              "status", "type", "criterion", "deliverable", "lane", "artifact")
LIBRARY_ACTIONS = ("template.save", "role.save")
ACTIONS = tuple(HANDLERS)
