"""Canonical installer for the Nexo system (CLI, vault, packages/skills, Obsidian plugins, CSS snippet, City check).

Implements the standard documented in ``docs/install/standard.md`` and the
conversational setup protocol in ``docs/install/protocol.md``. Usually run
through ``./install.sh`` (macOS, Linux and Git Bash) or ``install.cmd``
(Windows), which take the same options. Standard library only, Python 3.11+.

    ./install.sh --catalog              list available packages and detected agents (writes nothing)
    ./install.sh --status               show installed packages, skills, links and problems (writes nothing)
    ./install.sh --check --vault PATH   plan only: detect, check prerequisites, plan packages; write nothing
    ./install.sh --vault PATH           install or upgrade everything; idempotent and safe to rerun
    ./install.sh --vault PATH --adopt   manage an existing non-Nexo folder without touching its notes
    ./install.sh --packages IDS         add packages (comma list or `recommended`)
    ./install.sh --remove IDS           remove optional packages (never deletes vault files)
    ./install.sh --agents IDS           agents to link skills into (default: every detected verified agent)
    ./install.sh --no-update            plan template updates on an existing Nexo vault without applying
    ./install.sh --no-enable            copy plugins and snippet without editing Obsidian settings
    ./install.sh --no-cli               use this checkout's src/ instead of installing into a venv
    ./install.sh --reinstall            reinstall the CLI even when the installed version matches
    ./install.sh --open                 open the vault in Obsidian after a successful installation
    ./install.sh --yes                  do not ask for confirmation (required without a terminal, once the user approved the plan)
    ./install.sh --json                 print one machine-readable JSON report
    ./install.sh --uninstall            remove Nexo plugins and snippet (after backup) and disable them
    ./install.sh --restore [NAME]       restore a plugin/snippet backup (latest by default)
    ./install.sh --list-backups         list plugin/snippet backups for the vault
    ./install.sh --dev                  contributor setup: .venv, editable install, builds, tests, privacy scan

Environment overrides:
    NEXO_HOME              default ~/.local/share/nexo (venv, skills, packages.json, install-state.json)
    NEXO_BIN_DIR           default ~/.local/bin (nexo launcher)
    CODEX_HOME             default ~/.codex (Codex skills directory)
    XDG_CONFIG_HOME        default ~/.config (nexo/config.toml)
    NEXO_BACKUP_DIR        overrides the per-user Obsidian plugin/snippet backup directory
    NEXO_OBSIDIAN_CONFIG   overrides Obsidian's obsidian.json registry path
    NEXO_OBSIDIAN_RUNNING  "1" or "0" to bypass Obsidian process detection
"""

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.parse

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
try:
    from nexo import osfiles
except ImportError:
    sys.exit("error: this does not look like a complete Nexo checkout (src/nexo/osfiles.py is missing). Clone the repository again.")
WINDOWS = osfiles.WINDOWS
TEMPLATE_OBSIDIAN = os.path.join(ROOT, "src", "nexo", "data", "vault-template", ".obsidian")
PLUGIN_FILES = ("main.js", "manifest.json", "styles.css")
COMMUNITY = "community-plugins.json"
APPEARANCE = "appearance.json"
SNIPPET_ID = "nexo"
SNIPPET_REL = os.path.join("snippets", "{}.css".format(SNIPPET_ID))
INSTALLER = ".\\install.cmd" if WINDOWS else "./install.sh"  # as typed in the checkout, in PowerShell and in CMD
LAUNCHER_MARKER = "# nexo launcher (managed by Nexo's installer)"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
TOTAL_STAGES = 12


class InstallError(Exception):
    """A user-actionable problem; the message explains how to fix it."""


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def say(message="", quiet=False):
    if not quiet:
        print(message, flush=True)


# ---------- paths and environment ----------

def nexo_home():
    override = os.environ.get("NEXO_HOME")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(os.path.abspath(os.path.expanduser("~")), ".local", "share", "nexo")


def nexo_bin_dir():
    override = os.environ.get("NEXO_BIN_DIR")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    return os.path.join(os.path.abspath(os.path.expanduser("~")), ".local", "bin")


def user_config_path():
    explicit = os.environ.get("NEXO_CONFIG")
    if explicit:
        return os.path.abspath(os.path.expanduser(explicit))
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = os.path.abspath(os.path.expanduser(xdg)) if xdg else os.path.join(
        os.path.abspath(os.path.expanduser("~")), ".config"
    )
    return os.path.join(base, "nexo", "config.toml")


def configured_vault():
    """The vault recorded in the user's configuration. When it is not there, nothing else is taken for it."""
    try:
        with open(user_config_path(), "rb") as handle:
            vault = tomllib.load(handle).get("vault")
    except (OSError, tomllib.TOMLDecodeError):
        return None
    vault = os.path.abspath(os.path.expanduser(vault)) if isinstance(vault, str) and vault.strip() else None
    if vault and not os.path.isdir(vault):
        raise InstallError("Nexo works with the vault {}, and that folder is not there now (is it on a drive that is not connected?). "
                           "Connect it, or name another vault with --vault PATH. Nothing was changed.".format(vault))
    return vault


def backup_root():
    if os.environ.get("NEXO_BACKUP_DIR"):
        return os.path.abspath(os.path.expanduser(os.environ["NEXO_BACKUP_DIR"]))
    home = os.path.abspath(os.path.expanduser("~"))
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support", "Nexo")
    else:  # not AppData on Windows: the Python of the Microsoft Store sees a private copy of it
        base = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "nexo")
    return os.path.join(base, "obsidian-plugin-backups")


def vault_key(vault):
    name = "".join(c if c.isalnum() or c in "-_" else "-" for c in os.path.basename(os.path.normpath(vault))) or "vault"
    return "{}-{}".format(name, digest(os.path.realpath(vault).encode("utf-8"))[:8])


def write_atomic(path, data, mode=None):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".nexo-tmp-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        osfiles.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------- packaged repository assets ----------

def repo_version():
    init_file = os.path.join(ROOT, "src", "nexo", "__init__.py")
    if not os.path.isfile(init_file):
        raise InstallError("This does not look like a complete Nexo checkout (src/nexo/__init__.py is missing).")
    with open(init_file, encoding="utf-8") as handle:
        match = re.search(r'^__version__\s*=\s*"([^"]+)"', handle.read(), re.MULTILINE)
    if not match:
        raise InstallError("Could not read Nexo version from src/nexo/__init__.py.")
    return match.group(1)


def packaged_plugins():
    """Return {plugin_id: {filename: bytes}} for every plugin in the vault template, sorted by id."""
    plugins_dir = os.path.join(TEMPLATE_OBSIDIAN, "plugins")
    if not os.path.isdir(plugins_dir):
        raise InstallError("Vault template plugins directory is missing; clone the repository again.")
    found = {}
    for entry in sorted(os.listdir(plugins_dir)):
        folder = os.path.join(plugins_dir, entry)
        if not os.path.isdir(folder) or osfiles.is_link(folder):
            continue
        files = {}
        for name in PLUGIN_FILES:
            filepath = os.path.join(folder, name)
            if not os.path.isfile(filepath):
                raise InstallError(
                    "Packaged template plugin {} is missing {}; rebuild the plugins.".format(entry, name)
                )
            with open(filepath, "rb") as handle:
                files[name] = handle.read()
        manifest = json.loads(files["manifest.json"].decode("utf-8"))
        if manifest.get("id") != entry:
            raise InstallError("Packaged template plugin {} has mismatched manifest id.".format(entry))
        found[entry] = files
    if not found:
        raise InstallError("No packaged Obsidian plugins found in the vault template.")
    return found


def packaged_plugin_versions(plugins=None):
    plugins = packaged_plugins() if plugins is None else plugins
    return {
        pid: json.loads(files["manifest.json"].decode("utf-8")).get("version")
        for pid, files in plugins.items()
    }


def packaged_snippet():
    path = os.path.join(TEMPLATE_OBSIDIAN, SNIPPET_REL)
    if not os.path.isfile(path):
        raise InstallError("Packaged CSS snippet {} is missing from the vault template.".format(SNIPPET_REL))
    with open(path, "rb") as handle:
        return handle.read()


# ---------- platform and tool detection ----------

def detect_git():
    exe = shutil.which("git")
    if not exe:
        return {"found": False, "path": None, "version": None}
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, encoding="utf-8", errors="replace", timeout=10)
        version = proc.stdout.strip() if proc.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        version = None
    return {"found": True, "path": exe, "version": version}


def detect_obsidian_app():
    if sys.platform == "darwin":
        for path in (
            "/Applications/Obsidian.app",
            os.path.join(os.path.expanduser("~"), "Applications", "Obsidian.app"),
        ):
            if os.path.isdir(path):
                return {"found": True, "path": path, "method": "app_bundle"}
        return {"found": False, "path": None, "method": None}
    if sys.platform.startswith("linux"):
        exe = shutil.which("obsidian")
        if exe:
            return {"found": True, "path": exe, "method": "path"}
        for flatpak_dir in (
            "/var/lib/flatpak/app/md.obsidian.Obsidian",
            os.path.join(os.path.expanduser("~"), ".local", "share", "flatpak", "app", "md.obsidian.Obsidian"),
        ):
            if os.path.isdir(flatpak_dir):
                return {"found": True, "path": flatpak_dir, "method": "flatpak"}
        flatpak = shutil.which("flatpak")
        if flatpak:
            try:
                proc = subprocess.run(
                    [flatpak, "info", "md.obsidian.Obsidian"],
                    capture_output=True,
                    encoding="utf-8", errors="replace",
                    timeout=10,
                )
                if proc.returncode == 0:
                    return {"found": True, "path": "md.obsidian.Obsidian", "method": "flatpak"}
            except (OSError, subprocess.SubprocessError):
                pass
        for snap_path in ("/snap/bin/obsidian", "/snap/obsidian/current"):
            if os.path.exists(snap_path):
                return {"found": True, "path": snap_path, "method": "snap"}
    if WINDOWS:
        for variable, folder in (("LOCALAPPDATA", os.path.join("Programs", "Obsidian")), ("LOCALAPPDATA", "Obsidian"),
                                 ("ProgramFiles", "Obsidian")):
            path = os.path.join(os.environ.get(variable, ""), folder, "Obsidian.exe")
            if os.environ.get(variable) and os.path.isfile(path):
                return {"found": True, "path": path, "method": "program"}
    return {"found": False, "path": None, "method": None}


def detect_js_runtime():
    if os.path.exists(JSC):
        return {"found": True, "runtime": "jsc", "path": JSC}
    node = shutil.which("node")
    if node:
        return {"found": True, "runtime": "node", "path": node}
    return {"found": False, "runtime": None, "path": None}


def obsidian_running():
    forced = os.environ.get("NEXO_OBSIDIAN_RUNNING")
    if forced in ("0", "1"):
        return forced == "1"
    try:
        if sys.platform.startswith("win"):
            proc = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq Obsidian.exe", "/NH"],
                capture_output=True,
                encoding="utf-8", errors="replace",
                timeout=10,
            )
            return "obsidian.exe" in proc.stdout.lower() if proc.returncode == 0 else None
        name = "Obsidian" if sys.platform == "darwin" else "obsidian"
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None  # unknown: treated as running (safe side)


def bin_dir_on_path(bin_dir):
    def key(path):
        return os.path.normcase(os.path.realpath(path) if os.path.exists(path) else os.path.abspath(path))
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        if not entry:
            continue
        if key(os.path.abspath(os.path.expanduser(entry.strip('"')))) == key(bin_dir):
            return True
    return False


def path_step(bin_dir):
    """How to add the folder of the `nexo` command to PATH, which this installer never changes itself."""
    if WINDOWS:
        return ("Add {} to your PATH: run this in PowerShell, and then open a new terminal: [Environment]::SetEnvironmentVariable('Path', "
                "[Environment]::GetEnvironmentVariable('Path', 'User') + ';{}', 'User')").format(bin_dir, bin_dir.replace("'", "''"))
    return 'Add {} to your PATH (for example: export PATH="{}:$PATH" in your shell profile).'.format(bin_dir, bin_dir)


# ---------- Obsidian registry & JSON helpers ----------

def registry_paths():
    if os.environ.get("NEXO_OBSIDIAN_CONFIG"):
        return [os.environ["NEXO_OBSIDIAN_CONFIG"]]
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return [os.path.join(home, "Library", "Application Support", "obsidian", "obsidian.json")]
    if sys.platform.startswith("win"):
        return [
            os.path.join(
                os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming")),
                "obsidian",
                "obsidian.json",
            )
        ]
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return [
        os.path.join(config, "obsidian", "obsidian.json"),
        os.path.join(home, ".var", "app", "md.obsidian.Obsidian", "config", "obsidian", "obsidian.json"),
        os.path.join(home, "snap", "obsidian", "current", ".config", "obsidian", "obsidian.json"),
    ]


def known_vaults():
    """Vaults Obsidian has opened on this machine (from obsidian.json), existing ones only, most recent first."""
    found = []
    for path in registry_paths():
        try:
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        for entry in (data.get("vaults") or {}).values():
            p = entry.get("path") if isinstance(entry, dict) else None
            if isinstance(p, str) and os.path.isdir(p) and p not in [v["path"] for v in found]:
                found.append({"path": p, "open": bool(entry.get("open")), "ts": entry.get("ts") or 0})
    return sorted(found, key=lambda v: (not v["open"], -v["ts"]))


def read_community_plugins(config_dir):
    path = os.path.join(config_dir, COMMUNITY)
    if not os.path.lexists(path):
        return path, None
    if osfiles.is_link(path) or not os.path.isfile(path):
        raise InstallError("{} is not a regular file; fix it, or use --no-enable.".format(path))
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise InstallError(
            "{} is not valid JSON ({}). Nothing was changed. Fix the file, or run again with --no-enable.".format(
                path, exc
            )
        ) from None
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise InstallError(
            "{} must be a JSON list of plugin ids. Nothing was changed; fix it or use --no-enable.".format(path)
        )
    return path, data


