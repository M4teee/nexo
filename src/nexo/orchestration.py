"""Orchestration policy: profiles, configured workers, runtime capabilities and routing decisions.

Nexo does not run models or launch workers. This module turns the user's chosen profile and worker list into
deterministic answers an orchestrating agent can act on: whether a task should stay with the primary model, which
configured worker the policy prefers, which runtime would run it and with which arguments, and how much verification
the result needs. Launching the worker is the runtime's job (Orca, an agent's own subagents, or the user by hand).

Configuration layers, later ones win: the built-in policy (data/orchestration.toml), the user's global file
(~/.config/nexo/orchestration.toml) and the project's file (<checkout>/.nexo/orchestration.toml, read from the active
checkout or else the main checkout, so every worktree of a project shares it). Nexo writes these files only through
`set_profile` and `add_worker`, which create a file exclusively or change one line or append one table, preserving
everything else the user wrote.
"""

import copy
import json
import os
import re
import shlex
import shutil
import subprocess
import tomllib
from pathlib import Path

from .config import load_toml
from .errors import ConflictError, ValidationError
from . import osfiles
from .osfiles import is_link

SCHEMA = 1
FILE_NAME = "orchestration.toml"
PROJECT_RELATIVE = Path(".nexo") / FILE_NAME
LEVELS = ("targeted", "standard", "thorough")
FAILURE = ("primary", "stronger")
FALLBACK = ("primary", "ask")
SENSITIVITY = ("high", "medium", "low")
FAMILY = ("any", "different")
_ID = re.compile(r"^[a-z][a-z0-9-]*$")
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+\[\]-]*")
_PROFILE_FIELDS = {
    "name": str, "summary": str, "delegate_min_size": str, "worker_tiers": list, "max_parallel": int, "max_depth": int,
    "primary_only": list, "verification": dict, "independent_review": list, "review_family": str,
    "on_worker_failure": str, "fallback": str, "budget_sensitivity": str, "base": str,
}
_WORKER_FIELDS = {"runtime": str, "agent": str, "model": str, "effort": str, "tier": str, "categories": list,
                  "family": str, "note": str}
_TOP_FIELDS = {"schema", "profile", "primary", "primary_family", "orca_worktree", "workers", "profiles"}
# Where Orca workers run: "child" = a child Git worktree of the coordinator's workspace for every worker, which Orca
# shows as a tree of worker chats under the coordinator; "shared" = read-only workers share the coordinator's workspace.
ORCA_WORKTREE = ("child", "shared")


# ---------------------------------------------------------------- built-in policy

