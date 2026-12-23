"""Nexo packages: the catalog, dependency resolution, and agent skills installed for the user.

The catalog (data/catalog.toml) lists packages; each package is a set of components. This module installs the skill
components: a copy of each skill in $NEXO_HOME/skills/<id>/ (owned by Nexo, recorded with file hashes) and a
link to it in the skills folder of every selected agent. Obsidian components are copied into adopted vaults (standard
vaults have them in their template); builtin components are installed by the installer.

Safety rules: an existing skill folder or link that Nexo did not create is never replaced; a skill the user edited is
neither updated nor deleted; a skill that Nexo stops shipping is removed on the next update; Nexo never writes through a symbolically linked skills folder; only links that point to
Nexo's own copy are removed.
"""

import contextlib
import datetime
import hashlib
import json
import os
import re
import shutil
import tempfile
import tomllib
from importlib import resources
from pathlib import Path

from . import __version__
from .errors import ConflictError, ValidationError
from . import osfiles
from .osfiles import is_link

SCHEMA = 1
KINDS = ("builtin", "skill", "obsidian-plugin", "obsidian-snippet")
CATEGORIES = ("core", "productivity", "academic", "development", "agents", "obsidian", "city")
STATE_FILE = "packages.json"
_ID = re.compile(r"^[a-z][a-z0-9-]*$")
_IGNORED = {"__pycache__", ".DS_Store"}


# ---------------------------------------------------------------- locations

def data_dir():
    override = os.environ.get("NEXO_DATA_DIR")
    return Path(override).expanduser().absolute() if override else Path(str(resources.files("nexo").joinpath("data")))


def nexo_home():
    override = os.environ.get("NEXO_HOME")
    return Path(override).expanduser().absolute() if override else Path.home() / ".local" / "share" / "nexo"


def store_dir():
    return nexo_home() / "skills"


def state_path():
    return nexo_home() / STATE_FILE


# ---------------------------------------------------------------- catalog

def load_catalog(text=None, root=None):
    """Load and validate the catalog. Returns {"packages": {id: pkg}, "components": {id: comp}, "agents": {id: agent}}."""
    root = Path(root) if root is not None else data_dir()
    if text is None:
        text = (root / "catalog.toml").read_text(encoding="utf-8")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ValidationError("Invalid package catalog: {}".format(exc)) from exc
    if data.get("schema") != SCHEMA:
        raise ValidationError("Unsupported package catalog schema: {!r}".format(data.get("schema")))
    packages, owner = {}, {}
    components = data.get("component", {})
    for pkg in data.get("package", []):
        pid = pkg.get("id")
        if not isinstance(pid, str) or not _ID.match(pid) or pid in packages:
            raise ValidationError("Invalid or duplicate package id: {!r}".format(pid))
        if pkg.get("category") not in CATEGORIES:
            raise ValidationError("Package {} has an unknown category: {!r}".format(pid, pkg.get("category")))
        pkg.setdefault("name", pid)
        pkg.setdefault("summary", "")
        pkg.setdefault("description", "")
        pkg.setdefault("platforms", [])
        pkg.setdefault("required", False)
        pkg.setdefault("recommended", False)
        pkg.setdefault("requires", [])
        pkg.setdefault("components", [])
        pkg.setdefault("prerequisites", [])
        if pkg["required"] and not pkg["recommended"]:
            raise ValidationError("Required package {} must also be recommended.".format(pid))
        for cid in pkg["components"]:
            if cid not in components:
                raise ValidationError("Package {} names an unknown component: {}".format(pid, cid))
            if cid in owner:
                raise ValidationError("Component {} belongs to {} and {}.".format(cid, owner[cid], pid))
            owner[cid] = pid
        packages[pid] = pkg
    for pid, pkg in packages.items():
        for dep in pkg["requires"]:
            if dep not in packages:
                raise ValidationError("Package {} requires an unknown package: {}".format(pid, dep))
    for pid in packages:
        _closure(packages, [pid], stack=())  # raises on cycles
    for cid, comp in components.items():
        if not _ID.match(cid) or comp.get("kind") not in KINDS:
            raise ValidationError("Invalid component {}: kind {!r}".format(cid, comp.get("kind")))
        if cid not in owner:
            raise ValidationError("Component {} is not part of any package.".format(cid))
        comp["package"] = owner[cid]
        if comp["kind"] == "skill":
            path = comp.get("path")
            if not isinstance(path, str) or path.startswith("/") or ".." in path.split("/"):
                raise ValidationError("Skill {} needs a relative path inside the package data.".format(cid))
            skill_md = root / path / "SKILL.md"
            if not skill_md.is_file():
                raise ValidationError("Skill {} has no SKILL.md at {}".format(cid, path))
            if skill_name(skill_md.read_text(encoding="utf-8")) != cid:
                raise ValidationError("Skill {}: the SKILL.md name must equal the component id.".format(cid))
            comp["source"] = str(root / path)
    agents = data.get("agent", {})
    for aid, agent in agents.items():
        agent.setdefault("skills_dir", "")
        agent.setdefault("verified", False)
        agent.setdefault("detect", [])
    return {"packages": packages, "components": components, "agents": agents}