def read_appearance(config_dir):
    path = os.path.join(config_dir, APPEARANCE)
    if not os.path.lexists(path):
        return path, None
    if osfiles.is_link(path) or not os.path.isfile(path):
        raise InstallError("{} is not a regular file; fix it, or use --no-enable.".format(path))
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise InstallError(
            "{} is not valid JSON ({}). Nothing was changed. Fix the file, or run again with --no-enable.".format(
                path, exc
            )
        ) from None
    if not isinstance(data, dict):
        raise InstallError(
            "{} must be a JSON object. Nothing was changed; fix it or use --no-enable.".format(path)
        )
    if "enabledCssSnippets" in data:
        snippets = data["enabledCssSnippets"]
        if not isinstance(snippets, list) or not all(isinstance(x, str) for x in snippets):
            raise InstallError(
                "{} field enabledCssSnippets must be a list of strings. Nothing was changed; fix it or use --no-enable.".format(
                    path
                )
            )
    return path, data


def _read_community_plugins_lenient(config_dir):
    try:
        _, data = read_community_plugins(config_dir)
        return data
    except InstallError:
        return None


def _read_appearance_lenient(config_dir):
    try:
        _, data = read_appearance(config_dir)
        return data
    except InstallError:
        return None


# ---------- vault path resolution & validation ----------

def validate_vault_path(raw_path):
    """Validate that raw_path is a safe vault destination; return its absolute path."""
    expanded = os.path.expanduser(raw_path)
    abs_path = os.path.abspath(expanded)
    if osfiles.is_link(abs_path):
        raise InstallError("Refusing a symbolic link as vault root: {}".format(abs_path))
    if os.path.exists(abs_path) and not os.path.isdir(abs_path):
        raise InstallError("Vault path exists and is not a directory: {}".format(abs_path))
    real_path = os.path.realpath(abs_path)
    if os.path.dirname(real_path) == real_path:
        raise InstallError("Refusing the filesystem root ({}) as vault path.".format(real_path))
    home_real = os.path.realpath(os.path.expanduser("~"))
    if os.path.normcase(real_path) == os.path.normcase(home_real):
        raise InstallError("Refusing the home directory itself as vault path: {}".format(abs_path))
    repo_real = os.path.realpath(ROOT)
    try:
        if os.path.normcase(os.path.commonpath([real_path, repo_real])) == os.path.normcase(repo_real):
            raise InstallError(
                "Refusing a vault path inside the Nexo repository checkout: {}".format(abs_path)
            )
    except ValueError:
        pass
    return abs_path


def resolve_install_vault(args):
    if args.vault:
        return validate_vault_path(args.vault)
    interactive = osfiles.is_terminal(sys.stdin) and not args.yes and not args.json
    if not interactive:
        raise InstallError(
            "--vault PATH is required in non-interactive mode (never guessed). "
            "Example: {} --vault {} --yes".format(INSTALLER, r'"%USERPROFILE%\Documents\Nexo"' if WINDOWS else "~/Documents/Nexo")
        )
    suggested = os.path.join(os.path.expanduser("~"), "Documents", "Nexo")
    vaults = known_vaults()
    if vaults:
        say("Obsidian knows these vaults:")
        for v in vaults:
            say("  - {}{}".format(v["path"], " (open)" if v["open"] else ""))
    answer = input("Vault path [{}]: ".format(suggested)).strip()
    chosen = answer if answer else suggested
    return validate_vault_path(chosen)


def check_selection(args, vault):
    """A mistyped package or agent stops here, before anything is created."""
    flags = [(flag, value) for flag, value in (("--add", args.packages), ("--remove", args.remove), ("--agents", args.agents)) if value]
    if flags:
        command, env = checkout_cli_runner()
        proc, payload = run_cli(command, env, "packages", "plan", *(part for pair in flags for part in pair), "--vault", vault, "--json")
        if proc.returncode == 2:
            raise InstallError("{} Nothing was changed.".format((payload or {}).get("error") or proc.stderr.strip()))


def confirm(args, vault):
    """One question before the first change; without a terminal, --yes is the answer."""
    if args.yes:
        return
    if args.json or not osfiles.is_terminal(sys.stdin):
        raise InstallError("Nothing was changed: there is no terminal to ask in. Show the user the plan (the same command with "
                           "--check) and, once they approve it, repeat it with --yes.")
    packages = args.packages or "the ones already chosen, or the starter set"
    what = {"new": "create the vault {}", "non_nexo": "adopt {} (your notes and folders stay as they are)",
            "existing_nexo": "update the vault {}"}[classify_vault(vault)].format(vault)
    say("Nexo will {}, install the `nexo` command, and link its skills to your AI agents.".format(what))
    say("Packages: {}. See every step without changing anything: {} --check --vault \"{}\"".format(packages, INSTALLER, vault))
    if input("Continue? [Y/n] ").strip().lower() not in ("", "y", "yes", "s", "si", "sí"):
        raise InstallError("Cancelled. Nothing was changed.")


def choose_vault_for_maintenance(args):
    """Resolve vault path for --restore, --uninstall, --list-backups."""
    if args.vault:
        return validate_vault_path(args.vault)
    vaults = known_vaults()
    configured = configured_vault()
    if configured:   # the vault Nexo works with, whatever others Obsidian knows
        if args.list_backups:
            return validate_vault_path(configured)
        vaults = [{"path": configured, "open": False}]
    interactive = osfiles.is_terminal(sys.stdin) and not args.yes
    if not vaults:
        raise InstallError(
            "No Obsidian vault found on this machine. Pass it explicitly: {} --vault PATH".format(INSTALLER)
        )
    if len(vaults) == 1:
        path = vaults[0]["path"]
        if args.yes:
            return validate_vault_path(path)
        if not interactive:
            raise InstallError("Found one vault, {}. Confirm with --yes, or pass --vault PATH.".format(path))
        answer = input("Use vault {}? [Y/n] ".format(path)).strip().lower()
        if answer not in ("", "y", "yes", "s", "si", "sí"):
            raise InstallError("Cancelled. Pass --vault PATH to choose another vault.")
        return validate_vault_path(path)
    if not interactive:
        raise InstallError(
            "Obsidian knows several vaults; choose one with --vault PATH:\n"
            + "\n".join("  " + v["path"] for v in vaults)
        )
    say("Obsidian knows these vaults:")
    for i, v in enumerate(vaults, 1):
        say("  {}. {}{}".format(i, v["path"], "  (open)" if v["open"] else ""))
    answer = input("Choose vault [1-{}]: ".format(len(vaults))).strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(vaults):
        raise InstallError("Cancelled: no vault chosen.")
    return validate_vault_path(vaults[int(answer) - 1]["path"])


def classify_vault(vault):
    """Classify vault path read-only: 'new', 'existing_nexo', or 'non_nexo'."""
    if not os.path.exists(vault):
        return "new"
    if not [name for name in os.listdir(vault) if name != ".nexo"] or _creation_was_interrupted(vault):
        return "new"  # `nexo init` clears what the interruption left and starts again
    if os.path.isfile(os.path.join(vault, ".nexo", "config.toml")):
        return "existing_nexo"
    return "non_nexo"


def _version_of_newer_vault(vault, version):
    """The version of the Nexo that last wrote this vault, if it is newer than this one."""
    def key(text):
        return tuple(int(part) for part in re.findall(r"\d+", text)[:3])
    try:
        with open(os.path.join(vault, ".nexo", "config.toml"), "rb") as handle:
            found = tomllib.load(handle).get("product_version")
    except (OSError, tomllib.TOMLDecodeError):
        return None  # the vault stage says what is wrong with it
    return found if isinstance(found, str) and key(found) > key(version) else None


def _creation_was_interrupted(vault):
    """Whether `nexo init` was stopped halfway in this folder: what is in it is Nexo's, not notes to adopt."""
    folder = os.path.join(vault, ".nexo", "transactions")
    for name in os.listdir(folder) if os.path.isdir(folder) else ():
        try:
            with open(os.path.join(folder, name, "journal.json"), encoding="utf-8") as handle:
                journal = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(journal, dict) and journal.get("operation") == "initialize" and journal.get("state") in ("prepared", "applying"):
            return True
    return False


# ---------- backups ----------

def backups_of(vault):
    folder = os.path.join(backup_root(), vault_key(vault))
    if not os.path.isdir(folder):
        return folder, []
    return folder, sorted(
        (d for d in os.listdir(folder) if os.path.isfile(os.path.join(folder, d, "backup.json"))),
        reverse=True,
    )


def _check_obsidian_symlinks(config_dir, plugin_ids):
    for p in (
        config_dir,
        os.path.join(config_dir, "plugins"),
        os.path.join(config_dir, "snippets"),
        os.path.join(config_dir, SNIPPET_REL),
        os.path.join(config_dir, COMMUNITY),
        os.path.join(config_dir, APPEARANCE),
    ):
        if osfiles.is_link(p):
            raise InstallError("{} is a symbolic link or junction; refusing to follow it.".format(p))
    for pid in plugin_ids:
        plugin_dir = os.path.join(config_dir, "plugins", pid)
        if osfiles.is_link(plugin_dir):
            raise InstallError("{} is a symbolic link or junction; refusing to follow it.".format(plugin_dir))
        if os.path.lexists(plugin_dir) and not os.path.isdir(plugin_dir):
            raise InstallError("{} exists but is not a folder; move it away and run again.".format(plugin_dir))
        if os.path.isdir(plugin_dir):
            for base, dirs, names in os.walk(plugin_dir):
                for name in dirs + names:
                    candidate = os.path.join(base, name)
                    if osfiles.is_link(candidate):
                        raise InstallError(
                            "{} contains a symbolic link ({}); refusing to back it up or replace it.".format(
                                plugin_dir, candidate
                            )
                        )


def make_backup(vault, config_dir, reason, plugin_ids=None):
    """Copy Nexo plugin folders, CSS snippet, community-plugins.json and appearance.json outside the vault."""
    plugin_ids = sorted(packaged_plugins()) if plugin_ids is None else list(plugin_ids)
    _check_obsidian_symlinks(config_dir, plugin_ids)
    folder, _ = backups_of(vault)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = os.path.join(folder, stamp)
    os.makedirs(target)

    plugins_record = {}
    nav_version = None
    for pid in plugin_ids:
        plugin_dir = os.path.join(config_dir, "plugins", pid)
        if os.path.isdir(plugin_dir):
            shutil.copytree(plugin_dir, os.path.join(target, pid))
            version = None
            try:
                with open(os.path.join(plugin_dir, "manifest.json"), encoding="utf-8") as handle:
                    version = json.load(handle).get("version")
            except (OSError, ValueError):
                pass
            if pid == "nexo-navigator":
                nav_version = version
            plugins_record[pid] = {
                "version": version,
                "files": sorted(os.listdir(os.path.join(target, pid))),
            }

    snippet_src = os.path.join(config_dir, SNIPPET_REL)
    has_snippet = False
    if os.path.isfile(snippet_src):
        os.makedirs(os.path.join(target, "snippets"), exist_ok=True)
        shutil.copy2(snippet_src, os.path.join(target, SNIPPET_REL))
        has_snippet = True

    for settings_file in (COMMUNITY, APPEARANCE):
        src = os.path.join(config_dir, settings_file)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(target, settings_file))

    record = {
        "vault": os.path.realpath(vault),
        "config_dir": os.path.basename(config_dir),
        "created": stamp,
        "reason": reason,
        "plugin_version": nav_version,
        "plugins": plugins_record,
        "snippet": has_snippet,
        "files": plugins_record.get("nexo-navigator", {}).get("files", []),
    }
    write_atomic(os.path.join(target, "backup.json"), (json.dumps(record, indent=2) + "\n").encode("utf-8"))
    return target


# ---------- CLI invocation helpers ----------

def checkout_cli_runner():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(ROOT, "src")
    return [sys.executable, "-m", "nexo"], env


def venv_cli_runner(venv_nexo):
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return [venv_nexo], env


def run_cli(cmd_prefix, env, *args, timeout=120):
    proc = subprocess.run(
        [*cmd_prefix, *map(str, args)],
        capture_output=True,
        encoding="utf-8", errors="replace",
        env=env,
        timeout=timeout,
    )
    payload = None
    if "--json" in args:
        lines = [line for line in proc.stdout.splitlines() if line.strip()]
        if lines:
            try:
                payload = json.loads(lines[-1])
            except ValueError:
                payload = None
    return proc, payload


# ---------- 12-stage canonical installer ----------

class StageRunner:
    def __init__(self, quiet=False):
        self.quiet = quiet
        self.stages = []
        self.installed = []
        self.configured = []
        self.manual_actions = []
        self.new_vault = False  # this run created the vault: nobody has set anything in it yet
        self.backups = []
        self.packages = None
        self.agents = []
        self.kept_conflicts = []
        self.plugin_digests = {}

    def add_manual(self, action):
        if action not in self.manual_actions:
            self.manual_actions.append(action)

    def record(self, number, name, status, summary, details=None):
        entry = {
            "number": number,
            "name": name,
            "status": status,
            "summary": summary,
            "timestamp": now_iso(),
            "details": details or {},
        }
        self.stages.append(entry)
        suffix = " ({})".format(summary) if summary else ""
        say("[{}/{}] {} … {}{}".format(number, TOTAL_STAGES, name, status, suffix), quiet=self.quiet)
        return entry

    def has_failed(self):
        return any(s["status"] == "failed" for s in self.stages)


def _stage_detect(runner):
    arch = platform.machine()
    py_ver = platform.python_version()
    details = {
        "os": sys.platform,
        "arch": arch,
        "python": py_ver,
        "python_executable": sys.executable,
    }
    if WINDOWS:
        details["windows_build"] = sys.getwindowsversion().build
    elif sys.platform != "darwin" and not sys.platform.startswith("linux"):
        msg = "Unsupported operating system: {} (Nexo works on macOS, Linux and Windows).".format(sys.platform)
        runner.record(1, "detect", "failed", msg, details)
        return False, details
    runner.record(1, "detect", "ok", "{}/{}, Python {}".format(sys.platform, arch, py_ver), details)
    return True, details


