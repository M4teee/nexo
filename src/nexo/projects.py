"""Worktree-aware Git project identity, profiles, and context packs.

Project commands never create Nexo state (locks, journals) inside external
repositories: every file they write is a new file created exclusively.
"""

import json
import os
import subprocess
import tomllib
from pathlib import Path

from .config import load_project_config, validate_project_config
from .errors import ValidationError
from .notes import single_line
from .transaction import atomic_write_new

PROFILE_NAME = ".nexo-project.toml"
# Replacement objects could make Git report a different history than the
# one a merge would use, so they are always ignored.
_GIT_ENV = {"LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"}


def git(cwd, *args, check=True, binary=False):
    """Run git without a shell; arguments are never interpreted by a shell."""
    try:
        result = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=not binary, env={**os.environ, **_GIT_ENV})
    except FileNotFoundError as exc:
        raise ValidationError("Git is not installed or not on PATH.") from exc
    if check and result.returncode:
        message = result.stderr.decode("utf-8", "replace") if binary else result.stderr
        raise ValidationError(message.strip() or "git {} failed".format(args[0] if args else ""))
    return result


def resolve_commit(cwd, revision):
    """Resolve a user-supplied revision to a full commit id, rejecting options."""
    if not isinstance(revision, str) or not revision.strip() or revision.startswith("-") or any(char in revision for char in "\x00\r\n"):
        raise ValidationError("Invalid base revision: {!r}".format(revision))
    result = git(cwd, "rev-parse", "--verify", "--quiet", "--end-of-options", revision + "^{commit}", check=False)
    if result.returncode:
        raise ValidationError("Base revision does not resolve to a commit: {}".format(revision))
    return result.stdout.strip()


def discover_project(start):
    """Identify the active checkout and the repository it belongs to.

    ``common_dir`` identifies the repository shared by all worktrees.
    ``canonical_root`` is the main checkout, or None for bare repositories.
    """
    active = Path(start).expanduser().absolute()
    if not active.is_dir():
        raise ValidationError("Project path is not a directory: {}".format(active))
    result = git(active, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir", check=False)
    lines = result.stdout.splitlines()
    if result.returncode or len(lines) != 3:
        raise ValidationError("Not inside a Git working tree: {}".format(active))
    active_root, git_dir, common_dir = (Path(line).resolve() for line in lines)
    canonical_root = None
    listing = git(active_root, "worktree", "list", "--porcelain").stdout.split("\n\n")[0].splitlines()
    if listing and listing[0].startswith("worktree ") and "bare" not in listing[1:]:
        canonical_root = Path(listing[0][len("worktree "):]).resolve()
    return {"active_root": active_root, "canonical_root": canonical_root, "common_dir": common_dir, "git_dir": git_dir, "is_worktree": git_dir != common_dir}


def find_profile(info):
    """The active checkout's profile, else the main checkout's (shared by worktrees)."""
    for root in (info["active_root"], info["canonical_root"]):
        if root is not None and (root / PROFILE_NAME).is_file():
            return root / PROFILE_NAME
    return None


def load_project_profile(start, required=True):
    info = discover_project(start)
    path = find_profile(info)
    if path is None:
        if required:
            raise ValidationError("No {} found in the active or main checkout; run `nexo project init`.".format(PROFILE_NAME))
        return info, None, {"schema_version": 1, "name": info["active_root"].name}
    return info, path, load_project_config(path)


def initialize_project(start, name):
    name = single_line(name, "Project name")
    if len(name) > 200:
        raise ValidationError("Project name must be at most 200 characters.")
    info = discover_project(start)
    text = "schema_version = 1\nname = {}\n".format(json.dumps(name, ensure_ascii=False))
    validate_project_config(tomllib.loads(text))
    atomic_write_new(info["active_root"], PROFILE_NAME, text.encode("utf-8"))
    return {"status": "initialized", "profile": str(info["active_root"] / PROFILE_NAME), "active_root": str(info["active_root"])}


def _info_json(info):
    return {"active_root": str(info["active_root"]), "canonical_root": str(info["canonical_root"]) if info["canonical_root"] else None, "is_worktree": info["is_worktree"]}


def project_check(start):
    info, profile_path, profile = load_project_profile(start)
    status = git(info["active_root"], "status", "--porcelain=v1", "--branch").stdout.splitlines()
    return {"ok": True, "name": profile["name"], "profile": str(profile_path), **_info_json(info), "status": status}


def project_context(start, base=None, *, require_profile=True):
    from .context import MAX_CONTEXT_FILE_BYTES, bounded_file_text

    info, _, profile = load_project_profile(start, required=require_profile)
    root = info["active_root"]
    parts = ["# Project context: {}".format(profile["name"]), "", "Active checkout: `{}`".format(root), "Linked worktree: {}".format("yes" if info["is_worktree"] else "no"), ""]
    for name in ("AGENTS.md", "README.md"):
        try:
            content = bounded_file_text(root, name)
        except ValidationError as exc:
            parts.extend(["## {}".format(name), "", "(skipped: {})".format(exc), ""])
            continue
        if content is not None:
            parts.extend(["## {}".format(name), "", content.strip(), ""])
    if base is not None:
        commit = resolve_commit(root, base)
        diff = git(root, "diff", "--stat", "--no-ext-diff", "--no-textconv", commit, "--").stdout.strip()
        untracked = git(root, "ls-files", "--others", "--exclude-standard").stdout.splitlines()
        section = (diff or "No tracked changes.") + "\n\nUntracked files: {}".format(len(untracked))
        parts.extend(["## Changes since {}".format(commit), "", section[:MAX_CONTEXT_FILE_BYTES], ""])
    return "\n".join(parts).rstrip() + "\n"
