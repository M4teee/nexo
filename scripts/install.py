"""Install the Nexo Navigator Obsidian plugin from this checkout into an Obsidian vault.

Usually run through ./install.sh (macOS, Linux) or `py scripts\\install.py` (Windows). Standard library only, Python 3.8+.

    install.py                      build, pick the vault (asks when Obsidian knows several), install, verify
    install.py --vault PATH         install into that vault
    install.py --no-enable          copy the files but do not add the plugin to community-plugins.json
    install.py --uninstall          remove the plugin (after a backup) and disable it
    install.py --restore [NAME]     put back a backup (the latest one by default)
    install.py --list-backups       list the backups of the vault
    install.py --dev                contributor setup: .venv, editable install, tests and build check (Python 3.11+)

What it touches, and nothing else:
    <vault>/<config dir>/plugins/nexo-navigator/{main.js, manifest.json, styles.css}   (data.json, the plugin's own
        settings, is kept as it is)
    <vault>/<config dir>/community-plugins.json   (only to add or remove "nexo-navigator", and only while Obsidian
        is closed: a running Obsidian rewrites that file from memory)
Before replacing or removing an existing installation, the whole plugin folder and community-plugins.json are copied
to a backup folder outside the vault (see backup_root()). Rerunning with nothing to change changes nothing.

Environment overrides, used by the tests: NEXO_OBSIDIAN_CONFIG (path of Obsidian's obsidian.json), NEXO_BACKUP_DIR,
NEXO_OBSIDIAN_RUNNING (1 or 0, skips process detection).
"""
import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PLUGIN_ID = "nexo-navigator"
PLUGIN_FILES = ("main.js", "manifest.json", "styles.css")
COMMUNITY = "community-plugins.json"


class InstallError(Exception):
    """A problem the user can fix; the message says how. Nothing was changed when it is raised before writing."""


def say(message=""):
    print(message, flush=True)


# ---------- building ----------

def build_plugin():
    path = os.path.join(ROOT, "scripts", "build_obsidian_plugin.py")
    if not os.path.isfile(path) or not os.path.isdir(os.path.join(ROOT, "obsidian-plugin", "src")):
        raise InstallError("This does not look like a complete Nexo checkout (obsidian-plugin/ or scripts/ is missing). "
                           "Clone the repository again or download the full ZIP.")
    spec = importlib.util.spec_from_file_location("build_obsidian_plugin", path)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    try:
        files = builder.build()
    except SystemExit as exc:
        raise InstallError("The plugin build failed: {}".format(exc)) from None
    manifest = json.loads(files["manifest.json"].decode("utf-8"))
    if manifest.get("id") != PLUGIN_ID or "module.exports" not in files["main.js"].decode("utf-8"):
        raise InstallError("The built plugin is not valid (unexpected manifest id or bundle).")
    return files, manifest


def digest(data):
    return hashlib.sha256(data).hexdigest()


# ---------- finding the vault ----------