def _stage_prerequisites(runner):
    if sys.version_info < (3, 11):
        hint = (
            "brew install python@3.13"
            if sys.platform == "darwin"
            else "winget install Python.Python.3.13"
            if WINDOWS
            else "install Python 3.11+ with your package manager"
        )
        msg = "Python 3.11+ is required (found {}); {} or download from https://www.python.org/downloads/".format(
            platform.python_version(), hint
        )
        runner.record(2, "prerequisites", "failed", msg, {"python_ok": False})
        return False, {}
    try:
        version = repo_version()
        plugins = packaged_plugins()
        snippet = packaged_snippet()
    except InstallError as exc:
        runner.record(2, "prerequisites", "failed", str(exc), {"checkout_ok": False})
        return False, {}
    git_info = detect_git()
    obs_info = detect_obsidian_app()
    js_info = detect_js_runtime()
    details = {
        "python_ok": True,
        "repo_version": version,
        "plugins": sorted(plugins),
        "plugin_versions": packaged_plugin_versions(plugins),
        "git": git_info,
        "obsidian_app": obs_info,
        "js_runtime": js_info,
    }
    notes = []
    if not git_info["found"]:
        notes.append("git not found (optional)")
    if not obs_info["found"]:
        notes.append("Obsidian not found (optional)")
    if not js_info["found"]:
        notes.append("no JS runtime (City check will be skipped)")
    summary = "; ".join(notes) if notes else "Python {}, git, Obsidian, {}".format(
        platform.python_version(), js_info["runtime"]
    )
    runner.record(2, "prerequisites", "ok", summary, details)
    return True, {
        "version": version,
        "plugins": plugins,
        "snippet": snippet,
        "git": git_info,
        "obsidian_app": obs_info,
        "js_runtime": js_info,
    }


def _venv_program(venv, name):
    return os.path.join(venv, "Scripts", name + ".exe") if WINDOWS else os.path.join(venv, "bin", name)


def _launcher_content(venv_nexo):
    """A script that calls the CLI. On Windows, a copy of the program that pip made for it, which knows where its Python is:
    a .cmd would lose the quotes of the JSON arguments, and Obsidian could not start it."""
    if WINDOWS:
        with open(venv_nexo, "rb") as handle:
            return handle.read()
    return "#!/bin/sh\n{}\nexec {} \"$@\"\n".format(LAUNCHER_MARKER, shlex.quote(venv_nexo)).encode("utf-8")


def _launcher_record():
    """Where Windows keeps the SHA-256 of the launcher that this installer wrote: a program cannot hold the marker."""
    return os.path.join(nexo_home(), "launcher.sha256")


def _record_launcher(content):
    """Also when the launcher is already right: an interruption can leave it written and not its record."""
    if WINDOWS and _recorded(_launcher_record()) != digest(content):
        write_atomic(_launcher_record(), (digest(content) + "\n").encode("ascii"))


def _write_launcher(launcher_path, content):
    try:
        write_atomic(launcher_path, content, mode=None if WINDOWS else 0o755)
        _record_launcher(content)
    except PermissionError as exc:
        raise InstallError("could not write {} ({}). Close the programs that are using `nexo` and run the same command "
                           "again.".format(launcher_path, exc.strerror)) from exc


def _inspect_launcher(launcher_path):
    """Return ('missing'|'managed'|'unmanaged'|'symlink'|'other', detail)."""
    if not os.path.lexists(launcher_path):
        return "missing", None
    if osfiles.is_link(launcher_path):
        return "symlink", os.readlink(launcher_path)
    if not os.path.isfile(launcher_path):
        return "other", "not a regular file"
    try:
        with open(launcher_path, "rb") as handle:
            content = handle.read()
    except OSError as exc:
        return "unmanaged", str(exc)
    if WINDOWS:
        own = [_recorded(_launcher_record())]
        venv_nexo = _venv_program(os.path.join(nexo_home(), "venv"), "nexo")
        if os.path.isfile(venv_nexo):  # an interruption can leave the launcher written and not its record
            own.append(digest(_launcher_content(venv_nexo)))
        return ("managed", content) if digest(content) in own else ("unmanaged", "this installer did not write it")
    if LAUNCHER_MARKER.encode("utf-8") in content.splitlines():
        return "managed", content
    return "unmanaged", "missing Nexo installer marker"


def source_digest():
    """SHA-256 over the package sources of this checkout, so a same-version code change still reinstalls the CLI."""
    digest_ = hashlib.sha256()
    for name in ("pyproject.toml",):
        path = os.path.join(ROOT, name)
        if os.path.isfile(path):
            with open(path, "rb") as handle:
                digest_.update(name.encode() + b"\0" + handle.read() + b"\0")
    src = os.path.join(ROOT, "src", "nexo")
    for current, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git", ".mypy_cache", ".pytest_cache"))
        for name in sorted(files):
            if name.endswith((".pyc", ".pyo")) or name == ".DS_Store":
                continue
            path = os.path.join(current, name)
            with open(path, "rb") as handle:
                digest_.update(os.path.relpath(path, ROOT).replace(os.sep, "/").encode() + b"\0" + handle.read() + b"\0")
    return digest_.hexdigest()


def _source_marker():
    return os.path.join(nexo_home(), "cli-source.sha256")


def _recorded(path):
    """The digest kept in a small file of the installer, or None."""
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read().strip() or None
    except OSError:
        return None


