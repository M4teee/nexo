"""Install portable agent instructions and skills without replacing user files."""

from importlib import resources
from pathlib import Path

from .errors import ConflictError, ValidationError
from .paths import checked_target
from .transaction import atomic_write_new_batch

SKILLS_DIR = ".nexo/skills"


def agent_resources():
    data = resources.files("nexo").joinpath("data")
    found = {"AGENTS.md": data.joinpath("project-AGENTS.md").read_bytes()}
    for skill in sorted(data.joinpath("agent-skills").iterdir(), key=lambda node: node.name):
        if skill.is_dir():
            found["{}/{}/SKILL.md".format(SKILLS_DIR, skill.name)] = skill.joinpath("SKILL.md").read_bytes()
    return found


def install_agents(target):
    """Install AGENTS.md (only if absent) and the Nexo skills; all-or-nothing for new files."""
    root = Path(target).expanduser().absolute()
    if not root.is_dir():
        raise ValidationError("Install target must be an existing directory: {}".format(root))
    pending, skipped = {}, []
    for relative, data in agent_resources().items():
        path = checked_target(root, relative)
        if not path.exists():
            pending[relative] = data
        elif not path.is_file():
            raise ConflictError("Install target is not a regular file: {}".format(relative))
        elif path.read_bytes() == data:
            skipped.append(relative)
        elif relative == "AGENTS.md":
            skipped.append("AGENTS.md (existing file preserved)")
        else:
            raise ConflictError("Existing skill differs; refusing to overwrite: {}".format(relative))
    installed = atomic_write_new_batch(root, pending) if pending else []
    return {"installed": installed, "skipped": skipped}
