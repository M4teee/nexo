"""Generate a vault's Nexo City outside Obsidian and report what it contains. Read-only.

    python3 city/tools/preview.py VAULT [--profile FILE.json] [--json]

It takes a snapshot of the vault (city/tools/snapshot.py), runs the real city engine on it (adapter, layout, buildings,
traffic: everything except WebGL drawing) with a JavaScript runtime, and prints a summary: islands, towers, buildings,
links and warnings. The installer uses it to check that the user's own city can be generated.

JavaScript runtime: JavaScriptCore's `jsc` (present on every macOS) or `node`. Without one it exits with code 3.
The snapshot and the runner live in a temporary directory that is deleted afterwards; nothing is written to the vault.
Exit codes: 0 generated, 1 the engine failed, 2 bad input, 3 no JavaScript runtime.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CITY = os.path.normpath(os.path.join(HERE, ".."))
sys.path.insert(0, HERE)
from snapshot import snapshot  # noqa: E402

JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"

RUNNER = r"""
import { buildCity, emptyMemory } from "%(city)s/src/city.js";
import { PROFILE as DEFAULTS, mergeProfile } from "%(city)s/src/profile.js";
import { SNAPSHOT, PROFILE } from "./data.mjs";
if (typeof globalThis.performance === "undefined") globalThis.performance = { now: () => Date.now() };
const out = (s) => (typeof print === "function" ? print(s) : console.log(s));
try {
  const C = buildCity(SNAPSHOT, emptyMemory(), mergeProfile(DEFAULTS, PROFILE));
  const org = C.org, island = (I) => ({ id: I.id, name: I.name, kind: I.kind, folder: I.folder, towers: I.children.map(N => N.name),
    documents: [...I.groups, ...I.children.flatMap(N => N.groups)].reduce((n, g) => n + g.documents.length, 0) });
  out("NEXO-CITY " + JSON.stringify({ ok: true, vault: org.vault, signature: C.signature, files: org.count.files, links: org.count.links,
    islands: [...org.focusIslands, ...org.supportIslands].map(island), workshop: { ...island(org.workshop), available: org.workshop.available },
    relations: org.relations.length, vehicles: C.traffic.length, buildings: C.buildings.length, warnings: org.warnings, ms: C.timings.generationMs }));
} catch (err) { out("NEXO-CITY " + JSON.stringify({ ok: false, error: String((err && err.stack) || err) })); }
"""


def runtime():
    if os.path.exists(JSC):
        return [JSC, "-m"]
    node = shutil.which("node")
    return [node] if node else None


def generate(vault, profile=None, timeout=120):
    """Return the summary dict; raises RuntimeError when there is no JavaScript runtime."""
    cmd = runtime()
    if not cmd:
        raise RuntimeError("no JavaScript runtime (jsc or node) to run the city engine")
    data = snapshot(vault)
    tmp = tempfile.mkdtemp(prefix="nexo-city-")
    try:
        with open(os.path.join(tmp, "data.mjs"), "w", encoding="utf-8") as handle:
            handle.write("export const SNAPSHOT = {};\nexport const PROFILE = {};\n".format(json.dumps(data, ensure_ascii=False), json.dumps(profile)))
        runner = os.path.join(tmp, "run.mjs")
        with open(runner, "w", encoding="utf-8") as handle:
            handle.write(RUNNER % {"city": pathlib.Path(CITY).as_uri() if os.name == "nt" else CITY})
        proc = subprocess.run(cmd + [runner], capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for line in proc.stdout.splitlines():
        if line.startswith("NEXO-CITY "):
            return json.loads(line[len("NEXO-CITY "):])
    return {"ok": False, "error": (proc.stderr or proc.stdout or "no output").strip()[-2000:]}


KINDS = {"foco": "focus", "soporte": "support", "taller": "workshop"}  # internal names of the city engine


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    vault = os.path.abspath(os.path.expanduser(argv[0]))
    as_json = "--json" in argv
    if not os.path.isdir(vault):
        print(json.dumps({"ok": False, "error": "not a directory"}) if as_json else "error: not a directory: {}".format(vault))
        return 2
    profile = None
    if "--profile" in argv:
        with open(argv[argv.index("--profile") + 1], encoding="utf-8") as handle:
            profile = json.load(handle)
    try:
        result = generate(vault, profile)
    except RuntimeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}) if as_json else "skipped: {}".format(exc))
        return 3
    if as_json:
        print(json.dumps(result, indent=2))
    elif result.get("ok"):
        print("City of {}: {} islands, {} buildings, {} viaducts, {} vehicles ({} files, {} links, {} ms)".format(
            result["vault"], len(result["islands"]) + (1 if result["workshop"]["available"] else 0), result["buildings"],
            result["relations"], result["vehicles"], result["files"], result["links"], result["ms"]))
        for i in result["islands"] + ([result["workshop"]] if result["workshop"]["available"] else []):
            print("  {:<22} {:<8} {:>4} documents  {}".format(i["name"][:22], KINDS.get(i["kind"], i["kind"]), i["documents"], ", ".join(i["towers"][:6]) + (" …" if len(i["towers"]) > 6 else "")))
        for w in result["warnings"]:
            print("  note: " + w)
    else:
        print("error: the city engine failed:\n" + result.get("error", ""))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
