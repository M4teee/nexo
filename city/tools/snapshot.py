"""Read-only snapshot of a vault, in the format Nexo City's adapter reads (city/src/adapter.js).

    python3 city/tools/snapshot.py VAULT [--out FILE]      # prints the JSON, or writes it to FILE

It imitates what the plugin gets from Obsidian's API: every file outside hidden folders, simple frontmatter properties and
resolved internal links ([[target]] by path or by name, as Obsidian resolves them). It never writes into the vault, follows
no symbolic link out of it, and needs only the standard library (Python 3.8+).

A snapshot contains note names and paths: keep it out of public repositories. The preview tool writes it to a temporary
directory and deletes it.
"""
import datetime
import json
import os
import re
import sys

MAX_NOTE_BYTES = 2 * 1024 * 1024    # larger notes are counted but not parsed for properties or links


def frontmatter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    props = {}
    if not m:
        return props
    key = None
    for line in m.group(1).splitlines():
        lm = re.match(r"^([\w\-]+):\s*(.*)$", line)
        if lm:
            key, v = lm.group(1), lm.group(2).strip()
            if v.startswith("[") and v.endswith("]"):
                v = [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
            else:
                v = v.strip("\"'")
            props[key] = v if v != "" else []
        elif key and line.strip().startswith("- ") and isinstance(props.get(key), list):
            props[key].append(line.strip()[2:].strip("\"'"))
    return props


def list_files(vault):
    paths = []
    for folder, dirs, files in os.walk(vault):           # os.walk does not follow symlinked folders
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")  # nor junctions of Windows, which Python 3.11 does follow
                         and getattr(os.lstat(os.path.join(folder, d)), "st_reparse_tag", 0) != 0xA0000003)
        for name in sorted(files):
            full = os.path.join(folder, name)
            if name.startswith(".") or os.path.islink(full):
                continue
            paths.append(os.path.relpath(full, vault).replace(os.sep, "/"))
    return paths


def snapshot(vault):
    vault = os.path.abspath(vault)
    paths = list_files(vault)
    by_name = {}
    for p in paths:
        by_name.setdefault(os.path.basename(p).lower(), []).append(p)
    known = set(paths)

    def resolve(target, origin):
        target = target.split("|")[0].split("#")[0].strip()
        if not target:
            return None
        for c in (target, target + ".md"):
            if c in known:
                return c
            rel = os.path.normpath(os.path.join(os.path.dirname(origin), c)).replace(os.sep, "/")
            if rel in known:
                return rel
        name = os.path.basename(target).lower()
        for n in (name, name + ".md"):
            matches = [p for p in by_name.get(n, []) if p.lower().endswith(target.lower()) or p.lower().endswith(target.lower() + ".md")] or by_name.get(n, [])
            if matches:
                same = [p for p in matches if os.path.dirname(p) == os.path.dirname(origin)]
                return (same or sorted(matches, key=len))[0]
        return None

    files = []
    for p in paths:
        full = os.path.join(vault, p)
        st = os.stat(full)
        entry = {"ruta": p, "tam": st.st_size, "mtime": int(st.st_mtime * 1000), "props": {}, "enlaces": []}
        if p.endswith(".md") and st.st_size <= MAX_NOTE_BYTES:
            with open(full, encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
            entry["props"] = frontmatter(text)
            seen = []
            for m in re.finditer(r"\[\[([^\]]+)\]\]", text):
                x = resolve(m.group(1), p)
                if x and x not in seen:
                    seen.append(x)
            entry["enlaces"] = seen
        files.append(entry)
    return {"boveda": os.path.basename(vault.rstrip(os.sep)) or "Vault", "generada": datetime.datetime.now().isoformat(timespec="seconds"), "archivos": files}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    vault = os.path.expanduser(argv[0])
    if not os.path.isdir(vault):
        print("error: not a directory: {}".format(vault), file=sys.stderr)
        return 2
    data = json.dumps(snapshot(vault), ensure_ascii=False)
    if "--out" in argv:
        with open(argv[argv.index("--out") + 1], "w", encoding="utf-8") as handle:
            handle.write(data)
    else:
        print(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
