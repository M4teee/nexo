"""The templates and roles a project can use: the ones of Nexo and the ones the user saved."""

from . import workflows as wf
from .errors import ValidationError
from .work_model import ARTIFACT_KINDS, Check, actor


def all_roles(library):
    roles = wf.builtin_roles()
    for entry in library.get("roles", []):
        roles[entry["id"]] = dict(entry["versions"][-1]["definition"], builtin=False,
                                  version=entry["versions"][-1]["version"])
    return roles


def all_templates(library):
    roles = all_roles(library)
    templates = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    for entry in library.get("templates", []):
        latest = entry["versions"][-1]
        templates[entry["id"]] = wf.normalize_template(latest["definition"], roles, tuple(ARTIFACT_KINDS))
    return templates


def resolve_template(library, tid, version=None):
    if not tid:
        raise ValidationError("Name a workflow template (\"template\"); see `nexo work templates`.")
    roles = all_roles(library)
    for entry in library.get("templates", []):
        if entry["id"] == tid:
            versions = entry["versions"]
            chosen = versions[-1] if version is None else next((v for v in versions if v["version"] == version), None)
            if chosen is None:
                raise ValidationError("Template {} has no version {}.".format(tid, version))
            return wf.normalize_template(chosen["definition"], roles, tuple(ARTIFACT_KINDS))
    builtin = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    if tid not in builtin:
        raise ValidationError("Unknown template {!r}; known: {}.".format(tid, ", ".join(sorted(all_templates(library)))))
    if version is not None and version != builtin[tid]["version"]:
        raise ValidationError("Built-in template {} is at version {}.".format(tid, builtin[tid]["version"]))
    return builtin[tid]


def _template_save(ctx, op):
    check = Check()
    check.unknown(op, ("definition", "note"), "template.save")
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    definition = op.get("definition")
    if not isinstance(definition, dict):
        raise ValidationError("\"definition\" is the template: id, name, stage list (see `nexo work templates "
                              "--show <id>`).")
    roles = all_roles(ctx.library)
    builtin = wf.builtin_templates(tuple(ARTIFACT_KINDS), roles)
    if definition.get("id") in builtin:
        raise ValidationError("{} is a built-in template; save your version under a new id (keep \"base\": \"{}\" "
                              "to remember where it came from).".format(definition["id"], definition["id"]))
    entry = next((e for e in ctx.library["templates"] if e["id"] == definition.get("id")), None)
    version = entry["versions"][-1]["version"] + 1 if entry else 1
    template = wf.normalize_template(dict(definition, version=version), roles, tuple(ARTIFACT_KINDS))
    source = wf.template_source(template)
    if entry and wf.template_source(wf.normalize_template(entry["versions"][-1]["definition"], roles,
                                                          tuple(ARTIFACT_KINDS))) == dict(source, version=version - 1):
        raise ValidationError("Nothing changed since version {}.".format(version - 1))
    if entry is None:
        entry = {"id": template["id"], "versions": []}
        ctx.library["templates"].append(entry)
    entry["versions"].append({"version": version, "definition": source, "saved": ctx.now, "by": actor(op),
                              "note": note})
    ctx.result["template"] = {"id": template["id"], "version": version}
    ctx.log(actor(op), "template.save", template["id"], "version {}".format(version))


def _role_save(ctx, op):
    check = Check()
    check.unknown(op, ("definition", "note"), "role.save")
    note = check.text(op.get("note"), "note", limit=600)
    check.done()
    definition = op.get("definition")
    if not isinstance(definition, dict):
        raise ValidationError("\"definition\" is the role: id, name, category, writes, responsibilities...")
    if definition.get("id") in wf.builtin_roles():
        raise ValidationError("{} is a built-in role; save yours under a new id.".format(definition["id"]))
    role = wf.normalize_role(definition)
    role.pop("builtin")
    entry = next((e for e in ctx.library["roles"] if e["id"] == role["id"]), None)
    if entry and entry["versions"][-1]["definition"] == role:
        raise ValidationError("Nothing changed since version {}.".format(entry["versions"][-1]["version"]))
    if entry is None:
        entry = {"id": role["id"], "versions": []}
        ctx.library["roles"].append(entry)
    version = len(entry["versions"]) + 1
    entry["versions"].append({"version": version, "definition": role, "saved": ctx.now, "by": actor(op), "note": note})
    ctx.result["role"] = {"id": role["id"], "version": version}
    ctx.log(actor(op), "role.save", role["id"], "version {}".format(version))


HANDLERS = {"template.save": _template_save, "role.save": _role_save}