def registry_paths():
    if os.environ.get("NEXO_OBSIDIAN_CONFIG"):
        return [os.environ["NEXO_OBSIDIAN_CONFIG"]]
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return [os.path.join(home, "Library", "Application Support", "obsidian", "obsidian.json")]
    if sys.platform.startswith("win"):
        return [os.path.join(os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming")), "obsidian", "obsidian.json")]
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return [os.path.join(config, "obsidian", "obsidian.json"),
            os.path.join(home, ".var", "app", "md.obsidian.Obsidian", "config", "obsidian", "obsidian.json"),
            os.path.join(home, "snap", "obsidian", "current", ".config", "obsidian", "obsidian.json")]


def known_vaults():
    """Vaults Obsidian has opened on this machine (from its obsidian.json), existing ones only, most recent first."""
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


def choose_vault(args):
    if args.vault:
        return os.path.abspath(os.path.expanduser(args.vault))
    vaults = known_vaults()
    interactive = sys.stdin.isatty() and not args.yes
    if not vaults:
        raise InstallError("No Obsidian vault found on this machine. Open your vault in Obsidian once, or pass it "
                           "explicitly: ./install.sh --vault /path/to/vault")
    if len(vaults) == 1:
        path = vaults[0]["path"]
        if args.yes:
            return path
        if not interactive:
            raise InstallError("Found one vault, {}. Confirm with --yes, or pass --vault PATH.".format(path))
        answer = input("Install into {}? [Y/n] ".format(path)).strip().lower()
        if answer not in ("", "y", "yes", "s", "si", "sí"):
            raise InstallError("Cancelled. Pass --vault PATH to choose another vault.")
        return path
    if not interactive:
        raise InstallError("Obsidian knows several vaults; choose one with --vault PATH:\n" + "\n".join("  " + v["path"] for v in vaults))
    say("Obsidian knows these vaults:")
    for i, v in enumerate(vaults, 1):
        say("  {}. {}{}".format(i, v["path"], "  (open)" if v["open"] else ""))
    answer = input("Install into which one? [1-{}] ".format(len(vaults))).strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(vaults):
        raise InstallError("Cancelled: no vault chosen.")
    return vaults[int(answer) - 1]["path"]


def check_vault(vault, config_dir):
    if not os.path.isdir(vault):
        raise InstallError("Not a directory: {}".format(vault))
    config = os.path.join(vault, config_dir)
    if not os.path.isdir(config):
        raise InstallError("{} has no {}/ folder, so it is not an Obsidian vault yet. Open it once in Obsidian "
                           "(Open folder as vault) and run this again.".format(vault, config_dir))
    for p in (config, os.path.join(config, "plugins"), os.path.join(config, "plugins", PLUGIN_ID)):
        if os.path.islink(p):
            raise InstallError("{} is a symbolic link; refusing to write through it.".format(p))
    plugin = os.path.join(config, "plugins", PLUGIN_ID)
    if os.path.lexists(plugin) and not os.path.isdir(plugin):
        raise InstallError("{} exists but is not a folder; move it away and run this again.".format(plugin))
    nexo_config = os.path.join(vault, ".nexo", "config.toml")
    if os.path.isfile(nexo_config):
        with open(nexo_config, encoding="utf-8") as handle:
            if 'layout = "custom"' not in handle.read():
                raise InstallError("{} is a standard Nexo vault: the plugin is part of its template and is updated with "
                                   "`nexo vault update {} --apply`, which keeps Nexo's records consistent.".format(vault, vault))
    return config


# ---------- Obsidian state ----------

def obsidian_running():
    forced = os.environ.get("NEXO_OBSIDIAN_RUNNING")
    if forced in ("0", "1"):
        return forced == "1"
    try:
        if sys.platform.startswith("win"):
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Obsidian.exe", "/NH"], capture_output=True, text=True, timeout=10).stdout
            return "obsidian.exe" in out.lower()
        name = "Obsidian" if sys.platform == "darwin" else "obsidian"
        return subprocess.run(["pgrep", "-x", name], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None          # unknown: treated as running, the safe side


def read_enabled(config):
    path = os.path.join(config, COMMUNITY)
    if not os.path.lexists(path):
        return path, None
    if os.path.islink(path) or not os.path.isfile(path):
        raise InstallError("{} is not a regular file; fix it, or use --no-enable.".format(path))
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except ValueError as exc:
        raise InstallError("{} is not valid JSON ({}). Nothing was changed. Fix the file, or run again with "
                           "--no-enable and enable the plugin in Obsidian.".format(path, exc)) from None
    if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
        raise InstallError("{} should be a JSON list of plugin ids. Nothing was changed; fix it or use --no-enable.".format(path))
    return path, data


def write_atomic(path, data):
    folder = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".nexo-tmp-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---------- backups ----------

def backup_root():
    if os.environ.get("NEXO_BACKUP_DIR"):
        return os.environ["NEXO_BACKUP_DIR"]
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        base = os.path.join(home, "Library", "Application Support", "Nexo")
    elif sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local")), "Nexo")
    else:
        base = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "nexo")
    return os.path.join(base, "obsidian-plugin-backups")


def vault_key(vault):
    name = "".join(c if c.isalnum() or c in "-_" else "-" for c in os.path.basename(os.path.normpath(vault))) or "vault"
    return "{}-{}".format(name, digest(os.path.realpath(vault).encode("utf-8"))[:8])


def backups_of(vault):
    folder = os.path.join(backup_root(), vault_key(vault))
    if not os.path.isdir(folder):
        return folder, []
    return folder, sorted((d for d in os.listdir(folder) if os.path.isfile(os.path.join(folder, d, "backup.json"))), reverse=True)


def make_backup(vault, config, reason):
    """Copy the plugin folder and community-plugins.json out of the vault. Returns the backup folder."""
    plugin = os.path.join(config, "plugins", PLUGIN_ID)
    for base, dirs, names in os.walk(plugin):
        for n in dirs + names:
            if os.path.islink(os.path.join(base, n)):
                raise InstallError("{} contains a symbolic link ({}); refusing to back it up or replace it.".format(plugin, os.path.join(base, n)))
    folder, _ = backups_of(vault)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = os.path.join(folder, stamp)
    os.makedirs(target)
    version = None
    if os.path.isdir(plugin):
        shutil.copytree(plugin, os.path.join(target, PLUGIN_ID))
        try:
            with open(os.path.join(plugin, "manifest.json"), encoding="utf-8") as handle:
                version = json.load(handle).get("version")
        except (OSError, ValueError):
            pass
    community = os.path.join(config, COMMUNITY)
    if os.path.isfile(community):
        shutil.copy2(community, os.path.join(target, COMMUNITY))
    record = {"vault": os.path.realpath(vault), "config_dir": os.path.basename(config), "created": stamp, "reason": reason,
              "plugin_version": version, "files": sorted(os.listdir(os.path.join(target, PLUGIN_ID))) if os.path.isdir(os.path.join(target, PLUGIN_ID)) else []}
    with open(os.path.join(target, "backup.json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
    return target


# ---------- actions ----------

def install(args):
    say("Nexo Navigator installer")
    files, manifest = build_plugin()
    say("  built        version {} from obsidian-plugin/ ({} files)".format(manifest["version"], len(files)))
    vault = choose_vault(args)
    config = check_vault(vault, args.config_dir)
    plugin = os.path.join(config, "plugins", PLUGIN_ID)
    community, enabled = read_enabled(config) if args.enable else (None, None)   # validated before anything is written
    say("  vault        {}".format(vault))
    say("  destination  {}".format(plugin))

    current = {}
    for name in PLUGIN_FILES:
        p = os.path.join(plugin, name)
        if os.path.isfile(p):
            with open(p, "rb") as handle:
                current[name] = handle.read()
    changed = [n for n in PLUGIN_FILES if current.get(n) != files[n]]
    needs_enable = args.enable and PLUGIN_ID not in (enabled or [])
    running = obsidian_running() if needs_enable else False
    write_community = needs_enable and running is False
    had_plugin = os.path.isdir(plugin) and bool(os.listdir(plugin))

    # one backup, taken before anything is written, of everything that is about to change
    backup = None
    if (changed and had_plugin) or (write_community and os.path.isfile(community)):
        backup = make_backup(vault, config, "update" if current else ("replace" if had_plugin else "enable"))
        say("  backup       {}".format(backup))
    if changed:
        os.makedirs(plugin, exist_ok=True)
        for name in PLUGIN_FILES:
            if name in changed:
                write_atomic(os.path.join(plugin, name), files[name])
        say("  installed    {}".format(", ".join(changed)) + ("  (updated from {})".format(json.loads(current["manifest.json"]).get("version")) if "manifest.json" in current else ""))
    else:
        say("  installed    already up to date, nothing written")

    enable_note = None
    if write_community:
        write_atomic(community, (json.dumps((enabled or []) + [PLUGIN_ID], indent=2) + "\n").encode("utf-8"))
        say("  enabled      added {} to {}".format(PLUGIN_ID, COMMUNITY))
    elif needs_enable:
        enable_note = ("Obsidian is running{}, so community-plugins.json was left alone (Obsidian would overwrite it). "
                       "Enable the plugin in Settings › Community plugins, or quit Obsidian and run this again."
                       .format("" if running else " (or could not be checked)"))
    elif args.enable:
        say("  enabled      already listed in {}".format(COMMUNITY))

    # verify what is on disk now
    for name in PLUGIN_FILES:
        with open(os.path.join(plugin, name), "rb") as handle:
            if digest(handle.read()) != digest(files[name]):
                raise InstallError("Verification failed for {}: the installed file differs from the build. "
                                   "Run this again; if it persists, restore with --restore.".format(name))
    with open(os.path.join(plugin, "manifest.json"), encoding="utf-8") as handle:
        installed_version = json.load(handle)["version"]
    say("  verified     {} files match the build (SHA-256), manifest version {}".format(len(PLUGIN_FILES), installed_version))
    say()
    if enable_note:
        say("Next: " + enable_note)
    elif not args.enable:
        say("Next: enable “Nexo Navigator” in Obsidian › Settings › Community plugins.")
    elif changed:
        say("Next: open the vault in Obsidian. If it asks about restricted mode, choose to trust the vault's plugins; "
            "if Obsidian was already open, reload it (Command palette › “Reload app without saving”).")
    else:
        say("Nothing to do: the vault already has this version.")
    if backup and had_plugin and changed:
        say("Undo: ./install.sh --vault \"{}\" --restore   (puts back the previous version)".format(vault))
    elif changed and not had_plugin:
        say("Undo: ./install.sh --vault \"{}\" --uninstall".format(vault))
    return 0


def restore(args):
    vault = choose_vault(args)
    config = check_vault(vault, args.config_dir)
    folder, names = backups_of(vault)
    if not names:
        raise InstallError("No backups for {} in {}.".format(vault, folder))
    name = names[0] if args.restore == "latest" else args.restore
    if name not in names:
        raise InstallError("No backup named {}. Available: {}".format(name, ", ".join(names)))
    source = os.path.join(folder, name, PLUGIN_ID)
    if not os.path.isdir(source):
        raise InstallError("Backup {} holds no plugin folder (it was taken before the first install); use --uninstall instead.".format(name))
    plugin = os.path.join(config, "plugins", PLUGIN_ID)
    safety = make_backup(vault, config, "before-restore") if os.path.isdir(plugin) else None
    staging = tempfile.mkdtemp(prefix=".nexo-restore-", dir=os.path.join(config, "plugins"))
    try:
        shutil.copytree(source, os.path.join(staging, PLUGIN_ID))
        if os.path.isdir(plugin):
            shutil.rmtree(plugin)
        os.replace(os.path.join(staging, PLUGIN_ID), plugin)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    say("Restored {} from backup {}".format(plugin, os.path.join(folder, name)))
    if safety:
        say("The replaced version was saved first in {}".format(safety))
    say("Reload Obsidian to load it (Command palette › “Reload app without saving”).")
    return 0


def uninstall(args):
    vault = choose_vault(args)
    config = check_vault(vault, args.config_dir)
    plugin = os.path.join(config, "plugins", PLUGIN_ID)
    community, enabled = read_enabled(config)
    listed = PLUGIN_ID in (enabled or [])
    if not os.path.isdir(plugin) and not listed:
        say("Nexo Navigator is not installed in {}; nothing to do.".format(vault))
        return 0
    running = obsidian_running()
    if listed and running is not False:
        raise InstallError("Obsidian is running. Disable Nexo Navigator in Settings › Community plugins first, or quit "
                           "Obsidian, then run --uninstall again. Nothing was changed.")
    backup = make_backup(vault, config, "uninstall")
    if listed:
        write_atomic(community, (json.dumps([x for x in enabled if x != PLUGIN_ID], indent=2) + "\n").encode("utf-8"))
    if os.path.isdir(plugin):
        shutil.rmtree(plugin)
    say("Removed {} (its settings included) and disabled it.".format(plugin))
    say("Backup: {}   (put it back with --restore)".format(backup))
    return 0


def list_backups(args):
    vault = choose_vault(args)
    folder, names = backups_of(vault)
    if not names:
        say("No backups for {} (folder {}).".format(vault, folder))
        return 0
    say("Backups for {} in {}:".format(vault, folder))
    for n in names:
        with open(os.path.join(folder, n, "backup.json"), encoding="utf-8") as handle:
            r = json.load(handle)
        say("  {}  {:<14} plugin {}".format(n, r.get("reason", ""), r.get("plugin_version") or "-"))
    return 0


def dev(args):
    if sys.version_info < (3, 11):
        raise InstallError("Contributor setup needs Python 3.11 or newer (this is {}.{}). Install it (macOS: "
                           "`brew install python@3.13` or python.org) and run ./install.sh --dev again.".format(*sys.version_info[:2]))
    venv = os.path.join(ROOT, ".venv")
    python = os.path.join(venv, "Scripts" if sys.platform.startswith("win") else "bin", "python")
    steps = []
    if not os.path.exists(python):
        steps.append(("create .venv", [sys.executable, "-m", "venv", venv]))
    steps += [("install Nexo in editable mode (downloads setuptools)", [python, "-m", "pip", "install", "--quiet", "-e", ROOT]),
              ("build the Obsidian plugin", [python, os.path.join(ROOT, "scripts", "build_obsidian_plugin.py")]),
              ("run the test suite", [python, "-m", "unittest", "discover", "-s", os.path.join(ROOT, "tests")])]
    # the privacy scan checks what Git would publish; in a downloaded ZIP (no .git) it would scan .venv too
    if os.path.isdir(os.path.join(ROOT, ".git")) or os.path.isfile(os.path.join(ROOT, ".git")):
        steps.append(("privacy scan", [python, "-m", "nexo", "privacy", "scan", ROOT]))
    for label, cmd in steps:
        say("» " + label)
        env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
        if subprocess.run(cmd, cwd=ROOT, env=env).returncode != 0:
            raise InstallError("Step failed: {}. Fix the error above and run ./install.sh --dev again (it is safe to rerun).".format(label))
    say()
    say("Ready. Activate the environment with `. .venv/bin/activate`; `nexo --help` then works.")
    say("Plugin: edit obsidian-plugin/src/, run `python scripts/build_obsidian_plugin.py`, then ./install.sh to try it in a vault.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="install.sh", description="Build and install the Nexo Navigator Obsidian plugin into a vault.")
    parser.add_argument("--vault", help="vault folder (default: the vault Obsidian knows, or a choice when it knows several)")
    parser.add_argument("--config-dir", default=".obsidian", help="Obsidian's configuration folder name in the vault (default: .obsidian)")
    parser.add_argument("--no-enable", dest="enable", action="store_false", help="copy the files without enabling the plugin")
    parser.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--uninstall", action="store_true", help="remove the plugin from the vault (after a backup)")
    group.add_argument("--restore", nargs="?", const="latest", metavar="BACKUP", help="restore a backup (default: the latest)")
    group.add_argument("--list-backups", action="store_true", help="list the backups of the vault")
    group.add_argument("--dev", action="store_true", help="contributor setup: .venv, editable install, build and tests")
    args = parser.parse_args(argv)
    try:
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
        say("error: {}".format(exc))
        return 1
    except KeyboardInterrupt:
        say("\nInterrupted. Files are replaced one by one atomically; run the installer again to finish.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