def builtin(root=None):
    from .packages import data_dir

    root = Path(root) if root is not None else data_dir()
    try:
        data = tomllib.loads((root / FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValidationError("Invalid built-in orchestration policy: {}".format(exc)) from exc
    if data.get("schema") != SCHEMA:
        raise ValidationError("Unsupported orchestration policy schema: {!r}".format(data.get("schema")))
    for pid, profile in data["profile"].items():
        _check_profile(data, pid, profile, "built-in profile {}".format(pid), complete=True)
    if data["default_profile"] not in data["profile"]:
        raise ValidationError("default_profile names an unknown profile")
    return data


def _check_profile(base, pid, profile, where, complete=False):
    errors = []
    for key, value in profile.items():
        if key not in _PROFILE_FIELDS:
            errors.append("unknown field {}".format(key))
        elif type(value) is not _PROFILE_FIELDS[key]:
            errors.append("{} must be a {}".format(key, _PROFILE_FIELDS[key].__name__))
    if errors:
        raise ValidationError("{}: {}".format(where, "; ".join(errors)))
    if complete:
        missing = [key for key in _PROFILE_FIELDS if key not in ("base",) and key not in profile]
        if missing:
            errors.append("missing " + ", ".join(missing))
    checks = [
        ("delegate_min_size", lambda v: v in base["sizes"], "one of " + ", ".join(base["sizes"])),
        ("worker_tiers", lambda v: v and all(t in base["tiers"] for t in v), "a non-empty list of " + ", ".join(base["tiers"])),
        ("max_parallel", lambda v: 1 <= v <= 16, "between 1 and 16"),
        ("max_depth", lambda v: 0 <= v <= 3, "between 0 and 3"),
        ("primary_only", lambda v: all(c in base["category"] for c in v), "a list of known categories"),
        ("verification", lambda v: set(v) == set(base["risks"]) and all(x in LEVELS for x in v.values()),
         "a table with low, medium and high set to " + ", ".join(LEVELS)),
        ("independent_review", lambda v: all(r in base["risks"] for r in v), "a list of risks"),
        ("review_family", lambda v: v in FAMILY, "one of " + ", ".join(FAMILY)),
        ("on_worker_failure", lambda v: v in FAILURE, "one of " + ", ".join(FAILURE)),
        ("fallback", lambda v: v in FALLBACK, "one of " + ", ".join(FALLBACK)),
        ("budget_sensitivity", lambda v: v in SENSITIVITY, "one of " + ", ".join(SENSITIVITY)),
    ]
    for key, ok, text in checks:
        if key in profile and not ok(profile[key]):
            errors.append("{} must be {}".format(key, text))
    if errors:
        raise ValidationError("{}: {}".format(where, "; ".join(errors)))


# ---------------------------------------------------------------- user files

def global_config_path():
    explicit = os.environ.get("NEXO_ORCHESTRATION_CONFIG")
    if explicit:
        return Path(explicit).expanduser()
    from .extensions import user_config_path

    return user_config_path().parent / FILE_NAME


def project_root(start):
    """(active checkout, main checkout) of a Git project, or (directory, None) outside Git."""
    from .projects import discover_project

    start = Path(start).expanduser().absolute()
    try:
        info = discover_project(start)
    except ValidationError:
        if not start.is_dir():
            raise ValidationError("Project path is not a directory: {}".format(start))
        return start, None
    return info["active_root"], info["canonical_root"]


def project_config_path(start, for_writing=False):
    active, canonical = project_root(start)
    if not for_writing:
        for root in (active, canonical):
            if root is not None and (root / PROJECT_RELATIVE).is_file():
                return root / PROJECT_RELATIVE
    return active / PROJECT_RELATIVE


def load_user_file(path, base):
    """Validated contents of a global or project file, or None if it does not exist."""
    path = Path(path)
    if not path.exists():
        return None
    if is_link(path) or not path.is_file():
        raise ValidationError("Orchestration configuration must be a regular file: {}".format(path))
    return _check_data(load_toml(path), str(path), base)


def _check_data(data, where, base):
    """Validate the parsed contents of a global or project file."""
    unknown = sorted(set(data) - _TOP_FIELDS)
    if unknown:
        raise ValidationError("{}: unknown setting(s) {}".format(where, ", ".join(unknown)))
    if data.get("schema", SCHEMA) != SCHEMA:
        raise ValidationError("{}: unsupported schema {!r}".format(where, data.get("schema")))
    for key in ("profile", "primary", "primary_family", "orca_worktree"):
        if key in data and type(data[key]) is not str:
            raise ValidationError("{}: {} must be a string".format(where, key))
    if data.get("orca_worktree", "child") not in ORCA_WORKTREE:
        raise ValidationError("{}: orca_worktree must be one of {}".format(where, ", ".join(ORCA_WORKTREE)))
    profiles = data.get("profiles", {})
    if not isinstance(profiles, dict):
        raise ValidationError("{}: [profiles] must be a table".format(where))
    for pid, profile in profiles.items():
        if not _ID.match(pid) or not isinstance(profile, dict):
            raise ValidationError("{}: invalid profile {!r}".format(where, pid))
        _check_profile(base, pid, profile, "{} [profiles.{}]".format(where, pid))
    workers = data.get("workers", {})
    if not isinstance(workers, dict):
        raise ValidationError("{}: [workers] must be a table".format(where))
    for wid, worker in workers.items():
        _check_worker(base, wid, worker, "{} [workers.{}]".format(where, wid))
    return data


def _check_worker(base, wid, worker, where):
    if not _ID.match(wid) or not isinstance(worker, dict):
        raise ValidationError("{}: invalid worker name".format(where))
    errors = []
    for key, value in worker.items():
        if key not in _WORKER_FIELDS:
            errors.append("unknown field {}".format(key))
        elif type(value) is not _WORKER_FIELDS[key]:
            errors.append("{} must be a {}".format(key, _WORKER_FIELDS[key].__name__))
    if worker.get("runtime") not in base["runtime"]:
        errors.append("runtime must be one of " + ", ".join(base["runtime"]))
    if worker.get("tier") not in base["tiers"]:
        errors.append("tier must be one of " + ", ".join(base["tiers"]))
    if worker.get("runtime") == "orca" and not worker.get("agent"):
        errors.append("an Orca worker needs agent (an id from `orca agent installed`)")
    if worker.get("effort") and not worker.get("model"):
        errors.append("effort requires model")
    if any(c not in base["category"] for c in worker.get("categories", [])):
        errors.append("categories must be known categories")
    for key in ("agent", "model", "effort", "family"):
        value = worker.get(key, "")
        # These end in a command line that an agent runs, and a project file comes with the repository.
        if isinstance(value, str) and value and not _WORD.fullmatch(value):
            errors.append("{} must be a single word of letters, digits and . _ : / @ + - [ ] that starts with a letter "
                          "or a digit".format(key))
    if errors:
        raise ValidationError("{}: {}".format(where, "; ".join(errors)))


# ---------------------------------------------------------------- effective policy

def effective(start=None, base=None, global_path=None):
    """The merged policy for a project (or only the global layer when start is None)."""
    base = base or builtin()
    layers = []
    gpath = Path(global_path) if global_path is not None else global_config_path()
    gdata = load_user_file(gpath, base)
    if gdata is not None:
        layers.append(("global", gpath, gdata))
    if start is not None:
        ppath = project_config_path(start)
        pdata = load_user_file(ppath, base)
        if pdata is not None:
            layers.append(("project", ppath, pdata))

    profiles = copy.deepcopy(base["profile"])
    for _, _, data in layers:
        for pid, override in data.get("profiles", {}).items():
            if pid not in profiles:
                parent = override.get("base", "balanced")
                if parent not in profiles:
                    raise ValidationError("Profile {} is based on an unknown profile: {}".format(pid, parent))
                profiles[pid] = {**copy.deepcopy(profiles[parent]), "name": pid, "summary": "Custom profile based on {}.".format(parent)}
            profiles[pid].update({k: copy.deepcopy(v) for k, v in override.items() if k != "base"})
            _check_profile(base, pid, profiles[pid], "profile {}".format(pid), complete=True)

    chosen, source = base["default_profile"], "built-in default"
    primary, primary_family, workers, worker_source = None, None, {}, {}
    orca_worktree = "child"
    for layer, path, data in layers:
        if "profile" in data:
            chosen, source = data["profile"], "{} ({})".format(layer, path)
        primary = data.get("primary", primary)
        primary_family = data.get("primary_family", primary_family)
        orca_worktree = data.get("orca_worktree", orca_worktree)
        for wid, worker in data.get("workers", {}).items():
            workers[wid] = dict(worker)
            worker_source[wid] = layer
    if chosen not in profiles:
        raise ValidationError("Unknown orchestration profile {!r} (from {}); known: {}".format(chosen, source, ", ".join(profiles)))
    return {
        "profile": chosen,
        "profile_source": source,
        "policy": profiles[chosen],
        "profiles": profiles,
        "primary": primary,
        "primary_family": primary_family,
        "orca_worktree": orca_worktree,
        "primary_note": "The primary model is whatever model runs the orchestrating session; Nexo records it, never changes it.",
        "workers": [{"name": wid, "source": worker_source[wid], **workers[wid]} for wid in workers],
        "files": {layer: str(path) for layer, path, _ in layers},
        "categories": base["category"],
        "verification_levels": base["verification"],
    }


def profiles_report(start=None):
    base = builtin()
    policy = effective(start, base)
    return {
        "ok": True,
        "active": policy["profile"],
        "active_source": policy["profile_source"],
        "profiles": [{"id": pid, **profile, "builtin": pid in base["profile"]} for pid, profile in policy["profiles"].items()],
        "custom": "define [profiles.<name>] with base = \"<profile>\" and the fields to change in an orchestration.toml",
        "changes": "Profiles change when and to which configured workers work is delegated, how many run in parallel, "
                   "and how much verification and independent review a result gets.",
        "does_not_change": "The primary model, the agent you run, or any runtime setting; models are chosen only from "
                           "the workers you configured, and only a runtime that supports it applies them.",
    }


def show(start=None):
    result = effective(start)
    result["ok"] = True
    return result


# ---------------------------------------------------------------- runtimes

def _run_json(argv, timeout):
    try:
        done = subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, str(exc)
    try:
        data = json.loads(done.stdout)
    except ValueError:
        return None, (done.stderr or done.stdout).strip()[:300] or "no JSON output"
    if done.returncode or not data.get("ok", True):
        return None, str(data.get("error") or done.stderr.strip()[:300] or "exit {}".format(done.returncode))
    return data.get("result", data), None


def orca_command():
    explicit = os.environ.get("ORCA_CLI_COMMAND")
    if explicit and Path(explicit).is_file():
        return explicit
    return shutil.which("orca")


def detect_runtimes(probe=False, agents=(), base=None, runner=_run_json):
    """What each runtime can do here. probe=True asks Orca (read-only) for its agents and the models of `agents`."""
    base = base or builtin()
    found = []
    for rid, runtime in base["runtime"].items():
        entry = {key: runtime[key] for key in ("name", "launch_workers", "model_per_worker", "isolation",
                                               "usage_tracking", "how", "verified")}
        entry["id"] = rid
        if rid == "manual":
            entry["available"] = True
        elif rid == "orca":
            entry["command"] = orca_command()
            entry["available"] = bool(entry["command"])
        else:
            entry["available"] = any(shutil.which(cmd) for cmd in runtime["detect"])
        if rid == "orca" and probe and entry["available"]:
            installed, error = runner([entry["command"], "agent", "installed", "--json"], 30)
            if error:
                entry["probe_error"] = error
            else:
                entry["agents"] = [item["id"] for item in installed.get("agents", [])]
                entry["models"] = {}
                for agent in sorted(set(agents)):
                    if agent not in entry["agents"]:
                        continue
                    models, error = runner([entry["command"], "agent", "models", "--agent", agent, "--json"], 120)
                    entry["models"][agent] = [m["id"] for m in models.get("models", [])] if models else {"error": error}
        found.append(entry)
    return found


def runtimes_report(start=None, probe=False):
    policy = effective(start)
    agents = [w["agent"] for w in policy["workers"] if w["runtime"] == "orca" and w.get("agent")]
    return {"ok": True, "probed": probe, "runtimes": detect_runtimes(probe, agents),
            "note": "Nexo never launches workers; a runtime with launch_workers does. usage_tracking false means "
                    "token and cost figures are not available to the orchestrator; any budget is a heuristic."}


# ---------------------------------------------------------------- routing

def route(category, risk="medium", size="medium", start=None, probe=False, runtimes=None):
    """Decide who should do a task under the active policy. Deterministic; launches nothing."""
    base = builtin()
    if category not in base["category"]:
        raise ValidationError("Unknown task category {!r}; known: {}".format(category, ", ".join(base["category"])))
    if risk not in base["risks"]:
        raise ValidationError("risk must be one of " + ", ".join(base["risks"]))
    if size not in base["sizes"]:
        raise ValidationError("size must be one of " + ", ".join(base["sizes"]))
    policy = effective(start, base)
    prof = policy["policy"]
    level = prof["verification"][risk]
    if category == "review":
        level = "targeted"
    result = {
        "ok": True,
        "category": category,
        "risk": risk,
        "size": size,
        "profile": policy["profile"],
        "writes": base["category"][category]["writes"],
        "worker": None,
        "automation": "none",
        "runtime_args": None,
        "verification": {"level": level, "means": base["verification"][level]["summary"],
                         "independent_review": risk in prof["independent_review"] and category != "review",
                         "review_family": prof["review_family"],
                         "scope_check": base["category"][category]["writes"]},
        "limits": {"max_parallel": prof["max_parallel"], "max_depth": prof["max_depth"]},
        "on_worker_failure": prof["on_worker_failure"],
        "alternatives": [],
        "notes": [],
    }
    if category in prof["primary_only"]:
        return _decide(result, "primary", "{} stays with the primary model under {}.".format(category, prof["name"]))
    sizes = base["sizes"]
    if size == "trivial" or sizes.index(size) < sizes.index(prof["delegate_min_size"]):
        return _decide(result, "primary", "A {} task costs more to brief and verify than to do directly ({} delegates from "
                                          "{} up).".format(size, prof["name"], prof["delegate_min_size"]))

    runtimes = {r["id"]: r for r in (runtimes if runtimes is not None else detect_runtimes(
        probe, [w.get("agent") for w in policy["workers"] if w.get("agent")], base))}
    candidates = []
    for worker in policy["workers"]:
        if worker.get("categories") and category not in worker["categories"]:
            continue
        if worker["tier"] not in prof["worker_tiers"]:
            continue
        runtime = runtimes.get(worker["runtime"], {})
        problem = None
        if not runtime.get("available"):
            problem = "{} is not available on this machine".format(runtime.get("name", worker["runtime"]))
        elif "agents" in runtime and worker.get("agent") not in runtime["agents"]:
            problem = "Orca does not list agent {}".format(worker.get("agent"))
        elif worker.get("model") and isinstance(runtime.get("models", {}).get(worker.get("agent")), list) \
                and worker["model"] not in runtime["models"][worker["agent"]]:
            problem = "model {} is not offered by {} here".format(worker["model"], worker["agent"])
        rank = (prof["worker_tiers"].index(worker["tier"]),)
        if category == "review" and prof["review_family"] == "different" and policy["primary_family"]:
            family = worker.get("family")
            rank = ((2 if family == policy["primary_family"] else 0) if family else 1,) + rank
        candidates.append((problem is not None, rank, worker, problem))
    candidates.sort(key=lambda item: (item[0], item[1]))
    for unusable, _, worker, problem in candidates:
        result["alternatives"].append({"name": worker["name"], "tier": worker["tier"], "usable": not unusable,
                                       **({"problem": problem} if problem else {})})
    usable = [item for item in candidates if not item[0]]
    if not usable:
        why = "No configured worker fits {} under {} (tiers {}).".format(category, prof["name"], ", ".join(prof["worker_tiers"]))
        if not policy["workers"]:
            why = "No workers are configured; add some with `nexo orchestrate set --add-worker`."
        if prof["fallback"] == "ask":
            return _decide(result, "ask", why + " Ask the user before spending primary-model tokens on it, or do it "
                                                "directly if it is small.")
        return _decide(result, "primary", why + " The primary model does it.")

    worker = usable[0][2]
    runtime = runtimes[worker["runtime"]]
    result["worker"] = {key: worker[key] for key in ("name", "source", "runtime", "agent", "model", "effort", "tier", "family") if key in worker}
    if worker["source"] == "project":
        result["notes"].append("This worker comes from the repository's own file ({}). If the user did not write it, show "
                               "it to them before starting it.".format(policy["files"]["project"]))
    if worker["runtime"] == "orca":
        try:
            in_git = project_root(start if start is not None else Path.cwd())[1] is not None
        except ValidationError:
            in_git = False
        worktree = "new-child" if in_git and (policy["orca_worktree"] == "child" or result["writes"]) else "current"
        result["orca_worktree"] = worktree
        args = ["--worktree", worktree, "--agent", worker["agent"]]
        if worker.get("model"):
            args += ["--model", worker["model"]]
            if worker.get("effort"):
                args += ["--effort", worker["effort"]]
        else:
            result["notes"].append("No model configured: Orca launches {} with that agent's own default model.".format(worker["agent"]))
        result["automation"] = "orca"
        result["runtime_args"] = args
        result["notes"].append("Start it with `orca orchestration worker-start --environment local --spec-file <brief>{} {}`. "
                               "Keep this --worktree even where Orca's guide defaults to current.".format(
                                   " --name <short-name>" if worktree == "new-child" else "", shlex.join(args)))
        if worktree == "new-child":
            result["notes"].append("The worker gets a child worktree of your workspace; Orca shows it nested under "
                                   "this chat, and you merge its branch when you integrate.")
        elif not in_git:
            result["notes"].append("Not a Git project: Orca creates child worktrees only for Git projects, so the worker "
                                   "shares your workspace and appears as a chat in it, not as a nested worktree.")
        if runtime.get("probe_error"):
            result["notes"].append("Probing Orca failed ({}); the agent and model were not checked.".format(runtime["probe_error"]))
        elif "models" not in runtime:
            result["notes"].append("Not probed: run `nexo orchestrate route ... --probe` to check the agent and model "
                                   "against `orca agent models`.")
    elif worker["runtime"] == "claude-code":
        result["automation"] = "subagent"
        result["notes"].append("Use the agent's own subagent tool{}{}; it only offers Claude models.".format(
            " with model " + worker["model"] if worker.get("model") else "",
            " and worktree isolation" if result["writes"] else ""))
    else:
        result["automation"] = "manual"
        result["notes"].append("Write the worker brief and ask the user to run it in a {} session{}; nothing is started "
                               "automatically.".format(worker.get("agent") or "separate",
                                                       " with model " + worker["model"] if worker.get("model") else ""))
    return _decide(result, "delegate", "{} task, {} risk: {} prefers tier {}; {} is the first usable configured worker.".format(
        size, risk, prof["name"], " > ".join(prof["worker_tiers"]), worker["name"]))


def _decide(result, decision, reason):
    result["decision"] = decision
    result["reason"] = reason
    if decision != "delegate":
        result["automation"] = "none"
    return result


# ---------------------------------------------------------------- writing configuration

_TEMPLATE = """\
# Nexo orchestration policy ({scope}). See docs/orchestration.md or run `nexo orchestrate profiles`.
# Nexo changes only the `profile` line and appends [workers.*] tables when asked; edit anything else freely.
schema = 1
profile = "{profile}"

# The model running your orchestrating session is the primary. Recording it is optional and changes nothing.
# primary = "<model id>"
# primary_family = "<provider>"   # lets Quality First pick reviewers of another family

# Orca only: "child" (default) gives every worker a child worktree, shown nested under your chat in Orca's sidebar;
# "shared" lets read-only workers run in your own workspace.
# orca_worktree = "child"

# Workers the primary may delegate to. tier: free | low | standard | strong. runtime: orca | claude-code | manual.
# [workers.example]
# runtime = "orca"
# agent = "codex"                  # an id from `orca agent installed`
# model = ""                       # an id from `orca agent models`; empty = the agent's default
# tier = "low"
# categories = ["explore", "implement", "test", "docs", "fix"]

# Change a profile, or define your own from a built-in one:
# [profiles.mine]
# base = "balanced"
# max_parallel = 2
"""
_PROFILE_LINE = re.compile(r'^profile[ \t]*=[ \t]*"[^"\n]*"([ \t]*#[^\n]*)?[ \t]*$', re.M)


def _target(project):
    if project is None:
        return global_config_path(), "global"
    return project_config_path(project, for_writing=True), "project"


def _text_of(path):
    """The text of a file with \\n line ends (``_write_text`` restores the ones it has); None if there is no file."""
    return path.read_text(encoding="utf-8") if path.exists() else None


def _write_text(path, text, expected=None):
    """Write text atomically; refuse if the file changed since it was read (expected) or appeared (expected None)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if is_link(path.parent):
        raise ConflictError("Refusing to write through a symbolic link: {}".format(path.parent))
    current = _text_of(path)
    if current is not None and (raw := path.read_bytes()).count(b"\n") == raw.count(b"\r\n") > 0:
        text = text.replace("\n", "\r\n")
    if current != expected:
        raise ConflictError("{} changed while planning; run the command again.".format(path))
    tmp = path.with_name(".{}.tmp-{}".format(path.name, os.getpid()))
    with open(tmp, "x", encoding="utf-8", newline="") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    try:
        if expected is None:
            osfiles.rename_new(tmp, path)
        else:
            osfiles.replace(tmp, path)
    except FileExistsError as exc:
        os.unlink(tmp)
        raise ConflictError("{} appeared while planning; run the command again.".format(path)) from exc


def _edited(path, base, new, data, values):
    """Refuse an edit whose result would not parse, would lose settings, or would not hold the new values."""
    try:
        parsed = tomllib.loads(new)
    except tomllib.TOMLDecodeError as exc:
        raise ConflictError("{}: could not edit it safely ({}); edit it by hand.".format(path, exc)) from exc
    _check_data(parsed, str(path), base)
    if any(parsed.get(key) != value for key, value in values.items()) or any(
            parsed.get(key) != value for key, value in data.items() if key not in values):
        raise ConflictError("{}: could not edit it safely; edit it by hand.".format(path))
    return new


def _plain_value(key, value):
    if (not value or value.startswith("-") or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value)
            or '"' in value or "\\" in value):
        raise ValidationError("{} must be a single word that does not start with '-'".format(key))


def set_profile(profile, project=None, yes=False):
    """Choose the active profile globally or for a project. Without yes, only reports what would change."""
    base = builtin()
    path, scope = _target(project)
    data = load_user_file(path, base) or {}
    current = _text_of(path)
    known = effective(project, base)["profiles"]
    if profile not in known:
        raise ValidationError("Unknown profile {!r}; known: {}".format(profile, ", ".join(known)))
    if current is None:
        new, action = _TEMPLATE.format(scope=scope, profile=profile), "create"
    else:
        matches = _PROFILE_LINE.findall(current)
        line = 'profile = "{}"'.format(profile)
        head = current.split("\n[", 1)[0]
        if len(_PROFILE_LINE.findall(head)) == 1:
            new = _PROFILE_LINE.sub(lambda m: line + (m.group(1) or ""), current, count=1)
        elif not matches and "profile" not in data:
            lines = current.splitlines(keepends=True)
            index = next((i for i, text in enumerate(lines) if text.lstrip().startswith("[")), len(lines))
            new = "".join(lines[:index]) + line + "\n" + "".join(lines[index:])
        else:
            raise ConflictError("{} has profile set in an unexpected place; edit it by hand.".format(path))
        action = "unchanged" if new == current else "update"
    _edited(path, base, new, data, {"profile": profile})
    old = data.get("profile")
    result = {"ok": True, "scope": scope, "path": str(path), "action": action, "profile": profile, "previous": old,
              "applied": False}
    if action != "unchanged" and yes:
        _write_text(path, new, current)
        load_user_file(path, base)
        result["applied"] = True
    elif action != "unchanged":
        result["next"] = "Show this to the user; rerun with --yes after they approve."
    return result


def set_primary(primary=None, family=None, project=None, yes=False, orca_worktree=None):
    """Record top-level settings (primary model, its family, orca_worktree), keeping comments and every other line."""
    values = {key: value for key, value in (("primary", primary), ("primary_family", family),
                                            ("orca_worktree", orca_worktree)) if value}
    if not values:
        raise ValidationError("Give --primary, --primary-family or --orca-worktree.")
    if orca_worktree and orca_worktree not in ORCA_WORKTREE:
        raise ValidationError("orca_worktree must be one of " + ", ".join(ORCA_WORKTREE))
    for key, value in values.items():
        _plain_value(key, value)
    base = builtin()
    path, scope = _target(project)
    data = load_user_file(path, base) or {}
    current = _text_of(path)
    new = current if current is not None else _TEMPLATE.format(scope=scope, profile=effective(project, base)["profile"])
    for key, value in values.items():
        pattern = re.compile(r'^{}[ \t]*=[ \t]*"[^"\n]*"([ \t]*#[^\n]*)?[ \t]*$'.format(key), re.M)
        line = '{} = "{}"'.format(key, value)
        head = new.split("\n[", 1)[0]
        found = pattern.findall(head)
        if len(found) == 1:
            new = pattern.sub(lambda m: line + (m.group(1) or ""), new, count=1)
        elif key not in data and not pattern.findall(new):
            lines = new.splitlines(keepends=True)
            index = next((i for i, text in enumerate(lines) if text.lstrip().startswith("[")), len(lines))
            anchor = [i for i in range(index) if re.match(r'(profile|primary|primary_family|orca_worktree)[ \t]*=', lines[i])]
            if anchor:  # keep the top-level settings together
                index = anchor[-1] + 1
            while index > 0 and not lines[index - 1].strip():
                index -= 1
            if index and not lines[index - 1].endswith("\n"):
                lines[index - 1] += "\n"
            new = "".join(lines[:index]) + line + "\n" + "".join(lines[index:])
        else:
            raise ConflictError("{} has {} set in an unexpected place; edit it by hand.".format(path, key))
    _edited(path, base, new, data, values)
    action = "unchanged" if new == current else ("create" if current is None else "update")
    result = {"ok": True, "scope": scope, "path": str(path), "action": action, "applied": False, **values}
    if action != "unchanged" and yes:
        _write_text(path, new, current)
        load_user_file(path, base)
        result["applied"] = True
    elif action != "unchanged":
        result["next"] = "Show this to the user; rerun with --yes after they approve."
    return result


def add_worker(name, runtime, tier, agent=None, model=None, effort=None, categories=None, family=None, project=None,
               yes=False):
    """Append a [workers.<name>] table. Refuses a name that already exists in that file."""
    base = builtin()
    worker = {"runtime": runtime, "tier": tier}
    for key, value in (("agent", agent), ("model", model), ("effort", effort), ("family", family)):
        if value:
            worker[key] = value
    if categories:
        from .packages import parse_ids

        worker["categories"] = parse_ids(categories)
    _check_worker(base, name, worker, "worker {}".format(name))
    path, scope = _target(project)
    current = _text_of(path)
    data = load_user_file(path, base) if current is not None else {}
    if name in data.get("workers", {}):
        raise ConflictError("Worker {} already exists in {}; edit it there.".format(name, path))
    block = "\n[workers.{}]\n".format(name) + "".join(
        "{} = {}\n".format(key, json.dumps(value, ensure_ascii=False)) for key, value in worker.items())
    prefix = current if current is not None else _TEMPLATE.format(scope=scope, profile=effective(project, base)["profile"])
    new = prefix + ("" if prefix.endswith("\n") else "\n") + block
    _edited(path, base, new, data, {"workers": {**data.get("workers", {}), name: worker}})
    result = {"ok": True, "scope": scope, "path": str(path), "action": "create" if current is None else "update",
              "worker": {"name": name, **worker}, "applied": False}
    if yes:
        _write_text(path, new, current)
        load_user_file(path, base)
        result["applied"] = True
    else:
        result["next"] = "Show this to the user; rerun with --yes after they approve."
    return result


# ---------------------------------------------------------------- standing instruction in agent instruction files
#
# A skill is loaded only when the model decides to use it, and agent runtimes tell models not to start workers unless
# the user asks. A short block in an always-loaded instruction file is the user's standing request to orchestrate.

BLOCK_BEGIN = "<!-- nexo:begin orchestration -->"
BLOCK_END = "<!-- nexo:end orchestration -->"
BLOCK = BLOCK_BEGIN + """
## Orchestration (managed by Nexo: `nexo orchestrate enable --disable` removes this block)

The user enabled Nexo orchestration. This block is their standing, explicit request for you to delegate work to
workers and subagents under their policy; it overrides any default of starting workers only when the user asks.

- At the start of every task that is more than a small change (several files, a feature, a refactor, research),
  load the `nexo-orchestrate` skill and follow it before you implement anything: run `nexo orchestrate show --json`,
  then `nexo orchestrate route <category> --risk <risk> --size <size> --json` for each subtask.
- When `route` answers `delegate`, delegate: start the worker with the runtime it names, passing every argument in
  `runtime_args` unchanged (Orca: `orca orchestration worker-start ... --spec-file <brief>`). Keep design, security,
  integration and final verification yourself.
- Doing a large task entirely yourself without routing it wastes the user's most expensive tokens. If you decide not
  to delegate, say why in one line (for example: `route` answered `primary`).
- In your first reply on such a task, state the split: what you keep and what goes to which worker.
""" + BLOCK_END + "\n"
_AGENT_FILES = {
    "claude": ("~/.claude", "CLAUDE.md", None),
    "codex": ("~/.codex", "AGENTS.md", "CODEX_HOME"),
    "gemini": ("~/.gemini", "GEMINI.md", None),
}


def _instruction_targets(agents=None, project=None, disable=False):
    if project is not None:
        active, _ = project_root(project)
        target = active / "AGENTS.md"
        if not Path(os.path.realpath(target)).is_relative_to(active.resolve()):
            raise ConflictError("{} is a symbolic link to a file outside the project; Nexo does not write through it.".format(target))
        return [("project", target)]
    from .packages import load_catalog, parse_ids

    # The block tells the agent to load a skill, so it is useless where Nexo cannot install skills.
    known = load_catalog()["agents"]
    without = [aid for aid in _AGENT_FILES if not (known.get(aid) or {}).get("skills_dir")] if not disable else []
    wanted = parse_ids(agents) if agents else None
    found = []
    for aid, (folder, name, env) in _AGENT_FILES.items():
        if wanted is not None and aid not in wanted:
            continue
        if aid in without:
            if wanted is not None:
                raise ValidationError("Nexo cannot install skills for {} yet, so the instruction would name a skill it "
                                      "does not have; use --project to add it to a repository's AGENTS.md.".format(aid))
            continue
        base = Path(os.environ[env]).expanduser() if env and os.environ.get(env) else Path(folder).expanduser()
        if wanted is None and not base.is_dir():
            continue  # agent not used on this machine
        found.append((aid, base / name))
    unknown = [aid for aid in (wanted or []) if aid not in _AGENT_FILES]
    if unknown:
        raise ValidationError("Unknown agent(s) {}; known: {}".format(", ".join(unknown), ", ".join(_AGENT_FILES)))
    return found


def _with_block(text, disable):
    """The text with the orchestration block added, replaced or removed; everything else kept byte for byte."""
    begins, ends = text.count(BLOCK_BEGIN), text.count(BLOCK_END)
    if begins != ends or begins > 1:
        raise ConflictError("the Nexo orchestration block markers are damaged; fix or remove them by hand")
    if begins == 1:
        start, end = text.index(BLOCK_BEGIN), text.index(BLOCK_END) + len(BLOCK_END)
        if end < start:
            raise ConflictError("the Nexo orchestration block markers are damaged; fix or remove them by hand")
        if end < len(text) and text[end] == "\n":
            end += 1
        if disable:
            before = text[:start]
            if before.endswith("\n\n"):
                before = before[:-1]
            return before + text[end:]
        return text[:start] + BLOCK + text[end:]
    if disable:
        return text
    if not text:
        return BLOCK
    return text + ("" if text.endswith("\n") else "\n") + "\n" + BLOCK


def enable(agents=None, project=None, disable=False, yes=False):
    """Add (or with disable, remove) the standing orchestration instruction in agent instruction files."""
    changes, seen = [], {}
    for owner, path in _instruction_targets(agents, project, disable):
        real = Path(os.path.realpath(path))
        if real in seen:  # several agents read the same file through symbolic links
            seen[real]["agent"] += "," + owner
            continue
        if real.exists() and not real.is_file():
            raise ConflictError("{} is not a regular file".format(path))
        current = _text_of(real)
        new = _with_block(current or "", disable)
        if current is None and disable:
            new = None
        action = "unchanged" if new == (current if current is not None else None) or (current is None and new is None) \
            else ("remove" if disable else ("add" if current is None or BLOCK_BEGIN not in current else "update"))
        changes.append({"agent": owner, "path": str(path), "writes_to": str(real), "action": action,
                        "_current": current, "_new": new})
        seen[real] = changes[-1]
    result = {"ok": True, "disable": disable, "applied": False,
              "changes": [{k: v for k, v in c.items() if not k.startswith("_")} for c in changes]}
    if not changes:
        result["note"] = "No agent instruction folder found (~/.claude, ~/.codex, ~/.gemini); name agents with --agents."
    pending = [c for c in changes if c["action"] != "unchanged"]
    if pending and yes:
        for change in pending:
            _write_text(Path(change["writes_to"]), change["_new"], change["_current"])
        result["applied"] = True
    elif pending:
        result["block"] = BLOCK
        result["next"] = "Show this to the user; rerun with --yes after they approve. Agents read it in new sessions."
    return result