def skill_name(text):
    """The `name` of a SKILL.md frontmatter, or None."""
    if not text.startswith("---\n"):
        return None
    end = text.find("\n---", 4)
    for line in text[4:end].splitlines():
        if line.startswith("name:"):
            return line[5:].strip().strip("\"'")
    return None


def _closure(packages, ids, stack=()):
    found = []
    for pid in ids:
        if pid in stack:
            raise ValidationError("Package dependency cycle: {}".format(" -> ".join(stack + (pid,))))
        if pid not in packages:
            raise ValidationError("Unknown package: {}; the packages are {}".format(pid, ", ".join(packages)))
        for dep in _closure(packages, packages[pid]["requires"], stack + (pid,)):
            if dep not in found:
                found.append(dep)
        if pid not in found:
            found.append(pid)
    return found


def expand(catalog, ids):
    """Package ids with `recommended` expanded and dependencies added, in catalog order."""
    packages = catalog["packages"]
    wanted = []
    for item in ids:
        if item == "recommended":
            wanted.extend(pid for pid, pkg in packages.items() if pkg["recommended"])
        else:
            wanted.append(item)
    closed = set(_closure(packages, wanted))
    return [pid for pid in packages if pid in closed]


def parse_ids(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        value = ",".join(value)
    return [item.strip() for item in value.split(",") if item.strip()]


# ---------------------------------------------------------------- agents

def agent_skills_dir(agent):
    home = agent.get("env_home")
    if home and os.environ.get(home):
        return Path(os.environ[home]).expanduser() / "skills"
    return Path(agent["skills_dir"]).expanduser() if agent.get("skills_dir") else None


def detect_agents(catalog):
    found = []
    for aid, agent in catalog["agents"].items():
        config_dir = agent_skills_dir(agent)
        config_dir = config_dir.parent if config_dir else (Path(agent["config_dir"]).expanduser() if agent.get("config_dir") else None)
        detected = any(shutil.which(cmd) for cmd in agent["detect"]) or bool(config_dir and config_dir.is_dir())
        skills = agent_skills_dir(agent)
        found.append({
            "id": aid,
            "name": agent.get("name", aid),
            "detected": detected,
            "skills_dir": str(skills) if skills else None,
            "verified": bool(agent["verified"]),
            "usable": bool(detected and skills and agent["verified"]),
        })
    return found


def select_agents(catalog, requested=None, state=None):
    """Agents that receive skill links: the requested ones, else those already used plus every usable one."""
    detected = {a["id"]: a for a in detect_agents(catalog)}
    if requested:
        chosen = []
        for aid in parse_ids(requested):
            if aid not in detected:
                raise ValidationError("Unknown agent: {} (known: {})".format(aid, ", ".join(detected)))
            if not detected[aid]["skills_dir"] or not detected[aid]["verified"]:
                raise ValidationError("{} has no verified skills folder; it uses Nexo through AGENTS.md.".format(detected[aid]["name"]))
            chosen.append(aid)
        return chosen
    previous = list((state or {}).get("agents", []))
    return [aid for aid in detected if aid in previous or detected[aid]["usable"]]


# ---------------------------------------------------------------- state

def empty_state():
    return {"schema": SCHEMA, "nexo_version": None, "agents": [], "packages": {}, "skills": {}}


def load_state(path=None):
    path = Path(path) if path is not None else state_path()
    if not path.exists():
        return empty_state()
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationError("Unreadable package state {}: {}".format(path, exc)) from exc
    if not isinstance(state, dict) or state.get("schema") != SCHEMA:
        raise ValidationError("Unsupported package state: {}".format(path))
    for key, default in empty_state().items():
        state.setdefault(key, default)
    return state


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    osfiles.replace(tmp, path)


@contextlib.contextmanager
def _lock():
    home = nexo_home()
    home.mkdir(parents=True, exist_ok=True)
    with open(home / ".packages.lock", "ab") as handle:
        try:
            osfiles.lock(handle)
        except BlockingIOError as exc:
            raise ConflictError("Another Nexo package operation is running; try again when it finishes.") from exc
        try:
            yield
        finally:
            osfiles.unlock(handle)


# ---------------------------------------------------------------- skill files

def tree_hashes(root):
    """{relative path: sha256} of the regular files under root (ignoring caches)."""
    root = Path(root)
    result = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in _IGNORED for part in rel.parts) or path.is_dir():
            continue
        if is_link(path) or not path.is_file():
            result[rel.as_posix()] = "not-a-regular-file"
            continue
        result[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _copy_skill(source, target):
    """Copy a skill folder to target atomically (target must not exist)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = osfiles.temporary_folder(".tmp-{}-".format(target.name), target.parent)
    try:
        for path in sorted(Path(source).rglob("*")):
            rel = path.relative_to(source)
            if any(part in _IGNORED for part in rel.parts):
                continue
            dest = tmp / rel
            if path.is_dir():
                dest.mkdir(exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            os.chmod(dest, 0o755 if os.access(path, os.X_OK) or path.suffix == ".py" else 0o644)
        os.chmod(tmp, 0o755)
        osfiles.rename_new(tmp, target)
    except BaseException:
        osfiles.remove_tree(tmp, ignore_errors=True)
        raise


def _replace_skill(source, target):
    old = target.with_name(".old-{}-{}".format(target.name, os.getpid()))
    osfiles.rename_new(target, old)
    try:
        _copy_skill(source, target)
    except BaseException:
        osfiles.rename_new(old, target)
        raise
    osfiles.remove_tree(old)


def _points_to(link, target):
    """Also when the target is gone: Windows cannot follow such a link, so where it leads is read and not visited."""
    try:
        if not is_link(link):
            return False
        leads = os.path.join(os.path.dirname(link), osfiles.shown(os.readlink(link)))
        return Path(os.path.realpath(leads)) == Path(os.path.realpath(target))
    except OSError:
        return False


# ---------------------------------------------------------------- vault (Obsidian components)

def _vault_info(vault):
    if vault is None:
        try:
            from .extensions import load_user_config

            vault = load_user_config()["vault"]
        except ValidationError:
            return None
    root = Path(vault).expanduser().absolute()
    try:
        from .config import is_custom
        from .vault import validate_vault

        info = validate_vault(root)
    except Exception:  # a missing or invalid vault only disables the Obsidian actions
        return {"path": str(root), "layout": None}
    return {"path": str(root), "layout": "custom" if is_custom(info["config"]) else "standard"}


def _obsidian_id(component_id, component):
    return component.get("id", component_id)


# ---------------------------------------------------------------- plan

def plan(add=(), remove=(), agents=None, vault=None, catalog=None, state=None, include_obsidian_manual=True):
    """Compute what an operation would do. Writes nothing."""
    catalog = catalog or load_catalog()
    state = state if state is not None else load_state()
    packages, components = catalog["packages"], catalog["components"]
    installed = [pid for pid in packages if pid in state["packages"]]
    add, remove = parse_ids(add), parse_ids(remove)
    added = expand(catalog, add) if add else []
    required = [pid for pid, pkg in packages.items() if pkg["required"]]
    for pid in remove:
        if pid not in packages:
            raise ValidationError("Unknown package: {}".format(pid))
        if packages[pid]["required"]:
            raise ValidationError("{} is required and cannot be removed.".format(pid))
        if pid in added:
            raise ValidationError("{} is both added and removed.".format(pid))
    target = [pid for pid in packages if (pid in installed or pid in added or pid in required) and pid not in remove]
    for pid in target:
        missing = [dep for dep in packages[pid]["requires"] if dep not in target]
        if missing:
            raise ConflictError("{} needs {}; remove {} too or keep {}.".format(pid, ", ".join(missing), pid, ", ".join(missing)))
    chosen_agents = select_agents(catalog, agents, state)
    agent_dirs = {aid: agent_skills_dir(catalog["agents"][aid]) for aid in chosen_agents}
    vault_info = _vault_info(vault)

    result = {
        "packages": {
            "requested": add,
            "selected": target,
            "already_installed": [pid for pid in target if pid in installed],
            "to_install": [pid for pid in target if pid not in installed],
            "added_by_dependency": [pid for pid in added if pid not in add and pid not in installed and pid not in required]
            + [pid for pid in required if pid not in installed and pid not in add],
            "to_remove": [pid for pid in installed if pid not in target],
        },
        "agents": chosen_agents,
        "vault": vault_info,
        "actions": [],
        "conflicts": [],
        "manual": [],
    }
    store = store_dir()
    action = result["actions"].append

    # skills of the selected packages
    linkable = []
    for pid in target:
        for cid in packages[pid]["components"]:
            comp = components[cid]
            if comp["kind"] == "builtin":
                if pid not in installed:
                    action({"component": cid, "package": pid, "action": "installer", "detail": "installed by the installer"})
                continue
            if comp["kind"] in ("obsidian-plugin", "obsidian-snippet"):
                _plan_obsidian(result, pid, cid, comp, vault_info, installed, include_obsidian_manual=include_obsidian_manual)
                continue
            source, copy = Path(comp["source"]), store / cid
            recorded = state["skills"].get(cid)
            if is_link(copy) or (copy.exists() and not copy.is_dir()):
                result["conflicts"].append({"component": cid, "path": str(copy), "reason": "not a folder Nexo created; left untouched"})
                continue
            if not copy.exists():
                action({"component": cid, "package": pid, "action": "install" if not recorded else "restore", "path": str(copy)})
            elif recorded is None and tree_hashes(copy) == tree_hashes(source):
                # an interrupted run copied it and could not record it
                action({"component": cid, "package": pid, "action": "adopt", "path": str(copy)})
            elif recorded is None:
                result["conflicts"].append({"component": cid, "path": str(copy), "reason": "a folder with this name exists and was not installed by Nexo; left untouched"})
                continue
            else:
                current, new = tree_hashes(copy), tree_hashes(source)
                if current != recorded["files"]:
                    state_note = "update available; " if new != recorded["files"] else ""
                    result["conflicts"].append({"component": cid, "path": str(copy), "reason": state_note + "modified after installation; kept as it is"})
                elif new != current:
                    action({"component": cid, "package": pid, "action": "update", "path": str(copy)})
                else:
                    action({"component": cid, "package": pid, "action": "ok", "path": str(copy)})
            linkable.append((cid, pid))
    for aid, folder in agent_dirs.items():
        if is_link(folder):
            result["manual"].append(
                "{}'s skills folder {} is a symbolic link or junction to another folder; Nexo does not write through it. Link the skills yourself "
                "if you want them there (each skill is in {}).".format(catalog["agents"][aid].get("name", aid), folder, store))
            continue
        if folder.exists() and not folder.is_dir():
            result["conflicts"].append({"agent": aid, "path": str(folder), "reason": "skills folder is not a directory"})
            continue
        for cid, pid in linkable:
            link = folder / cid
            if _points_to(link, store / cid):
                action({"component": cid, "package": pid, "agent": aid, "action": "linked", "path": str(link)})
            elif is_link(link) or link.exists():
                result["conflicts"].append({"component": cid, "agent": aid, "path": str(link),
                                            "reason": "the agent already has a skill with this name; kept, Nexo's version not linked"})
            else:
                action({"component": cid, "package": pid, "agent": aid, "action": "link", "path": str(link)})

    # components of removed packages
    for pid in result["packages"]["to_remove"]:
        for cid in packages[pid]["components"]:
            comp = components[cid]
            if comp["kind"] in ("obsidian-plugin", "obsidian-snippet"):
                name = _obsidian_id(cid, comp)
                result["manual"].append("Disable {} in Obsidian › Settings › {}; its files stay in the vault.".format(
                    name, "Community plugins" if comp["kind"] == "obsidian-plugin" else "Appearance › CSS snippets"))
                continue
            if comp["kind"] != "skill":
                continue
            _plan_skill_removal(result, catalog, state, pid, cid, store)

    # skills an earlier Nexo installed and this catalog no longer has (merged into another skill or dropped)
    for cid in sorted(set(state["skills"]) - set(components)):
        copy = store / cid
        if is_link(copy) or copy.exists() and (not copy.is_dir() or tree_hashes(copy) != state["skills"][cid]["files"]):
            result["conflicts"].append({"component": cid, "path": str(copy), "reason": "Nexo no longer ships this skill, but you "
                                        "modified it; kept with its links (delete it yourself if you no longer want it)"})
            continue
        _plan_skill_removal(result, catalog, state, "retired", cid, store)
    return result


def _plan_obsidian(result, pid, cid, comp, vault_info, installed, include_obsidian_manual=True):
    action = result["actions"].append
    if vault_info is None or vault_info["layout"] is None:
        action({"component": cid, "package": pid, "action": "skipped", "detail": "no valid vault configured"})
    elif vault_info["layout"] == "standard":
        action({"component": cid, "package": pid, "action": "template", "detail": "part of the standard vault template"})
    else:
        action({"component": cid, "package": pid, "action": "vault", "detail": "copied into the adopted vault"})
        if include_obsidian_manual and pid not in installed and comp["kind"] == "obsidian-plugin":
            result["manual"].append("Enable {} in Obsidian › Settings › Community plugins (or rerun the installer with "
                                    "Obsidian closed).".format(_obsidian_id(cid, comp)))


def _plan_skill_removal(result, catalog, state, pid, cid, store):
    copy = store / cid
    for aid in state.get("links", {}).get(cid, []):
        folder = agent_skills_dir(catalog["agents"][aid]) if aid in catalog["agents"] else None
        if folder is None:
            continue
        link = folder / cid
        if is_link(folder):
            if is_link(link) or link.exists():
                result["manual"].append("{}'s skills folder {} is a symbolic link or junction to another folder; Nexo does not write through it. Remove {} "
                                        "from it yourself.".format(catalog["agents"][aid].get("name", aid), folder, cid))
        elif _points_to(link, copy):
            result["actions"].append({"component": cid, "package": pid, "agent": aid, "action": "unlink", "path": str(link)})
        elif is_link(link) or link.exists():
            result["conflicts"].append({"component": cid, "agent": aid, "path": str(link), "reason": "not Nexo's link; left untouched"})
    recorded = state["skills"].get(cid)
    if recorded is None or not copy.exists():
        return
    if not is_link(copy) and copy.is_dir() and tree_hashes(copy) == recorded["files"]:
        result["actions"].append({"component": cid, "package": pid, "action": "delete", "path": str(copy)})
    else:
        result["conflicts"].append({"component": cid, "path": str(copy), "reason": "modified after installation; kept (delete it yourself if you no longer want it)"})


# ---------------------------------------------------------------- apply

def _record_skill(state, cid, path):
    """Record the copy at once: if a later step fails, the next run must know that this folder is Nexo's."""
    state["skills"][cid] = {"files": tree_hashes(path)}
    _write_json(state_path(), state)


def apply(add=(), remove=(), agents=None, vault=None, catalog=None, apply_obsidian=True):
    """Execute the plan of the same arguments. Idempotent; safe to rerun after an interruption."""
    catalog = catalog or load_catalog()
    with _lock():
        state = load_state()
        result = plan(add, remove, agents, vault, catalog, state, include_obsidian_manual=apply_obsidian)
        components = catalog["components"]
        store = store_dir()
        done = []
        obsidian = {}
        links = state.setdefault("links", {})
        for item in result["actions"]:
            kind, cid = item["action"], item["component"]
            path = Path(item["path"]) if "path" in item else None
            if kind in ("install", "restore"):
                _copy_skill(Path(components[cid]["source"]), path)
                _record_skill(state, cid, path)
            elif kind == "update":
                _replace_skill(Path(components[cid]["source"]), path)
                _record_skill(state, cid, path)
            elif kind == "adopt":
                _record_skill(state, cid, path)
            elif kind == "link":
                path.parent.mkdir(parents=True, exist_ok=True)
                osfiles.link_folder(store / cid, path)
            elif kind == "unlink":
                if _points_to(path, store / cid):
                    osfiles.remove(path)
            elif kind == "delete":
                osfiles.remove_tree(path)
                state["skills"].pop(cid, None)
            elif kind == "vault":
                if not apply_obsidian:
                    continue
                obsidian.setdefault(components[cid]["kind"], []).append(_obsidian_id(cid, components[cid]))
            elif kind != "linked":
                continue
            if kind in ("link", "linked") and item["agent"] not in links.setdefault(cid, []):
                links[cid].append(item["agent"])
            if kind == "unlink" and item["agent"] in links.get(cid, []):
                links[cid].remove(item["agent"])
            if kind != "linked":
                done.append(item)
        if obsidian and apply_obsidian:
            from .obsidian import install_plugin

            result["obsidian"] = install_plugin(result["vault"]["path"], enable=False,
                                                plugin_ids=obsidian.get("obsidian-plugin", []),
                                                snippet=bool(obsidian.get("obsidian-snippet")))
        now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()
        for pid in result["packages"]["to_remove"]:
            state["packages"].pop(pid, None)
        for pid in result["packages"]["selected"]:
            entry = state["packages"].setdefault(pid, {"installed_at": now})
            entry["version"] = __version__
        for pid in set(state["packages"]) - set(catalog["packages"]):  # Nexo no longer ships it: nothing left to update or remove
            state["packages"].pop(pid)
        for cid in set(state["skills"]) - set(components):  # a retired skill whose copy is already gone
            if not (store / cid).exists() and not is_link(store / cid):
                state["skills"].pop(cid)
        state["links"] = {cid: aids for cid, aids in state.get("links", {}).items() if aids and cid in state["skills"]}
        state["agents"] = sorted(set(state["agents"]) | set(result["agents"]))
        state["nexo_version"] = __version__
        _write_json(state_path(), state)
    result["applied"] = done
    result["changed"] = bool(done)
    result["state"] = str(state_path())
    result["ok"] = True
    return result


# ---------------------------------------------------------------- status and verification

def status(vault=None, catalog=None):
    catalog = catalog or load_catalog()
    state = load_state()
    source = None
    install_state = nexo_home() / "install-state.json"
    if install_state.is_file():
        try:
            source = json.loads(install_state.read_text(encoding="utf-8")).get("source")
        except ValueError:
            source = None
    report = verify(catalog=catalog, state=state)
    info = _vault_info(vault)
    if info and not Path(info["path"]).is_dir():
        report["problems"].append("the vault {} is not there (is it on a drive that is not connected?)".format(info["path"]))
    return {
        "ok": not report["problems"],
        "nexo_version": __version__,
        "state": str(state_path()),
        "source": source,
        "vault": info,
        "packages": [{"id": pid, "version": state["packages"][pid].get("version"),
                      "update_available": state["packages"][pid].get("version") != __version__}
                     for pid in catalog["packages"] if pid in state["packages"]],
        "not_installed": [pid for pid in catalog["packages"] if pid not in state["packages"]],
        "agents": detect_agents(catalog),
        "skills": report["skills"],
        "problems": report["problems"],
    }


def verify(catalog=None, state=None):
    """Check every installed skill copy and link. Writes nothing."""
    catalog = catalog or load_catalog()
    state = state if state is not None else load_state()
    store = store_dir()
    skills, problems = [], []
    for pid in state["packages"]:
        if pid not in catalog["packages"]:
            problems.append("installed package {} is no longer in the catalog".format(pid))
            continue
        for cid in catalog["packages"][pid]["components"]:
            if catalog["components"][cid]["kind"] != "skill":
                continue
            copy, recorded = store / cid, state["skills"].get(cid)
            if recorded is None:
                integrity = "not-installed"
            elif not copy.is_dir() or is_link(copy):
                integrity = "missing"
            elif tree_hashes(copy) != recorded["files"]:
                integrity = "modified"
            else:
                integrity = "ok"
            links = {}
            for aid in state["agents"]:
                if aid not in catalog["agents"]:
                    continue
                folder = agent_skills_dir(catalog["agents"][aid])
                if folder is None or is_link(folder):
                    links[aid] = "manual"
                    continue
                link = folder / cid
                links[aid] = "ok" if _points_to(link, copy) else ("foreign" if (is_link(link) or link.exists()) else "missing")
            skills.append({"id": cid, "package": pid, "integrity": integrity, "links": links})
            if integrity in ("missing", "not-installed"):
                problems.append("skill {} is {}; run `nexo packages apply --yes` to restore it".format(cid, integrity))
            for aid, value in links.items():
                if value == "missing" and integrity != "not-installed":
                        problems.append("skill {} is not linked for {}; run `nexo packages apply --yes` to link it".format(cid, aid))
    for cid in sorted(set(state["skills"]) - set(catalog["components"])):
        copy = store / cid
        if copy.is_dir() and not is_link(copy) and tree_hashes(copy) == state["skills"][cid]["files"]:
            problems.append("skill {} is no longer part of Nexo; run `nexo packages apply --yes` to remove it".format(cid))
    return {"ok": not problems, "skills": skills, "problems": problems}


def catalog_report(catalog=None):
    catalog = catalog or load_catalog()
    state = load_state()
    packages = []
    for pid, pkg in catalog["packages"].items():
        packages.append({
            **{key: pkg[key] for key in ("id", "name", "category", "summary", "description", "required",
                                         "recommended", "requires", "components", "prerequisites")},
            "installed": pid in state["packages"],
            "installed_version": state["packages"].get(pid, {}).get("version"),
        })
    components = {cid: {key: comp[key] for key in ("kind", "summary", "package") if key in comp}
                  for cid, comp in catalog["components"].items()}
    return {"ok": True, "categories": list(CATEGORIES), "packages": packages, "components": components,
            "agents": detect_agents(catalog)}