def _installed_venv_version(venv_nexo):
    if not os.path.isfile(venv_nexo):
        return None
    try:
        proc = subprocess.run([venv_nexo, "--version"], capture_output=True, encoding="utf-8", errors="replace", timeout=15)
        if proc.returncode == 0:
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def _venv_works(python):
    """Whether a virtual environment was finished: an interrupted one has a Python and no pip."""
    try:
        return subprocess.run([python, "-E", "-m", "pip", "--version"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _create_venv(folder):
    """Create the virtual environment again from nothing. Raises InstallError, also before emptying a folder that is not one."""
    has_files = osfiles.is_link(folder) or any(names for _, _, names in os.walk(folder))
    if has_files and (osfiles.is_link(folder) or not os.path.isfile(os.path.join(folder, "pyvenv.cfg"))):
        raise InstallError("{} is not a virtual environment made by this installer. Move it away and run the same command again; "
                           "nothing in it was changed.".format(folder))
    proc = subprocess.run([sys.executable, "-m", "venv", "--clear", folder], capture_output=True, encoding="utf-8", errors="replace", timeout=120)
    if proc.returncode != 0:
        raise InstallError("failed to create venv: {}".format((proc.stderr or proc.stdout or "venv creation failed").strip()[-500:]))


def _sources_for_pip(folder):
    """Copy to ``folder`` only what the package is built from. Built in the checkout, pip leaves a ``build`` folder there, and the
    next version would bring back from it the files that no longer exist."""
    shutil.copytree(os.path.join(ROOT, "src", "nexo"), os.path.join(folder, "src", "nexo"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"))
    for name in ("pyproject.toml", "README.md", "LICENSE", "THIRD-PARTY.md", os.path.join("city", "vendor", "LICENSE-three.txt")):
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, name), os.path.join(folder, name))
    return folder


def _stage_cli(runner, args, version):
    if args.no_cli:
        cmd, env = checkout_cli_runner()
        runner.record(
            3,
            "cli",
            "skipped",
            "using checkout (--no-cli)",
            {"mode": "checkout", "python": sys.executable},
        )
        return True, cmd, env

    home = nexo_home()
    venv_dir = os.path.join(home, "venv")
    venv_python = _venv_program(venv_dir, "python")
    venv_nexo = _venv_program(venv_dir, "nexo")
    bin_dir = nexo_bin_dir()
    launcher_path = os.path.join(bin_dir, "nexo.exe" if WINDOWS else "nexo")
    expected_version_str = "nexo {}".format(version)
    installed_ver = _installed_venv_version(venv_nexo)
    current_source = source_digest()
    source_changed = installed_ver == expected_version_str and _recorded(_source_marker()) != current_source
    needs_pip = args.reinstall or installed_ver != expected_version_str or source_changed
    launcher_state, launcher_info = _inspect_launcher(launcher_path)
    if launcher_state == "symlink" and os.path.realpath(launcher_path) == os.path.realpath(venv_nexo):
        launcher_state = "linked"  # a symbolic link to the CLI this installer manages is as good as its own launcher
    on_path = bin_dir_on_path(bin_dir)

    details = {
        "venv": venv_dir,
        "launcher": launcher_path,
        "installed_version": installed_ver,
        "target_version": expected_version_str,
        "launcher_state": launcher_state,
        "bin_dir_on_path": on_path,
        "source_changed": source_changed,
    }

    if args.check:
        plan = []
        if needs_pip:
            action = ("pip install --upgrade into existing venv" if _venv_works(venv_python) else "create venv and pip install --upgrade"
                      ) + " (may download setuptools)"
            if source_changed:
                action += "; the installed code differs from this checkout"
            plan.append(action)
        else:
            plan.append("CLI already at {}".format(expected_version_str))
        status = "ok"
        if launcher_state in ("missing", "managed", "linked"):
            plan.append("write managed launcher {}".format(launcher_path) if launcher_state == "missing" else "keep launcher")
        else:
            status = "manual"
            plan.append("leave existing unmanaged launcher {} untouched".format(launcher_path))
            runner.add_manual(
                "Launcher {} already exists and is not managed by Nexo's installer ({}); inspect or remove it, or invoke {} directly.".format(
                    launcher_path, launcher_info, venv_nexo
                )
            )
        if not on_path:
            status = "manual"
            runner.add_manual(path_step(bin_dir))
        details["plan"] = plan
        runner.record(3, "cli", status, "; ".join(plan), details)
        if installed_ver == expected_version_str and not source_changed:
            cmd, env = venv_cli_runner(venv_nexo)
        else:
            cmd, env = checkout_cli_runner()
        return True, cmd, env

    if needs_pip:
        try:
            os.makedirs(home, exist_ok=True)
            if not _venv_works(venv_python):
                say("  creating virtual environment at {} ...".format(venv_dir), quiet=runner.quiet)
                _create_venv(venv_dir)
            say(
                "  installing Nexo into {} (pip may download setuptools) ...".format(venv_dir),
                quiet=runner.quiet,
            )
            with tempfile.TemporaryDirectory(prefix="nexo-build-") as folder:
                proc = subprocess.run([venv_python, "-m", "pip", "install", "--upgrade", _sources_for_pip(folder)],
                                      capture_output=True, encoding="utf-8", errors="replace", timeout=300)
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "pip install failed").strip()[-500:]
                runner.record(3, "cli", "failed", "pip install failed: {}".format(err), details)
                return False, None, None
        except InstallError as exc:
            runner.record(3, "cli", "failed", str(exc), details)
            return False, None, None
        except (OSError, subprocess.SubprocessError) as exc:
            runner.record(3, "cli", "failed", "CLI installation error: {}".format(exc), details)
            return False, None, None
        runner.installed.append("CLI {} in {}".format(version, venv_dir))
        details["pip_installed"] = True
        try:
            write_atomic(_source_marker(), (current_source + "\n").encode("utf-8"))
        except OSError as exc:  # the CLI works; the next run just reinstalls it once more
            details["source_marker_error"] = str(exc)
    else:
        details["pip_installed"] = False

    new_ver = _installed_venv_version(venv_nexo)
    details["installed_version"] = new_ver
    if new_ver != expected_version_str:
        runner.record(
            3,
            "cli",
            "failed",
            "installed CLI version {!r} does not match expected {!r}".format(new_ver, expected_version_str),
            details,
        )
        return False, None, None

    status = "ok"
    notes = []
    if not needs_pip:
        notes.append("already at {}".format(expected_version_str))
    else:
        notes.append("installed {}".format(expected_version_str))

    desired_launcher = _launcher_content(venv_nexo)
    if launcher_state == "missing" or launcher_state == "managed" and launcher_info != desired_launcher:
        try:
            _write_launcher(launcher_path, desired_launcher)
        except InstallError as exc:
            runner.record(3, "cli", "failed", str(exc), details)
            return False, None, None
        if launcher_state == "missing":
            runner.installed.append("launcher {}".format(launcher_path))
        notes.append("{} launcher {}".format("wrote" if launcher_state == "missing" else "updated", launcher_path))
    elif launcher_state == "linked":
        notes.append("launcher {} links to the managed CLI".format(launcher_path))
    elif launcher_state == "managed":
        _record_launcher(desired_launcher)
        notes.append("launcher up to date")
    else:
        status = "manual"
        reason = "symlink to {}".format(launcher_info) if launcher_state == "symlink" else str(launcher_info)
        notes.append("existing launcher untouched ({})".format(reason))
        runner.add_manual(
            "Launcher {} already exists and is not managed by Nexo's installer ({}); left untouched. "
            "Remove or replace it if you want `nexo` to point to {}.".format(launcher_path, reason, venv_nexo)
        )

    if not on_path:
        status = "manual"
        runner.add_manual(path_step(bin_dir))

    runner.record(3, "cli", status, "; ".join(notes), details)
    cmd, env = venv_cli_runner(venv_nexo)
    return True, cmd, env


def _stage_vault(runner, args, vault, cli_cmd, cli_env):
    kind = classify_vault(vault)
    details = {"vault": vault, "initial_kind": kind}

    if kind == "non_nexo" and not args.adopt:
        msg = (
            "{} is an existing non-empty folder without .nexo/config.toml. "
            "Nothing was modified. Pass --adopt to manage it without touching its notes, or choose a new path."
        ).format(vault)
        runner.record(4, "vault", "failed", msg, details)
        return False, None, details

    if args.check:
        if kind == "new":
            details["layout"] = "standard"
            runner.record(4, "vault", "ok", "would initialize standard Nexo vault with `nexo init`", details)
            return True, "standard", details
        if kind == "non_nexo":
            details["layout"] = "custom"
            runner.record(
                4,
                "vault",
                "ok",
                "would adopt existing folder with `nexo vault adopt` (notes untouched)",
                details,
            )
            return True, "custom", details
        # existing_nexo read-only check
        proc, val = run_cli(cli_cmd, cli_env, "vault", "validate", vault, "--json")
        if proc.returncode != 0 or not (val and val.get("ok")):
            err = (val or {}).get("error") or proc.stderr.strip() or "vault validation failed"
            runner.record(4, "vault", "failed", err, details)
            return False, None, details
        layout = val.get("layout", "standard")
        details["layout"] = layout
        uproc, plan = run_cli(cli_cmd, cli_env, "vault", "update", vault, "--json")
        if uproc.returncode not in (0, 1) or not isinstance(plan, dict) or "actions" not in plan:
            err = (plan or {}).get("error") or uproc.stderr.strip() or "vault update plan failed"
            runner.record(4, "vault", "failed", err, details)
            return False, layout, details
        details["plan"] = plan
        actions_n = len(plan.get("actions", []))
        conflicts = plan.get("conflicts", [])
        if conflicts:
            for c in conflicts:
                runner.add_manual(
                    "Planned update conflict for {} (would write {}); resolve with `nexo vault resolve \"{}\" \"{}\"`. ".format(
                        c["path"], c["artifact"], vault, c["path"]
                    ).strip()
                )
            runner.record(
                4,
                "vault",
                "manual",
                "existing {} vault: {} action(s), {} conflict(s) planned".format(layout, actions_n, len(conflicts)),
                details,
            )
        elif actions_n or plan.get("version_changed"):
            verb = "would skip (--no-update)" if args.no_update else "would apply"
            runner.record(
                4,
                "vault",
                "ok",
                "existing {} vault: {} {} update action(s)".format(layout, verb, actions_n),
                details,
            )
        else:
            runner.record(4, "vault", "ok", "existing {} vault is already up to date".format(layout), details)
        return True, layout, details

    # Real execution
    if kind == "new":
        proc, payload = run_cli(cli_cmd, cli_env, "init", vault, "--json")
        if proc.returncode != 0 or not payload:
            err = (payload or {}).get("error") or proc.stderr.strip() or "nexo init failed"
            runner.record(4, "vault", "failed", err, details)
            return False, None, details
        details.update(layout="standard", action="init", result=payload)
        if payload.get("status") == "initialized":
            runner.installed.append("standard vault at {}".format(vault))
            runner.new_vault = True
        runner.record(4, "vault", "ok", "initialized standard vault ({} files)".format(payload.get("files", 0)), details)
        return True, "standard", details

    if kind == "non_nexo":
        proc, payload = run_cli(cli_cmd, cli_env, "vault", "adopt", vault, "--json")
        if proc.returncode != 0 or not payload:
            err = (payload or {}).get("error") or proc.stderr.strip() or "nexo vault adopt failed"
            runner.record(4, "vault", "failed", err, details)
            return False, None, details
        details.update(layout="custom", action="adopt", result=payload)
        if payload.get("status") == "adopted":
            runner.installed.append("adopted vault metadata (.nexo/) in {}".format(vault))
        runner.record(4, "vault", "ok", "adopted existing folder (layout=custom, notes untouched)", details)
        return True, "custom", details

    # existing_nexo
    proc, val = run_cli(cli_cmd, cli_env, "vault", "validate", vault, "--json")
    if proc.returncode != 0 or not (val and val.get("ok")):
        err = (val or {}).get("error") or proc.stderr.strip() or "vault validation failed"
        runner.record(
            4,
            "vault",
            "failed",
            "{} (try `nexo vault recover \"{}\"`)".format(err, vault),
            details,
        )
        return False, None, details
    layout = val.get("layout", "standard")
    details["layout"] = layout

    uproc, plan = run_cli(cli_cmd, cli_env, "vault", "update", vault, "--json")
    if uproc.returncode not in (0, 1) or not isinstance(plan, dict) or "actions" not in plan:
        err = (plan or {}).get("error") or uproc.stderr.strip() or "vault update plan failed"
        runner.record(4, "vault", "failed", err, details)
        return False, layout, details
    details["plan"] = plan
    has_changes = bool(plan.get("actions") or plan.get("conflicts") or plan.get("version_changed"))

    if args.no_update:
        status = "ok"
        if plan.get("conflicts"):
            status = "manual"
            for c in plan["conflicts"]:
                runner.add_manual(
                    "Pending update conflict for {} (--no-update); review after running `nexo vault update \"{}\" --apply`.".format(
                        c["path"], vault
                    )
                )
        summary = "existing {} vault validated; update skipped (--no-update, {} action(s), {} conflict(s))".format(
            layout, len(plan.get("actions", [])), len(plan.get("conflicts", []))
        )
        runner.record(4, "vault", status, summary, details)
        return True, layout, details

    if not has_changes:
        runner.record(4, "vault", "ok", "existing {} vault validated and up to date".format(layout), details)
        return True, layout, details

    aproc, applied = run_cli(cli_cmd, cli_env, "vault", "update", vault, "--apply", "--json")
    if aproc.returncode not in (0, 1) or not isinstance(applied, dict) or "actions" not in applied:
        err = (applied or {}).get("error") or aproc.stderr.strip() or "vault update --apply failed"
        runner.record(4, "vault", "failed", err, details)
        return False, layout, details
    details["applied"] = applied
    if applied.get("transaction"):
        details["transaction"] = applied["transaction"]
        runner.configured.append("updated vault template (transaction {})".format(applied["transaction"]))
    conflicts = applied.get("conflicts", [])
    if conflicts:
        for c in conflicts:
            runner.add_manual(
                "Update conflict in {} (new version saved as {}); review both files, then run `nexo vault resolve \"{}\" \"{}\"` (or add `--take-upstream`).".format(
                    c["path"], c["artifact"], vault, c["path"]
                )
            )
        runner.record(
            4,
            "vault",
            "manual",
            "updated {} vault ({} action(s), {} conflict(s) saved as .nexo-new)".format(
                layout, len(applied.get("actions", [])), len(conflicts)
            ),
            details,
        )
        return True, layout, details

    runner.record(
        4,
        "vault",
        "ok",
        "updated {} vault ({} action(s) applied)".format(layout, len(applied.get("actions", []))),
        details,
    )
    return True, layout, details


def _format_packages_summary(payload):
    if not isinstance(payload, dict):
        return None
    pkgs = payload.get("packages") or {}
    selected = list(pkgs.get("selected", []))
    return {
        "requested": list(pkgs.get("requested", [])),
        "selected": selected,
        "resolved": list(selected),
        "already_installed": list(pkgs.get("already_installed", [])),
        "to_install": list(pkgs.get("to_install", [])),
        "added_by_dependency": list(pkgs.get("added_by_dependency", [])),
        "to_remove": list(pkgs.get("to_remove", [])),
        "conflicts": list(payload.get("conflicts", [])),
        "manual": list(payload.get("manual", [])),
        "agents": list(payload.get("agents", [])),
        "actions": list(payload.get("actions", [])),
        "applied": list(payload.get("applied", [])),
    }


def _default_package_add(args):
    if args.packages is not None:
        return args.packages
    if not os.path.isfile(os.path.join(nexo_home(), "packages.json")):
        return "recommended"
    return ""


# Optional features that live in a vault folder recorded in .nexo/config.toml. Each is set up by its own
# `nexo <command> init` when its package is selected; adopted vaults need the folder from the user.
FOLDER_FEATURES = (
    # package, config key, CLI command, installer flag (attribute), default folder, label
    ("discovery", "discovery", "discover", "discovery_folder", "60-Discovery", "discovery inbox"),
    ("degree", "degree", "degree", "degree_folder", "25-Courses/Degree", "degree roadmap"),
    ("calendar", "calendar", "calendar", "calendar_folder", "25-Courses/Calendar", "study calendar"),
    ("work", "work", "work", "work_folder", "20-Projects/Workspace", "project workspace"),
)


def _configured_folder(vault, key):
    """The folder recorded under `key` in the vault's .nexo/config.toml, or None."""
    try:
        with open(os.path.join(vault, ".nexo", "config.toml"), "rb") as handle:
            value = tomllib.load(handle).get(key)
    except (OSError, tomllib.TOMLDecodeError):
        return None
    return value if isinstance(value, str) and value else None


def _setup_feature_folder(feature, args, vault, layout, cli_cmd, cli_env, selected):
    """Create a feature folder (discovery inbox, degree roadmap, study calendar, project workspace) when its package
    is selected.

    Returns (note, manual step or None, error or None); the check plans exactly what the run will do.
    """
    package, key, command, attribute, default, label = feature
    flag = "--" + attribute.replace("_", "-")
    if package not in selected or not vault:
        return None, None, None
    folder = getattr(args, attribute, None)
    if folder and WINDOWS:
        folder = folder.replace("\\", "/")
    if folder is not None:
        parts = folder.strip().strip("/").split("/")
        if not folder.strip() or folder.startswith(("/", "~", "\\")) or any(p in ("", ".", "..") for p in parts):
            return None, None, "{} must be a folder inside the vault, such as {}".format(flag, default)
    current = _configured_folder(vault, key)
    if current and folder and folder.strip().strip("/") != current:
        return None, None, ("{} is already set up in {}; move it by hand and edit `{}` in "
                            ".nexo/config.toml, or drop {}".format(label, current, key, flag))
    if layout == "custom" and not folder and not current:
        # An adopted vault has no default folder: the user chooses where the feature lives.
        return "{}: needs a folder (adopted vault)".format(label), (
            "Choose where the {} lives in your vault: ask your agent to set it up, or rerun {} "
            "with {} <vault-relative folder>.".format(label, INSTALLER, flag)), None
    if args.check:
        if current:
            return "{}: {}".format(label, current), None, None
        return "would set up the {} in {}".format(label, folder or default), None, None
    cmd_args = [command, "init", "--vault", vault, "--yes", "--json"]
    if folder:
        cmd_args[4:4] = ["--folder", folder]
    proc, payload = run_cli(cli_cmd, cli_env, *cmd_args)
    if proc.returncode != 0 or not isinstance(payload, dict) or payload.get("ok") is False:
        err = (payload or {}).get("error") or proc.stderr.strip() or "nexo {} init failed".format(command)
        return None, None, "could not set up the {}: {}".format(label, err)
    if payload.get("status") == "already_set_up":
        return "{}: {}".format(label, payload["folder"]), None, None
    return "{} created in {}".format(label, payload["folder"]), None, None


def _stage_templates(runner, args, vault, layout, cli_cmd, cli_env):
    details = {"layout": layout}
    template_note = ""

    # 1. Vault template verification (standard vaults only)
    if vault is None:
        template_note = "no --vault specified"
    elif layout == "custom":
        details["templates_skipped"] = True
        template_note = "adopted vault keeps its own structure"
    elif args.check:
        template_note = "would verify AGENTS.md, Home.md and 00-System/"
    else:
        manifest_path = os.path.join(vault, ".nexo", "manifest.json")
        try:
            with open(manifest_path, encoding="utf-8") as handle:
                manifest_files = json.load(handle).get("files", {})
        except (OSError, ValueError) as exc:
            runner.record(5, "templates", "failed", "could not read vault manifest: {}".format(exc), details)
            return False, None
        expected = ("AGENTS.md", "Home.md", "00-System/README.md")
        missing_manifest = [p for p in expected if p not in manifest_files]
        missing_disk = [p for p in expected if not os.path.isfile(os.path.join(vault, p))]
        has_system = os.path.isdir(os.path.join(vault, "00-System"))
        details.update(
            manifest_entries=len(manifest_files),
            has_agents=os.path.isfile(os.path.join(vault, "AGENTS.md")),
            has_home=os.path.isfile(os.path.join(vault, "Home.md")),
            has_system=has_system,
            missing_from_disk=missing_disk,
        )
        if missing_manifest:
            runner.record(
                5,
                "templates",
                "failed",
                "manifest missing expected template entries: {}".format(", ".join(missing_manifest)),
                details,
            )
            return False, None
        if missing_disk or not has_system:
            template_note = "manifest verified (locally removed: {})".format(", ".join(missing_disk))
        else:
            template_note = "AGENTS.md, Home.md and 00-System/ verified"

    # 2. Packages and agent skills (runs for both standard and adopted vaults, and in --check)
    add_ids = _default_package_add(args)
    remove_ids = args.remove or ""
    if args.check:
        pkg_cmd, pkg_env = checkout_cli_runner()
        cmd_args = ["packages", "plan"]
    else:
        pkg_cmd, pkg_env = cli_cmd, cli_env
        cmd_args = ["packages", "apply", "--yes", "--no-obsidian"]
    if add_ids:
        cmd_args += ["--add", add_ids]
    if remove_ids:
        cmd_args += ["--remove", remove_ids]
    if args.agents:
        cmd_args += ["--agents", args.agents]
    if vault:
        cmd_args += ["--vault", vault]
    cmd_args.append("--json")

    proc, payload = run_cli(pkg_cmd, pkg_env, *cmd_args)
    if proc.returncode != 0 or not isinstance(payload, dict) or payload.get("ok") is False:
        err = (payload or {}).get("error") or proc.stderr.strip() or "nexo packages failed"
        details["packages_error"] = err
        runner.record(5, "templates", "failed", err, details)
        return False, None

    pkg_summary = _format_packages_summary(payload)
    runner.packages = pkg_summary
    runner.agents = list(pkg_summary["agents"])
    runner.kept_conflicts = list(pkg_summary["conflicts"])
    details["packages"] = pkg_summary
    details["agents"] = list(pkg_summary["agents"])

    stage_manual = []
    if not runner.agents:
        step = ("No supported AI agent was found, so no skill was linked, and Nexo is used through an agent. Install Claude Code or "
                "Codex and run {} again.".format(INSTALLER))
        stage_manual.append(step)
        runner.add_manual(step)
    for step in pkg_summary["manual"]:
        if args.check and "rerun the installer with Obsidian closed" in step:
            continue
        stage_manual.append(step)
        runner.add_manual(step)

    feature_notes = []
    for feature in FOLDER_FEATURES:
        note, manual, error = _setup_feature_folder(feature, args, vault, layout, cli_cmd, cli_env, pkg_summary["selected"])
        if error:
            runner.record(5, "templates", "failed", error, details)
            return False, None
        if manual:
            stage_manual.append(manual)
            runner.add_manual(manual)
        if note:
            details[feature[1]] = note
            feature_notes.append(note)
            if " created in " in note:
                runner.configured.append(note)

    if not args.check:
        if pkg_summary["to_install"]:
            runner.installed.append("packages: {}".format(", ".join(pkg_summary["to_install"])))
        if pkg_summary["to_remove"]:
            runner.configured.append("removed packages: {}".format(", ".join(pkg_summary["to_remove"])))

    parts = []
    if template_note:
        parts.append(template_note)
    verb = "planned packages" if args.check else "packages"
    parts.append("{}: {}".format(verb, ", ".join(pkg_summary["selected"]) or "none"))
    if pkg_summary["to_remove"]:
        parts.append("remove: {}".format(", ".join(pkg_summary["to_remove"])))
    parts.extend(feature_notes)
    if pkg_summary["conflicts"]:
        kept_names = []
        for conflict in pkg_summary["conflicts"]:
            label = conflict.get("component") or conflict.get("agent") or conflict.get("path") or "item"
            if label not in kept_names:
                kept_names.append(label)
        parts.append("kept: {}".format(", ".join(kept_names)))

    status = "manual" if stage_manual else "ok"
    runner.record(5, "templates", status, "; ".join(parts), details)
    return True, pkg_summary


def _verify_plugin_bytes(config_dir, plugins):
    """Return list of mismatches (empty if all packaged plugin files match by SHA-256)."""
    mismatches = []
    for pid, files in plugins.items():
        for name, expected_data in files.items():
            path = os.path.join(config_dir, "plugins", pid, name)
            if osfiles.is_link(path) or not os.path.isfile(path):
                mismatches.append("{}/{} (missing)".format(pid, name))
                continue
            with open(path, "rb") as handle:
                if digest(handle.read()) != digest(expected_data):
                    mismatches.append("{}/{} (differs)".format(pid, name))
    return mismatches


def _plugin_digests(config_dir, plugin_ids):
    """SHA-256 of each installed plugin file (None when missing), to tell later whether this run changed it."""
    out = {}
    for pid in plugin_ids:
        for name in PLUGIN_FILES:
            path = os.path.join(config_dir, "plugins", pid, name)
            if os.path.isfile(path) and not osfiles.is_link(path):
                with open(path, "rb") as handle:
                    out[(pid, name)] = digest(handle.read())
            else:
                out[(pid, name)] = None
    return out


def _selected_plugin_ids(all_plugins, selected_packages):
    if "obsidian" not in selected_packages:
        return []
    city_selected = "city" in selected_packages
    return [
        pid
        for pid in sorted(all_plugins)
        if pid == "nexo-navigator" or (pid == "nexo-city" and city_selected)
    ]


def _plugin_names_label(plugin_ids):
    names = []
    if "nexo-navigator" in plugin_ids:
        names.append("Nexo Navigator")
    if "nexo-city" in plugin_ids:
        names.append("Nexo City")
    for pid in plugin_ids:
        if pid not in ("nexo-navigator", "nexo-city"):
            names.append(pid)
    return " and ".join(names) if names else "Nexo plugins"


def _stage_obsidian(runner, args, vault, layout, prereqs, cli_cmd, cli_env, selected_packages):
    obsidian_selected = "obsidian" in selected_packages
    city_selected = "city" in selected_packages
    obs_app = prereqs["obsidian_app"]

    if not obsidian_selected:
        if vault and layout == "standard" and not args.check:
            config_dir = os.path.join(vault, args.config_dir)
            enabled = _read_community_plugins_lenient(config_dir) or []
            ours = [pid for pid in enabled if pid in prereqs["plugins"]]
            if ours and runner.new_vault:  # the template enables them; nobody has opened this vault yet
                write_atomic(os.path.join(config_dir, COMMUNITY), (json.dumps([p for p in enabled if p not in ours], indent=2) + "\n").encode())
                looks = _read_appearance_lenient(config_dir) or {}
                looks["enabledCssSnippets"] = [name for name in looks.get("enabledCssSnippets") or [] if name != SNIPPET_ID]
                write_atomic(os.path.join(config_dir, APPEARANCE), (json.dumps(looks, indent=2) + "\n").encode())
            elif ours and not any("Community plugins" in m for m in runner.manual_actions):
                runner.add_manual("Disable {} in Obsidian › Settings › Community plugins.".format(_plugin_names_label(ours)))
        runner.record(6, "obsidian", "skipped", "package not selected", {"selected": False, "layout": layout})
        return True

    if vault is None:
        runner.record(
            6,
            "obsidian",
            "skipped",
            "no --vault specified",
            {"obsidian_app": obs_app, "layout": None},
        )
        return True

    all_plugins = prereqs["plugins"]
    plugin_ids = _selected_plugin_ids(all_plugins, selected_packages)
    plugins = {pid: all_plugins[pid] for pid in plugin_ids}
    plugin_label = _plugin_names_label(plugin_ids)
    snippet_bytes = prereqs["snippet"]
    config_dir = os.path.join(vault, args.config_dir)
    details = {
        "obsidian_app": obs_app,
        "plugins": plugin_ids,
        "layout": layout,
    }
    manual_here = False
    if not obs_app["found"]:
        manual_here = True
        runner.add_manual("Install Obsidian from https://obsidian.md")

    if layout == "standard" and not city_selected and not runner.new_vault \
            and "nexo-city" in (_read_community_plugins_lenient(config_dir) or []):
        if not any("nexo-city" in m.lower() or "nexo city" in m.lower() for m in runner.manual_actions):
            manual_here = True
            runner.add_manual("Disable Nexo City in Obsidian › Settings › Community plugins.")

    if args.check:
        plan = []
        if layout == "standard":
            plan.append("verify template plugins ({}) match package bytes".format(", ".join(plugin_ids)))
        else:
            plan.append("install/verify plugins ({}) and snippet via `nexo obsidian install`".format(", ".join(plugin_ids)))
        if not args.enable:
            manual_here = True
            plan.append("enabling skipped (--no-enable)")
            runner.add_manual("Enable {} in Obsidian › Settings › Community plugins.".format(plugin_label))
        elif layout == "custom" and obsidian_running() is not False:
            manual_here = True
            plan.append("Obsidian is running: would leave community-plugins.json untouched")
            runner.add_manual(
                "Obsidian is running; enable {} in Obsidian › Settings › Community plugins, "
                "or quit Obsidian and rerun {}.".format(plugin_label, INSTALLER)
            )
        details["plan"] = plan
        runner.record(6, "obsidian", "manual" if manual_here else "ok", "; ".join(plan), details)
        return True

    if layout == "standard":
        mismatches = _verify_plugin_bytes(config_dir, plugins)
        details["mismatches"] = mismatches
        if mismatches:
            runner.record(
                6,
                "obsidian",
                "failed",
                "template plugin files do not match package: {} (run `nexo vault update` or `nexo vault resolve --take-upstream`)".format(
                    ", ".join(mismatches)
                ),
                details,
            )
            return False
        enabled_list = _read_community_plugins_lenient(config_dir)
        missing_enabled = [pid for pid in plugin_ids if pid not in (enabled_list or [])]
        if args.enable and runner.new_vault and enabled_list is not None and enabled_list != plugin_ids:
            # the template turns on only Nexo Navigator: list the chosen ones
            write_atomic(os.path.join(config_dir, COMMUNITY), (json.dumps(plugin_ids, indent=2) + "\n").encode("utf-8"))
        elif args.enable and missing_enabled and enabled_list is not None and obsidian_running() is False:
            runner.backups.append(make_backup(vault, config_dir, "enable", plugin_ids=plugin_ids))
            write_atomic(os.path.join(config_dir, COMMUNITY),
                         (json.dumps(enabled_list + missing_enabled, indent=2) + "\n").encode("utf-8"))
            runner.configured.append("enabled {} in {}".format(_plugin_names_label(missing_enabled), COMMUNITY))
            missing_enabled = []
        details["plugins_enabled"] = not missing_enabled
        if missing_enabled:
            manual_here = True
            runner.add_manual("Enable {} in Obsidian › Settings › Community plugins.".format(_plugin_names_label(missing_enabled)))
        status = "manual" if manual_here else "ok"
        summary = "verified {} (SHA-256)".format(", ".join(plugin_ids))
        if not obs_app["found"]:
            summary += "; Obsidian app not detected"
        if missing_enabled:
            summary += "; plugins not listed in community-plugins.json"
        runner.record(6, "obsidian", status, summary, details)
        return True

    # Adopted vault (layout == "custom")
    try:
        _check_obsidian_symlinks(config_dir, plugin_ids)
    except InstallError as exc:
        runner.record(6, "obsidian", "failed", str(exc), details)
        return False

    plugins_changed = bool(_verify_plugin_bytes(config_dir, plugins))
    snippet_path = os.path.join(config_dir, SNIPPET_REL)
    snippet_changed = (not os.path.isfile(snippet_path)) or (open(snippet_path, "rb").read() != snippet_bytes)

    running = False
    will_enable = False
    needs_enable_plugins = False
    needs_enable_snippet = False
    community_path = os.path.join(config_dir, COMMUNITY)
    appearance_path = os.path.join(config_dir, APPEARANCE)

    if args.enable:
        running = obsidian_running()
        if running is False:
            try:
                community_path, enabled_plugins = read_community_plugins(config_dir)
                appearance_path, appearance_data = read_appearance(config_dir)
            except InstallError as exc:
                runner.record(6, "obsidian", "failed", str(exc), details)
                return False
            needs_enable_plugins = any(pid not in (enabled_plugins or []) for pid in plugin_ids)
            needs_enable_snippet = SNIPPET_ID not in ((appearance_data or {}).get("enabledCssSnippets") or [])
            will_enable = True
        else:
            enabled_plugins = _read_community_plugins_lenient(config_dir)
            appearance_data = _read_appearance_lenient(config_dir)
            needs_enable_plugins = any(pid not in (enabled_plugins or []) for pid in plugin_ids)
            needs_enable_snippet = SNIPPET_ID not in ((appearance_data or {}).get("enabledCssSnippets") or [])
            will_enable = False
    else:
        enabled_plugins = _read_community_plugins_lenient(config_dir)
        needs_enable_plugins = any(pid not in (enabled_plugins or []) for pid in plugin_ids)

    had_any_plugin = any(
        os.path.isdir(os.path.join(config_dir, "plugins", pid))
        and bool(os.listdir(os.path.join(config_dir, "plugins", pid)))
        for pid in plugin_ids
    )
    had_snippet = os.path.isfile(snippet_path)
    write_community = will_enable and needs_enable_plugins
    write_appearance = will_enable and needs_enable_snippet
    should_backup = (
        (plugins_changed and had_any_plugin)
        or (snippet_changed and had_snippet)
        or (write_community and os.path.isfile(community_path))
        or (write_appearance and os.path.isfile(appearance_path))
    )
    if should_backup:
        reason = "update" if (had_any_plugin or had_snippet) and (plugins_changed or snippet_changed) else "enable"
        try:
            backup_path = make_backup(vault, config_dir, reason, plugin_ids=plugin_ids)
        except InstallError as exc:
            runner.record(6, "obsidian", "failed", str(exc), details)
            return False
        runner.backups.append(backup_path)
        details["backup"] = backup_path

    install_args = ["obsidian", "install", vault, "--plugins", ",".join(plugin_ids), "--json"]
    if not will_enable:
        install_args.insert(3, "--no-enable")
    proc, payload = run_cli(cli_cmd, cli_env, *install_args)
    if proc.returncode != 0 or not payload:
        err = (payload or {}).get("error") or proc.stderr.strip() or "nexo obsidian install failed"
        runner.record(6, "obsidian", "failed", err, details)
        return False
    details["install_result"] = payload
    if payload.get("written"):
        runner.installed.append("Obsidian plugins ({}) and snippet ({})".format(", ".join(plugin_ids), SNIPPET_ID))
        if write_community:
            runner.configured.append("enabled plugins in {}".format(COMMUNITY))
        if write_appearance:
            runner.configured.append("enabled '{}' snippet in {}".format(SNIPPET_ID, APPEARANCE))

    mismatches = _verify_plugin_bytes(config_dir, plugins)
    details["mismatches"] = mismatches
    if mismatches:
        runner.record(
            6,
            "obsidian",
            "failed",
            "SHA-256 verification failed after install: {}".format(", ".join(mismatches)),
            details,
        )
        return False

    if not args.enable and needs_enable_plugins:
        manual_here = True
        runner.add_manual("Enable {} in Obsidian › Settings › Community plugins.".format(plugin_label))
    elif args.enable and not will_enable and (needs_enable_plugins or needs_enable_snippet):
        manual_here = True
        runner.add_manual(
            "Obsidian is running{}, so community-plugins.json and appearance.json were left untouched. "
            "Enable {} in Obsidian › Settings › Community plugins (and '{}' in Settings › Appearance › CSS snippets), "
            "or quit Obsidian and rerun {}.".format(
                "" if running else " (or could not be checked)", plugin_label, SNIPPET_ID, INSTALLER
            )
        )

    # Obsidian keeps running the plugin code it loaded: an update made while it is open needs a reload to show up
    updated = sorted({pid for (pid, name), before in runner.plugin_digests.items()
                      if pid in plugin_ids and before is not None
                      and before != _plugin_digests(config_dir, [pid]).get((pid, name))})
    details["updated_plugins"] = updated
    if updated and obsidian_running() is not False:
        manual_here = True
        runner.add_manual(
            "Obsidian is open with the previous version of {}: reload it (Command palette › "
            "“Reload app without saving”, or quit and reopen Obsidian) to use the update.".format(
                _plugin_names_label(updated)))

    status = "manual" if manual_here else "ok"
    summary = "{} ({} files verified)".format(
        "installed" if payload.get("written") else "already up to date",
        len(plugin_ids) * len(PLUGIN_FILES),
    )
    if not obs_app["found"]:
        summary += "; Obsidian app not detected"
    if args.enable and not will_enable and (needs_enable_plugins or needs_enable_snippet):
        summary += "; Obsidian is running"
    runner.record(6, "obsidian", status, summary, details)
    return True


def _stage_theme(runner, args, vault, layout, prereqs, selected_packages):
    if "obsidian" not in selected_packages:
        looks = _read_appearance_lenient(os.path.join(vault, args.config_dir)) if vault and layout == "standard" and not args.check else None
        if SNIPPET_ID in ((looks or {}).get("enabledCssSnippets") or []) and not any("CSS snippets" in m for m in runner.manual_actions):
            runner.add_manual(
                "Disable the '{}' CSS snippet in Obsidian › Settings › Appearance › CSS snippets.".format(SNIPPET_ID)
            )
        runner.record(7, "theme", "skipped", "package not selected", {"selected": False})
        return True

    if vault is None:
        runner.record(7, "theme", "skipped", "no --vault specified", {})
        return True

    snippet_bytes = prereqs["snippet"]
    config_dir = os.path.join(vault, args.config_dir)
    snippet_path = os.path.join(config_dir, SNIPPET_REL)
    details = {"snippet_id": SNIPPET_ID, "path": snippet_path}

    if args.check:
        manual = not args.enable
        if manual:
            runner.add_manual(
                "Enable the '{}' CSS snippet in Obsidian › Settings › Appearance › CSS snippets.".format(SNIPPET_ID)
            )
        runner.record(
            7,
            "theme",
            "manual" if manual else "ok",
            "would verify {}.css snippet and appearance.json (themes are never changed)".format(SNIPPET_ID),
            details,
        )
        return True

    if osfiles.is_link(snippet_path) or not os.path.isfile(snippet_path):
        runner.record(7, "theme", "failed", "CSS snippet missing: {}".format(snippet_path), details)
        return False
    with open(snippet_path, "rb") as handle:
        if digest(handle.read()) != digest(snippet_bytes):
            runner.record(7, "theme", "failed", "CSS snippet differs from packaged bytes: {}".format(snippet_path), details)
            return False

    appearance = _read_appearance_lenient(config_dir)
    enabled = isinstance(appearance, dict) and SNIPPET_ID in (appearance.get("enabledCssSnippets") or [])
    details["enabled"] = enabled
    if not enabled:
        runner.add_manual(
            "Enable the '{}' CSS snippet in Obsidian › Settings › Appearance › CSS snippets.".format(SNIPPET_ID)
        )
        runner.record(7, "theme", "manual", "snippet verified (SHA-256), not yet enabled in appearance.json", details)
        return True

    runner.record(7, "theme", "ok", "snippet {}.css verified and enabled".format(SNIPPET_ID), details)
    return True


def _stage_city(runner, args, vault, prereqs, selected_packages):
    if "obsidian" not in selected_packages or "city" not in selected_packages:
        runner.record(8, "city", "skipped", "package not selected", {"selected": False})
        return True

    if vault is None:
        runner.record(8, "city", "skipped", "no --vault specified", {})
        return True

    preview_script = os.path.join(ROOT, "city", "tools", "preview.py")
    js_info = prereqs["js_runtime"]
    details = {"preview_script": preview_script, "js_runtime": js_info}

    if args.check:
        if not js_info["found"]:
            runner.record(
                8,
                "city",
                "skipped",
                "no JavaScript runtime (jsc or node); City still generates inside Obsidian",
                details,
            )
        else:
            runner.record(
                8,
                "city",
                "ok",
                "would run city/tools/preview.py with {}".format(js_info["runtime"]),
                details,
            )
        return True

    if not os.path.isfile(preview_script):
        runner.record(8, "city", "failed", "city/tools/preview.py is missing from checkout", details)
        return False

    try:
        proc = subprocess.run(
            [sys.executable, preview_script, vault, "--json"],
            capture_output=True,
            encoding="utf-8", errors="replace",
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        runner.record(8, "city", "failed", "city preview timed out after 120s", details)
        return False
    except OSError as exc:
        runner.record(8, "city", "failed", "could not run city preview: {}".format(exc), details)
        return False

    if proc.returncode == 3:
        runner.record(
            8,
            "city",
            "skipped",
            "no JavaScript runtime (jsc or node); Nexo City still generates inside Obsidian",
            details,
        )
        return True

    payload = None
    try:
        payload = json.loads(proc.stdout)
    except ValueError:
        payload = None

    if proc.returncode != 0 or not (isinstance(payload, dict) and payload.get("ok")):
        err = (payload or {}).get("error") if isinstance(payload, dict) else None
        err = err or (proc.stderr or proc.stdout or "city preview failed").strip()[-500:]
        details["returncode"] = proc.returncode
        runner.record(8, "city", "failed", err, details)
        return False

    islands = len(payload.get("islands", [])) + (1 if (payload.get("workshop") or {}).get("available") else 0)
    buildings = payload.get("buildings", 0)
    details.update(
        islands=islands,
        buildings=buildings,
        files=payload.get("files", 0),
        links=payload.get("links", 0),
        ms=payload.get("ms"),
    )
    runner.record(
        8,
        "city",
        "ok",
        "{} island(s), {} file(s)".format(islands, payload.get("files", 0)),
        details,
    )
    return True


def _stage_config(runner, args, vault):
    cfg_path = user_config_path()
    details = {"path": cfg_path, "vault": vault}

    if vault is None and args.check:
        if not os.path.lexists(cfg_path):
            runner.record(9, "config", "ok", "no user configuration at {} yet".format(cfg_path), details)
            return True
        if os.path.isfile(cfg_path) and not osfiles.is_link(cfg_path):
            try:
                with open(cfg_path, "rb") as handle:
                    data = tomllib.load(handle)
                configured_vault = data.get("vault")
                details["configured_vault"] = configured_vault
                runner.record(
                    9,
                    "config",
                    "ok",
                    "existing {} points to {}".format(cfg_path, configured_vault),
                    details,
                )
                return True
            except (OSError, tomllib.TOMLDecodeError):
                pass
        runner.record(9, "config", "manual", "existing {} could not be read".format(cfg_path), details)
        return True

    if not os.path.lexists(cfg_path):
        if args.check:
            runner.record(9, "config", "ok", "would create {} pointing to {}".format(cfg_path, vault), details)
            return True
        content = "vault = {}\n".format(json.dumps(vault, ensure_ascii=False))
        write_atomic(cfg_path, content.encode("utf-8"))
        details["created"] = True
        runner.configured.append("created user config {} -> {}".format(cfg_path, vault))
        runner.record(9, "config", "ok", "created {}".format(cfg_path), details)
        return True

    if osfiles.is_link(cfg_path) or not os.path.isfile(cfg_path):
        runner.add_manual("User configuration path {} is not a regular file; left untouched.".format(cfg_path))
        runner.record(9, "config", "manual", "existing path is not a regular file; left untouched", details)
        return True

    try:
        with open(cfg_path, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        runner.add_manual(
            "Existing user configuration {} could not be parsed ({}); left untouched.".format(cfg_path, exc)
        )
        runner.record(9, "config", "manual", "existing config unreadable; left untouched", details)
        return True

    configured_vault = data.get("vault")
    details["created"] = False
    details["configured_vault"] = configured_vault
    if isinstance(configured_vault, str) and configured_vault.strip():
        resolved_cfg = os.path.realpath(os.path.abspath(os.path.expanduser(configured_vault)))
        resolved_target = os.path.realpath(vault)
        if os.path.normcase(resolved_cfg) == os.path.normcase(resolved_target):
            runner.record(9, "config", "ok", "existing {} already points to this vault".format(cfg_path), details)
            return True
        runner.add_manual(
            "User configuration {} already points to {} and was left untouched; edit it manually if you want it to point to {}.".format(
                cfg_path, configured_vault, vault
            )
        )
        runner.record(
            9,
            "config",
            "manual",
            "existing config points to another vault ({}); left untouched".format(configured_vault),
            details,
        )
        return True

    runner.add_manual(
        "User configuration {} exists without a vault entry and was left untouched; add vault = \"{}\" manually.".format(
            cfg_path, vault
        )
    )
    runner.record(9, "config", "manual", "existing config has no vault entry; left untouched", details)
    return True


def _stage_validate(runner, args, vault, prereqs, cli_cmd, cli_env, selected_packages):
    if args.check:
        summary = (
            "no --vault specified"
            if vault is None
            else "would check nexo --version, nexo doctor, nexo vault validate, nexo vault audit, packages verify, plugin/snippet hashes and enable state"
        )
        runner.record(10, "validate", "skipped" if vault is None else "ok", summary, {})
        return True

    version = prereqs["version"]
    obsidian_selected = "obsidian" in selected_packages
    all_plugins = prereqs["plugins"]
    plugin_ids = _selected_plugin_ids(all_plugins, selected_packages)
    plugins = {pid: all_plugins[pid] for pid in plugin_ids}
    plugin_label = _plugin_names_label(plugin_ids)
    snippet_bytes = prereqs["snippet"]
    config_dir = os.path.join(vault, args.config_dir)
    failures = []
    details = {}

    # 1. nexo --version
    vproc, _ = run_cli(cli_cmd, cli_env, "--version")
    expected_ver = "nexo {}".format(version)
    actual_ver = vproc.stdout.strip()
    details["version"] = actual_ver
    if vproc.returncode != 0 or actual_ver != expected_ver:
        failures.append("nexo --version returned {!r}, expected {!r}".format(actual_ver, expected_ver))

    # 2. nexo doctor --json
    dproc, doc = run_cli(cli_cmd, cli_env, "doctor", "--json")
    details["doctor_ok"] = bool(doc and doc.get("ok"))
    if dproc.returncode != 0 or not details["doctor_ok"]:
        failures.append("nexo doctor failed")

    # 3. nexo vault validate --json
    val_proc, val = run_cli(cli_cmd, cli_env, "vault", "validate", vault, "--json")
    details["vault_validate_ok"] = bool(val and val.get("ok"))
    if val_proc.returncode != 0 or not details["vault_validate_ok"]:
        err = (val or {}).get("error") or val_proc.stderr.strip() or "vault validate failed"
        failures.append("nexo vault validate: {}".format(err))

    # 4. nexo vault audit --json (warnings ok; errors fail)
    aud_proc, aud = run_cli(cli_cmd, cli_env, "vault", "audit", vault, "--json")
    audit_ok = bool(aud and aud.get("ok"))
    warnings = [f for f in (aud or {}).get("findings", []) if f.get("severity") == "warning"]
    errors = [f for f in (aud or {}).get("findings", []) if f.get("severity") == "error"]
    details["audit_ok"] = audit_ok
    details["audit_warnings"] = len(warnings)
    details["audit_errors"] = len(errors)
    damaged = [f for f in errors if f.get("user_data")]  # the installation is well; the user has a file to look at
    for finding in damaged:
        runner.add_manual("Ask your agent to look at {}: {}".format(finding.get("path"), finding.get("message")))
    if not (aud and "findings" in aud) or len(errors) > len(damaged):
        failures.append("nexo vault audit reported {} error(s)".format(len(errors) - len(damaged) or 1))

    # 5. nexo packages verify --json
    pv_proc, pv = run_cli(cli_cmd, cli_env, "packages", "verify", "--json")
    details["packages_verify_ok"] = bool(pv and pv.get("ok"))
    if pv_proc.returncode != 0 or not details["packages_verify_ok"]:
        problems = (pv or {}).get("problems") or [pv_proc.stderr.strip() or "packages verify failed"]
        failures.append("nexo packages verify: {}".format("; ".join(problems)))

    # 6. plugin + snippet hashes & enable state (only when obsidian package is selected)
    if obsidian_selected:
        mismatches = _verify_plugin_bytes(config_dir, plugins)
        snippet_path = os.path.join(config_dir, SNIPPET_REL)
        if osfiles.is_link(snippet_path) or not os.path.isfile(snippet_path):
            mismatches.append("snippets/nexo.css (missing)")
        else:
            with open(snippet_path, "rb") as handle:
                if digest(handle.read()) != digest(snippet_bytes):
                    mismatches.append("snippets/nexo.css (differs)")
        details["hash_mismatches"] = mismatches
        if mismatches:
            failures.append("asset hash mismatch: {}".format(", ".join(mismatches)))

        enabled_plugins = _read_community_plugins_lenient(config_dir) or []
        appearance = _read_appearance_lenient(config_dir) or {}
        plugins_enabled = all(pid in enabled_plugins for pid in plugin_ids)
        snippet_enabled = SNIPPET_ID in (appearance.get("enabledCssSnippets") or [])
        details["plugins_enabled"] = plugins_enabled
        details["snippet_enabled"] = snippet_enabled
        if not plugins_enabled and not any("Community plugins" in m for m in runner.manual_actions):
            runner.add_manual("Enable {} in Obsidian › Settings › Community plugins.".format(plugin_label))
        if not snippet_enabled and not any("CSS snippets" in m for m in runner.manual_actions):
            runner.add_manual(
                "Enable the '{}' CSS snippet in Obsidian › Settings › Appearance › CSS snippets.".format(SNIPPET_ID)
            )

    if failures:
        runner.record(10, "validate", "failed", "; ".join(failures), details)
        return False

    summary = "the installation is well; {} data file(s) of the vault need a look".format(len(damaged)) if damaged else "all checks passed"
    summary += " ({} audit warning(s))".format(len(warnings)) if warnings else ""
    runner.record(10, "validate", "ok", summary, details)
    return True


def _undo_steps(runner, vault):
    """Only what applies to this run, each with what it does."""
    steps = []
    update = next((s["details"].get("transaction") for s in runner.stages if s["name"] == "vault" and s.get("details")), None)
    if update:
        steps.append('nexo vault rollback "{}" {}   (the template files that this run updated)'.format(vault, update))
    if runner.backups:
        steps.append('{} --vault "{}" --restore   (the plugin files that were there before)'.format(INSTALLER, vault))
    if (runner.packages or {}).get("selected") and "obsidian" in runner.packages["selected"]:
        steps.append('{} --vault "{}" --uninstall   (the Obsidian plugins and the snippet; quit Obsidian first)'.format(INSTALLER, vault))
    steps.append("docs/install/upgrade-and-recovery.md   (how to remove the skills and the `nexo` command; your notes stay)")
    return steps


def _build_report(runner, args, version, vault, layout, started_at, finished_at):
    undo = _undo_steps(runner, vault) if vault and not args.check else []
    report = {
        "ok": not runner.has_failed(),
        "mode": "check" if args.check else "install",
        "version": version,
        "vault": vault,
        "layout": layout,
        "started_at": started_at,
        "finished_at": finished_at,
        "stages": list(runner.stages),
        "installed": list(runner.installed),
        "configured": list(runner.configured),
        "manual_actions": list(runner.manual_actions),
        "backups": list(runner.backups),
        "undo": undo,
        "next": _next_steps(runner, vault) if not args.check and not runner.has_failed() else [],
    }
    if runner.packages is not None:
        report["packages"] = runner.packages
        report["agents"] = list(runner.agents)
    return report


# What to ask an agent first, by package: the ones that give a result soonest come first.
FIRST_REQUESTS = (
    ("degree", "Import my degree plan"),
    ("calendar", "Set up my study calendar"),
    ("academic", "Set up a folder for my Calculus course"),
    ("work", "Set up a project for this repository"),
    ("discovery", "Save this link to evaluate later: <link>"),
    ("knowledge", "Process my inbox"),
)


def _next_steps(runner, vault):
    selected = set((runner.packages or {}).get("selected", []))
    asks = ["\u201c{}\u201d".format(text) for package, text in FIRST_REQUESTS if package in selected][:3]
    steps = []
    if asks and runner.agents:
        steps.append("Open a new session of your AI agent and ask: {}.".format(", ".join(asks)))
    if {"degree", "calendar"} & selected:
        steps.append("See it working first, with an invented student: nexo demo ~/nexo-demo")
    if vault:
        steps.append("Open {} as a vault in Obsidian.".format(vault))
    return steps


def _stage_state(runner, args, version, prereqs, vault, layout, started_at, should_write, selected_packages=()):
    home = nexo_home()
    state_path = os.path.join(home, "install-state.json")
    report_path = os.path.join(home, "last-install-report.json")
    details = {"state_path": state_path, "report_path": report_path}

    if args.check:
        runner.record(11, "state", "skipped", "plan only (--check); nothing written", details)
        return state_path, report_path
    if not should_write:
        runner.record(11, "state", "skipped", "refused before writing; state files not created", details)
        return state_path, report_path

    finished_at = now_iso()
    state_record = {
        "schema_version": 1,
        "nexo_version": version,
        "source": ROOT,
        "packages": list(selected_packages),
        "vault": vault,
        "layout": layout,
        "ok": not runner.has_failed(),
        "started_at": started_at,
        "finished_at": finished_at,
        "versions": {
            "nexo": version,
            "python": platform.python_version(),
            "plugins": prereqs.get("plugin_versions") or (
                packaged_plugin_versions(prereqs["plugins"]) if prereqs.get("plugins") else {}
            ),
        },
        "stages": {
            s["name"]: {
                "number": s["number"],
                "status": s["status"],
                "summary": s["summary"],
                "timestamp": s["timestamp"],
            }
            for s in runner.stages
        },
    }
    state_entry = {
        "number": 11,
        "status": "ok",
        "summary": "wrote {}".format(state_path),
        "timestamp": finished_at,
    }
    state_record["stages"]["state"] = state_entry
    try:
        write_atomic(state_path, (json.dumps(state_record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        runner.record(11, "state", "ok", "wrote {}".format(state_path), details)
        report = _build_report(runner, args, version, vault, layout, started_at, finished_at)
        write_atomic(report_path, (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    except OSError as exc:
        runner.record(11, "state", "failed", "could not write state files: {}".format(exc), details)
    return state_path, report_path


def _open_in_obsidian(vault):
    uri = "obsidian://open?path=" + urllib.parse.quote(vault, safe="")
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", uri], check=False, timeout=15)
            return True
        if WINDOWS:
            os.startfile(uri)
            return True
        if sys.platform.startswith("linux"):
            xdg = shutil.which("xdg-open")
            if xdg:
                subprocess.run([xdg, uri], check=False, timeout=15)
                return True
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def _linked_skills_by_agent(pkg_summary):
    by_agent = {}
    if not pkg_summary:
        return by_agent
    for item in pkg_summary.get("actions", []):
        if item.get("action") in ("link", "linked") and item.get("agent") and item.get("component"):
            skills = by_agent.setdefault(item["agent"], [])
            if item["component"] not in skills:
                skills.append(item["component"])
    return by_agent


def _finish_report(runner, args, version, vault, layout, started_at, report_path=None, write_final_report=False):
    finished_at = now_iso()
    ok = not runner.has_failed()
    mode_label = "plan" if args.check else ("complete" if ok else "incomplete")
    runner.record(12, "report", "ok" if ok else "failed", mode_label, {"ok": ok})
    report = _build_report(runner, args, version, vault, layout, started_at, finished_at)

    if write_final_report and report_path and not args.check:
        try:
            write_atomic(report_path, (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        except OSError:
            pass

    if args.open and ok and not args.check and vault:
        opened = _open_in_obsidian(vault)
        report["opened_obsidian"] = opened

    if args.json:
        print(json.dumps(report, ensure_ascii=False), flush=True)
    else:
        say()
        if args.check:
            say("Plan summary ({}):".format("ready" if ok else "blocked"))
        else:
            say("Installation {}.".format("complete" if ok else "incomplete"))
        if vault:
            say("  Vault:       {}{}".format(vault, " ({})".format(layout) if layout else ""))
        if runner.packages:
            say("  Packages:    {}".format(", ".join(runner.packages.get("selected", [])) or "none"))
            linked = _linked_skills_by_agent(runner.packages)
            if linked:
                say("  Skills linked:")
                for agent_id, skills in sorted(linked.items()):
                    say("    - {}: {}".format(agent_id, ", ".join(skills)))
        if runner.installed:
            say("  Installed:")
            for item in runner.installed:
                say("    - {}".format(item))
        if runner.configured:
            say("  Configured:")
            for item in runner.configured:
                say("    - {}".format(item))
        if runner.kept_conflicts:
            say("  Kept (conflicts):")
            for conflict in runner.kept_conflicts:
                label = conflict.get("component") or conflict.get("agent") or "item"
                path = conflict.get("path") or ""
                reason = conflict.get("reason") or "kept"
                say("    - kept: {} ({}) — {}".format(label, path, reason))
        if runner.backups:
            say("  Backups:")
            for item in runner.backups:
                say("    - {}".format(item))
        if runner.manual_actions:
            say("  Manual actions:")
            for item in runner.manual_actions:
                say("    - {}".format(item))
        elif ok:
            say("  Manual actions: none")
        for stage in runner.stages:
            if stage["status"] == "failed" and stage["name"] != "report":
                say("  What stopped it ({}): {}".format(stage["name"], stage["summary"]))
        if report["next"]:
            say("  Next:")
            for item in report["next"]:
                say("    - {}".format(item))
        if report["undo"]:
            say("  Undo:")
            for item in report["undo"]:
                say("    - {}".format(item))
    return 0 if ok else 1


STOPPABLE_STAGES = ((4, "vault"), (5, "templates"), (6, "obsidian"), (7, "theme"), (8, "city"), (9, "config"), (10, "validate"))


def install(args):
    started_at = now_iso()
    runner = StageRunner(quiet=args.json)
    version = None
    vault = None
    layout = None
    prereqs = {}

    def stop(reason=None, first=None, write=False):
        """End here: record the stages that did not run and give the report."""
        for number, name in STOPPABLE_STAGES:
            if first is not None and number >= first:
                runner.record(number, name, "skipped", "not run: " + reason)
        if first is None:
            return _finish_report(runner, args, version, vault, layout, started_at)
        _, report_path = _stage_state(runner, args, version, prereqs, vault, layout, started_at, should_write=write)
        return _finish_report(runner, args, version, vault, layout, started_at, report_path=report_path if write else None,
                              write_final_report=write)

    ok, _ = _stage_detect(runner)
    if not ok:
        return stop()

    ok, prereqs = _stage_prerequisites(runner)
    if not ok:
        return stop()
    version = prereqs["version"]

    # Resolve and pre-flight check the vault path before mutating Stage 3 (CLI),
    # so invalid paths or unadopted non-Nexo folders fail cleanly with zero writes.
    # In --check mode, omitting --vault is allowed (protocol operation 1 / package discovery).
    if args.vault or not args.check:
        try:
            vault = resolve_install_vault(args)
        except InstallError as exc:
            runner.record(3, "cli", "skipped", "not run: vault path invalid or missing")
            runner.record(4, "vault", "failed", str(exc))
            return stop("vault stage failed", first=5)

        if classify_vault(vault) == "non_nexo" and not args.adopt:
            runner.record(3, "cli", "skipped", "not run: existing folder requires --adopt")
            _stage_vault(runner, args, vault, None, None)
            return stop("vault stage failed", first=5)

        newer = _version_of_newer_vault(vault, version)
        if newer:
            runner.record(3, "cli", "skipped", "not run: the vault belongs to a newer Nexo")
            runner.record(4, "vault", "failed", "{} was created or updated by Nexo {} and this is {}: an older one cannot open it. Nothing was changed. "
                          "Get the newer version of this repository and run it again.".format(vault, newer, version))
            return stop("vault stage failed", first=5)

        asked = set(re.split(r"[\s,]+", args.packages or "recommended"))
        if asked & {"recommended", "obsidian", "city"} and classify_vault(vault) != "existing_nexo":
            try:  # stage 6 refuses these links: say it before anything is written
                _check_obsidian_symlinks(os.path.join(vault, args.config_dir), sorted(prereqs.get("plugins") or {}))
            except InstallError as exc:
                runner.record(3, "cli", "skipped", "not run: Obsidian's folder cannot be used")
                runner.record(4, "vault", "failed", "{} Nothing was changed.".format(exc))
                return stop("vault stage failed", first=5)

    if not args.check:
        check_selection(args, vault)
        confirm(args, vault)

    cli_ok, cli_cmd, cli_env = _stage_cli(runner, args, version)
    if not cli_ok:
        return stop("CLI stage failed", first=4, write=True)

    if vault is None:
        runner.record(4, "vault", "manual", "no --vault specified; pass --vault PATH to plan vault actions", {"vault": None})
    else:
        # the vault update (stage 4) and the plugin install (stage 6) can both replace plugin files
        runner.plugin_digests = _plugin_digests(os.path.join(vault, args.config_dir), sorted(prereqs.get("plugins") or {}))
        vault_ok, layout, _ = _stage_vault(runner, args, vault, cli_cmd, cli_env)
        if not vault_ok:
            return stop("vault stage failed", first=5, write=True)

    pkg_ok, pkg_summary = _stage_templates(runner, args, vault, layout, cli_cmd, cli_env)
    if not pkg_ok:
        return stop("templates/packages stage failed", first=6, write=True)

    selected_packages = pkg_summary["selected"]
    _stage_obsidian(runner, args, vault, layout, prereqs, cli_cmd, cli_env, selected_packages)
    _stage_theme(runner, args, vault, layout, prereqs, selected_packages)
    _stage_city(runner, args, vault, prereqs, selected_packages)
    _stage_config(runner, args, vault)
    _stage_validate(runner, args, vault, prereqs, cli_cmd, cli_env, selected_packages)
    _, report_path = _stage_state(
        runner,
        args,
        version,
        prereqs,
        vault,
        layout,
        started_at,
        should_write=True,
        selected_packages=selected_packages,
    )
    return _finish_report(
        runner, args, version, vault, layout, started_at, report_path=report_path, write_final_report=True
    )


# ---------- read-only package queries (--catalog, --status) ----------

def show_catalog(args):
    cmd, env = checkout_cli_runner()
    cli_args = ["packages", "catalog", "--json"]
    if args.vault:
        cli_args += ["--vault", os.path.abspath(os.path.expanduser(args.vault))]
    proc, payload = run_cli(cmd, env, *cli_args)
    if proc.returncode != 0 or not isinstance(payload, dict):
        err = (payload or {}).get("error") or proc.stderr.strip() or "nexo packages catalog failed"
        if args.json:
            print(json.dumps({"ok": False, "error": err}, ensure_ascii=False), flush=True)
        else:
            say("error: {}".format(err))
        return proc.returncode or 1

    if args.json:
        print(json.dumps(payload, ensure_ascii=False), flush=True)
        return 0

    by_category = {}
    for pkg in payload.get("packages", []):
        by_category.setdefault(pkg.get("category", "other"), []).append(pkg)
    say("Nexo package catalog:")
    for category in payload.get("categories", list(by_category)):
        entries = by_category.get(category)
        if not entries:
            continue
        say()
        say("  [{}]".format(category))
        for pkg in entries:
            tags = []
            if pkg.get("required"):
                tags.append("required")
            elif pkg.get("recommended"):
                tags.append("recommended")
            if pkg.get("installed"):
                tags.append("installed")
            tag_text = " ({})".format(", ".join(tags)) if tags else ""
            say("    {:<14} {}{}".format(pkg["id"], pkg.get("name", pkg["id"]), tag_text))
            if pkg.get("summary"):
                say("      {}".format(pkg["summary"]))
            if pkg.get("requires"):
                say("      requires: {}".format(", ".join(pkg["requires"])))
            for cid in pkg.get("components", []):
                comp = payload.get("components", {}).get(cid, {})
                if comp.get("kind") == "skill":
                    say("      - skill {}: {}".format(cid, comp.get("summary", "")))
    agents = payload.get("agents", [])
    if agents:
        say()
        say("Detected agents:")
        for agent in agents:
            state = "detected" if agent.get("detected") else "not detected"
            if agent.get("usable"):
                state += ", skills: {}".format(agent.get("skills_dir"))
            elif agent.get("detected") and not agent.get("verified"):
                state += ", instructions only (AGENTS.md)"
            say("  {:<10} {:<16} {}".format(agent["id"], agent.get("name", agent["id"]), state))
    return 0


def show_status(args):
    cmd, env = checkout_cli_runner()
    cli_args = ["packages", "status", "--json"]
    if args.vault:
        cli_args += ["--vault", os.path.abspath(os.path.expanduser(args.vault))]
    proc, payload = run_cli(cmd, env, *cli_args)
    if proc.returncode not in (0, 1) or not isinstance(payload, dict):
        err = (payload or {}).get("error") or proc.stderr.strip() or "nexo packages status failed"
        if args.json:
            print(json.dumps({"ok": False, "error": err}, ensure_ascii=False), flush=True)
        else:
            say("error: {}".format(err))
        return proc.returncode or 1

    if args.json:
        print(json.dumps(payload, ensure_ascii=False), flush=True)
        return 0 if payload.get("ok") else 1

    say("Nexo status (version {}):".format(payload.get("nexo_version") or "?"))
    if payload.get("source"):
        say("  Source:      {}".format(payload["source"]))
    vault_info = payload.get("vault")
    if isinstance(vault_info, dict) and vault_info.get("path"):
        say("  Vault:       {} ({})".format(vault_info["path"], vault_info.get("layout") or "unvalidated"))
    installed = payload.get("packages", [])
    if installed:
        say("  Installed:   {}".format(
            ", ".join("{} ({})".format(p["id"], p.get("version") or "?") for p in installed)
        ))
    else:
        say("  Installed:   none")
    not_installed = payload.get("not_installed", [])
    if not_installed:
        say("  Available:   {}".format(", ".join(not_installed)))
    skills = payload.get("skills", [])
    if skills:
        say("  Skills:")
        for sk in skills:
            links = ", ".join("{}={}".format(a, st) for a, st in sorted((sk.get("links") or {}).items()))
            say("    - {:<20} [{}] integrity={}{}".format(
                sk["id"], sk.get("package", ""), sk.get("integrity", "?"), "  links: " + links if links else ""
            ))
    problems = payload.get("problems", [])
    if problems:
        say("  Problems:")
        for prob in problems:
            say("    - {}".format(prob))
    else:
        say("  Problems:    none")
    return 0 if payload.get("ok") else 1


# ---------- maintenance commands (--restore, --uninstall, --list-backups, --dev) ----------

def _check_maintenance_vault(vault, config_dir_name):
    if not os.path.isdir(vault):
        raise InstallError("Not a directory: {}".format(vault))
    config = os.path.join(vault, config_dir_name)
    if not os.path.isdir(config):
        raise InstallError(
            "{} has no {}/ folder, so it is not an Obsidian vault.".format(vault, config_dir_name)
        )
    _check_obsidian_symlinks(config, sorted(packaged_plugins()))
    return config


def restore(args):
    vault = choose_vault_for_maintenance(args)
    config = _check_maintenance_vault(vault, args.config_dir)
    folder, names = backups_of(vault)
    if not names:
        raise InstallError("No backups for {} in {}.".format(vault, folder))
    name = names[0] if args.restore == "latest" else args.restore
    if name not in names:
        raise InstallError("No backup named {}. Available: {}".format(name, ", ".join(names)))

    backup_dir = os.path.join(folder, name)
    plugin_ids = sorted(packaged_plugins())
    backed_plugins = [pid for pid in plugin_ids if os.path.isdir(os.path.join(backup_dir, pid))]
    backed_snippet = os.path.isfile(os.path.join(backup_dir, SNIPPET_REL))
    if not backed_plugins and not backed_snippet:
        raise InstallError(
            "Backup {} holds no plugin or snippet files (it was taken before the first install); use --uninstall instead.".format(
                name
            )
        )

    has_existing = any(
        os.path.isdir(os.path.join(config, "plugins", pid)) for pid in backed_plugins
    ) or (backed_snippet and os.path.isfile(os.path.join(config, SNIPPET_REL)))
    safety = make_backup(vault, config, "before-restore", plugin_ids=plugin_ids) if has_existing else None

    plugins_root = os.path.join(config, "plugins")
    os.makedirs(plugins_root, exist_ok=True)
    for pid in backed_plugins:
        source = os.path.join(backup_dir, pid)
        dest = os.path.join(plugins_root, pid)
        staging = str(osfiles.temporary_folder(".nexo-restore-", plugins_root))
        try:
            shutil.copytree(source, os.path.join(staging, pid))
            if os.path.isdir(dest):
                osfiles.remove_tree(dest)
            osfiles.rename_new(os.path.join(staging, pid), dest)
        finally:
            osfiles.remove_tree(staging, ignore_errors=True)

    if backed_snippet:
        with open(os.path.join(backup_dir, SNIPPET_REL), "rb") as handle:
            write_atomic(os.path.join(config, SNIPPET_REL), handle.read())

    restored_items = backed_plugins + (["snippets/nexo.css"] if backed_snippet else [])
    say("Restored {} in {} from backup {}".format(", ".join(restored_items), vault, backup_dir))
    if safety:
        say("The replaced version was saved first in {}".format(safety))
    pending = _enable_again(config, backup_dir, backed_plugins, backed_snippet)
    if pending:
        say("Obsidian is open, so they were not enabled again: turn on {} in Obsidian's Settings.".format(", ".join(pending)))
    say("Reload Obsidian to load it (Command palette › “Reload app without saving”).")
    return 0


def _enable_again(config, backup_dir, plugin_ids, snippet):
    """What was enabled when the backup was made is enabled again; with Obsidian open, only names what is missing."""
    _, before = read_community_plugins(backup_dir)
    _, looks_before = read_appearance(backup_dir)
    community_path, enabled = read_community_plugins(config)
    appearance_path, looks = read_appearance(config)
    enabled, looks = enabled or [], looks or {}
    snippets = looks.get("enabledCssSnippets") or []
    plugins = [pid for pid in plugin_ids if pid in (before or []) and pid not in enabled]
    snippet = snippet and SNIPPET_ID in ((looks_before or {}).get("enabledCssSnippets") or []) and SNIPPET_ID not in snippets
    if (plugins or snippet) and obsidian_running() is not False:
        return plugins + (["the '{}' snippet".format(SNIPPET_ID)] if snippet else [])
    if plugins:
        write_atomic(community_path, (json.dumps(enabled + plugins, indent=2) + "\n").encode("utf-8"))
    if snippet:
        looks = dict(looks, enabledCssSnippets=snippets + [SNIPPET_ID])
        write_atomic(appearance_path, (json.dumps(looks, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return []


def uninstall(args):
    vault = choose_vault_for_maintenance(args)
    config = _check_maintenance_vault(vault, args.config_dir)
    plugin_ids = sorted(packaged_plugins())
    installed_plugins = [pid for pid in plugin_ids if os.path.isdir(os.path.join(config, "plugins", pid))]
    snippet_path = os.path.join(config, SNIPPET_REL)
    has_snippet = os.path.isfile(snippet_path)
    community_path, enabled_plugins = read_community_plugins(config)
    appearance_path, appearance_data = read_appearance(config)
    listed_plugins = [pid for pid in plugin_ids if pid in (enabled_plugins or [])]
    listed_snippet = isinstance(appearance_data, dict) and SNIPPET_ID in (
        appearance_data.get("enabledCssSnippets") or []
    )

    if not installed_plugins and not has_snippet and not listed_plugins and not listed_snippet:
        say("Nexo Obsidian plugins and snippet are not installed in {}; nothing to do.".format(vault))
        return 0

    if (listed_plugins or listed_snippet) and obsidian_running() is not False:
        raise InstallError(
            "Obsidian is running. Disable Nexo Navigator, Nexo City and the '{}' snippet in Obsidian Settings first, "
            "or quit Obsidian, then run --uninstall again. Nothing was changed.".format(SNIPPET_ID)
        )

    backup = make_backup(vault, config, "uninstall", plugin_ids=plugin_ids)
    if listed_plugins:
        remaining = [item for item in enabled_plugins if item not in plugin_ids]
        write_atomic(community_path, (json.dumps(remaining, indent=2) + "\n").encode("utf-8"))
    if listed_snippet:
        updated_appearance = dict(appearance_data)
        updated_appearance["enabledCssSnippets"] = [
            item for item in appearance_data["enabledCssSnippets"] if item != SNIPPET_ID
        ]
        write_atomic(
            appearance_path,
            (json.dumps(updated_appearance, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
        )
    for pid in installed_plugins:
        osfiles.remove_tree(os.path.join(config, "plugins", pid))
    if has_snippet:
        osfiles.remove(snippet_path)

    removed = installed_plugins + (["snippets/nexo.css"] if has_snippet else [])
    say("Removed {} from {} (plugin settings included) and disabled them.".format(", ".join(removed) or "settings entries", vault))
    say("Backup: {}   (put it back with --restore)".format(backup))
    return 0


def list_backups(args):
    vault = choose_vault_for_maintenance(args)
    folder, names = backups_of(vault)
    if not names:
        say("No backups for {} (folder {}).".format(vault, folder))
        return 0
    say("Backups for {} in {}:".format(vault, folder))
    for n in names:
        with open(os.path.join(folder, n, "backup.json"), encoding="utf-8") as handle:
            r = json.load(handle)
        plugins_info = r.get("plugins")
        if isinstance(plugins_info, dict) and plugins_info:
            desc = ", ".join(
                "{}={}".format(pid, info.get("version") or "-") for pid, info in sorted(plugins_info.items())
            )
        else:
            desc = "plugin {}".format(r.get("plugin_version") or "-")
        if r.get("snippet"):
            desc += ", snippet"
        say("  {}  {:<14} {}".format(n, r.get("reason", ""), desc))
    return 0


def dev(args):
    if sys.version_info < (3, 11):
        raise InstallError(
            "Contributor setup needs Python 3.11 or newer (this is {}.{}). Install it "
            "(macOS: `brew install python@3.13`; Windows: `winget install Python.Python.3.13`; or python.org) and run {} --dev again.".format(
                *sys.version_info[:2], INSTALLER
            )
        )
    venv = os.path.join(ROOT, ".venv")
    python = _venv_program(venv, "python")
    steps = []
    if not _venv_works(python):
        steps.append(("create .venv", [sys.executable, "-m", "venv", "--clear", venv]))
    steps += [
        ("install Nexo in editable mode (downloads setuptools)", [python, "-m", "pip", "install", "--quiet", "-e", ROOT]),
        ("build the Obsidian Navigator plugin", [python, os.path.join(ROOT, "scripts", "build_obsidian_plugin.py")]),
        ("build the Obsidian City plugin", [python, os.path.join(ROOT, "scripts", "build_city_plugin.py")]),
        ("run the test suite (one or two minutes)", [python, os.path.join(ROOT, "scripts", "run_tests.py")]),
    ]
    if os.path.isdir(os.path.join(ROOT, ".git")) or os.path.isfile(os.path.join(ROOT, ".git")):
        steps.append(("privacy scan", [python, "-m", "nexo", "privacy", "scan", ROOT]))
        empty = subprocess.run(["git", "hash-object", "-t", "tree", "--stdin"], cwd=ROOT, input="", capture_output=True, encoding="utf-8", errors="replace").stdout.strip()
        steps.append(("whitespace check", ["git", "diff", "--check", empty or "HEAD"]))
    for label, cmd in steps:
        say("» " + label)
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        if subprocess.run(cmd, cwd=ROOT, env=env).returncode != 0:
            raise InstallError(
                "Step failed: {}. Fix the error above and run {} --dev again (it is safe to rerun).".format(
                    label, INSTALLER
                )
            )
    say()
    say("Ready. Activate the environment with `{}`; `nexo --help` then works.".format(
        ".venv\\Scripts\\activate" if WINDOWS else ". .venv/bin/activate"))
    return 0


# ---------- CLI entrypoint ----------

def build_parser():
    parser = argparse.ArgumentParser(
        prog=os.path.basename(INSTALLER.replace("\\", "/")),
        description="Canonical installer for Nexo (CLI, vault, Obsidian plugins, CSS snippet and City check).",
    )
    parser.add_argument(
        "--vault",
        help="vault folder to create, upgrade or adopt (required in non-interactive mode; prompted otherwise)",
    )
    parser.add_argument(
        "--config-dir",
        default=".obsidian",
        help="Obsidian's configuration folder name in the vault (default: .obsidian)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="plan only: run detection and prerequisite checks and describe what each stage would do; write nothing",
    )
    parser.add_argument(
        "--adopt",
        action="store_true",
        help="explicit approval to manage an existing non-Nexo folder without touching its notes",
    )
    parser.add_argument(
        "--no-update",
        action="store_true",
        help="do not apply template updates to an existing Nexo vault (plan only)",
    )
    parser.add_argument(
        "--no-enable",
        dest="enable",
        action="store_false",
        help="copy plugins and snippet without modifying community-plugins.json or appearance.json",
    )
    parser.add_argument(
        "--no-cli",
        action="store_true",
        help="use this checkout's src/ instead of installing the CLI into a virtual environment",
    )
    parser.add_argument(
        "--reinstall",
        action="store_true",
        help="reinstall the CLI even when the installed version already matches",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="open the vault in Obsidian after a successful installation",
    )
    parser.add_argument(
        "--packages",
        default=None,
        metavar="IDS",
        help="comma-separated package ids to add, or `recommended` (default: recommended on first install, keep set on rerun)",
    )
    parser.add_argument(
        "--remove",
        default="",
        metavar="IDS",
        help="comma-separated optional package ids to remove (never deletes vault files)",
    )
    parser.add_argument(
        "--agents",
        default=None,
        metavar="IDS",
        help="comma-separated agent ids that receive skill links (default: every detected verified agent)",
    )
    parser.add_argument(
        "--discovery-folder",
        default=None,
        metavar="FOLDER",
        help="vault-relative folder for the discovery inbox (package `discovery`; default 60-Discovery on standard vaults)",
    )
    parser.add_argument(
        "--degree-folder",
        default=None,
        metavar="FOLDER",
        help="vault-relative folder for the degree roadmap (package `degree`; default 25-Courses/Degree on standard vaults)",
    )
    parser.add_argument(
        "--calendar-folder",
        default=None,
        metavar="FOLDER",
        help="vault-relative folder for the study calendar (package `calendar`; default 25-Courses/Calendar on standard vaults)",
    )
    parser.add_argument(
        "--work-folder",
        default=None,
        metavar="FOLDER",
        help="vault-relative folder for the project workspace (package `work`; default 20-Projects/Workspace on standard vaults)",
    )
    parser.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation; required without a terminal, once the user approved the plan of --check")
    parser.add_argument("--json", action="store_true", help="print one machine-readable JSON report")

    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--catalog",
        action="store_true",
        help="show the package catalog and detected agents (writes nothing)",
    )
    group.add_argument(
        "--status",
        action="store_true",
        help="show installed packages, skill integrity, agent links and problems (writes nothing)",
    )
    group.add_argument(
        "--uninstall",
        action="store_true",
        help="remove Nexo plugins and CSS snippet from the vault (after a backup) and disable them",
    )
    group.add_argument(
        "--restore",
        nargs="?",
        const="latest",
        metavar="BACKUP",
        help="restore a plugin/snippet backup (default: the latest)",
    )
    group.add_argument("--list-backups", action="store_true", help="list the backups of the vault")
    group.add_argument(
        "--dev",
        action="store_true",
        help="contributor setup: .venv, editable install, plugin builds, tests and privacy scan",
    )
    return parser


def main(argv=None):
    osfiles.prepare_output()
    args = build_parser().parse_args(argv)
    try:
        if args.config_dir in ("", ".", "..") or "/" in args.config_dir or "\\" in args.config_dir:
            raise InstallError("--config-dir is the name of a folder of the vault, such as .obsidian: {}".format(args.config_dir))
        if args.catalog:
            return show_catalog(args)
        if args.status:
            return show_status(args)
        if args.dev:
            return dev(args)
        if args.uninstall:
            return uninstall(args)
        if args.restore:
            return restore(args)
        if args.list_backups:
            return list_backups(args)
        return install(args)
    except InstallError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), flush=True)
        else:
            say("error: {}".format(exc))
        return 1
    except KeyboardInterrupt:
        say("\nInterrupted. Re-run {} to resume safely.".format(INSTALLER), quiet=args.json)
        return 130


if __name__ == "__main__":
    sys.exit(main())
