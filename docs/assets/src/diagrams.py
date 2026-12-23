"""Generate the documentation diagrams as HTML pages in diagrams/ (rendered to PNG by render.sh).

    python3 docs/assets/src/diagrams.py

Each diagram is a list of boxes, connectors and labels laid out on a fixed 1x canvas, styled with brand.css.
The content mirrors the implementation in src/nexo/; update it here when the design changes.
"""
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = 1200

MARK = (
    '<svg viewBox="0 0 24 24" class="mk"><g fill="#eeeeee">'
    '<rect x="10.2" y="1.2" width="3.6" height="3.6" transform="rotate(45 12 3)"/><rect x="5.7" y="5.7" width="3.6" height="3.6" transform="rotate(45 7.5 7.5)"/>'
    '<rect x="14.7" y="5.7" width="3.6" height="3.6" transform="rotate(45 16.5 7.5)"/><rect x="1.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 3 12)"/>'
    '<rect x="10.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 12 12)"/><rect x="19.2" y="10.2" width="3.6" height="3.6" transform="rotate(45 21 12)"/>'
    '<rect x="5.7" y="14.7" width="3.6" height="3.6" transform="rotate(45 7.5 16.5)"/><rect x="14.7" y="14.7" width="3.6" height="3.6" transform="rotate(45 16.5 16.5)"/>'
    '<rect x="10.2" y="19.2" width="3.6" height="3.6" transform="rotate(45 12 21)"/></g></svg>'
)

STYLE = """
body { width: %(w)dpx; height: %(h)dpx; overflow: hidden; background: #161616; position: relative; }
.frame { position: absolute; inset: 14px; --bg: transparent; border: 0; }
.head { position: absolute; left: 44px; top: 34px; right: 44px; display: flex; align-items: baseline; gap: 16px; }
.head .mk { width: 15px; height: 15px; align-self: center; }
.head .fig { font: 500 11px var(--f-mono); letter-spacing: .16em; color: var(--text-3); }
.head .title { font: 600 23px var(--f-brand); letter-spacing: -.015em; color: #f2f2f2; }
.head .note { margin-left: auto; font: 500 10.5px var(--f-mono); letter-spacing: .14em; color: var(--text-3); text-transform: uppercase; }
.n { position: absolute; padding: 13px 16px 12px; background: var(--panel-2); border: 1px solid var(--line-2); }
.n.core { background: var(--panel); border-color: #6a6a6a; }
.n.opt { background: rgba(17,17,17,.55); border: 1px dashed var(--line-2); }
.n.ext { background: transparent; border: 1px dashed var(--line); }
.n.ext .t { color: var(--text-2); }
.n.ok { box-shadow: inset 3px 0 0 var(--ok); }
.n.bad { box-shadow: inset 3px 0 0 var(--bad); }
.n.warn { box-shadow: inset 3px 0 0 var(--amber); }
.n.actor { background: transparent; border: 1px solid var(--line); text-align: center; }
.k { font: 500 10px var(--f-mono); letter-spacing: .16em; color: var(--text-3); text-transform: uppercase; margin-bottom: 6px; }
.k b { font-weight: 500; color: var(--amber-t); }
.k i { font-style: normal; color: var(--ok); }
.k u { text-decoration: none; color: var(--bad); }
.t { font: 600 17px/1.2 var(--f-brand); color: #f2f2f2; letter-spacing: -.01em; }
.s { margin-top: 7px; font: 400 12px/1.55 var(--f-mono); color: var(--text-2); }
.s code, .t code { font: inherit; color: var(--text); }
.t code { font: 500 16px var(--f-mono); }
.el { position: absolute; transform: translate(-50%%, -50%%); padding: 2px 7px; background: #161616;
      font: 500 10px var(--f-mono); letter-spacing: .14em; color: var(--text-3); text-transform: uppercase; white-space: nowrap; }
.grp { position: absolute; border: 1px dashed var(--line); }
.grp > .gl { position: absolute; left: 12px; top: -8px; padding: 0 7px; background: #161616;
             font: 500 10px var(--f-mono); letter-spacing: .16em; color: var(--text-3); text-transform: uppercase; }
.row { position: absolute; display: flex; align-items: center; gap: 14px; padding: 0 16px; background: var(--panel-2); border: 1px solid var(--line); }
.row code { font: 500 13px var(--f-mono); color: var(--text); min-width: 170px; }
.row span { font: 400 12.5px var(--f-mono); color: var(--text-2); }
.row.warn { box-shadow: inset 3px 0 0 var(--amber); }
.badge { position: absolute; right: 14px; top: 12px; font: 500 9.5px var(--f-mono); letter-spacing: .16em; padding: 3px 7px; border: 1px solid; }
.badge.ok { color: var(--ok); border-color: rgba(70,209,96,.45); }
.badge.mine { color: var(--amber-t); border-color: rgba(234,217,162,.4); }
svg.wires { position: absolute; left: 0; top: 0; }
"""


class Diagram:
    def __init__(self, name, fig, title, height, note=""):
        self.name, self.fig, self.title, self.h, self.note = name, fig, title, height, note
        self.boxes, self.parts, self.paths, self.labels = {}, [], [], []

    def box(self, key, x, y, w, h, title, sub="", kind="", tag=""):
        self.boxes[key] = (x, y, w, h)
        cls = "n " + kind
        html = '<div class="%s" style="left:%dpx;top:%dpx;width:%dpx;height:%dpx">' % (cls.strip(), x, y, w, h)
        if tag:
            html += '<div class="k">%s</div>' % tag
        html += '<div class="t">%s</div>' % title
        if sub:
            html += '<div class="s">%s</div>' % sub.replace("\n", "<br>")
        self.parts.append(html + "</div>")

    def raw(self, html):
        self.parts.append(html)

    def group(self, x, y, w, h, label):
        self.parts.insert(0, '<div class="grp" style="left:%dpx;top:%dpx;width:%dpx;height:%dpx"><span class="gl">%s</span></div>' % (x, y, w, h, label))

    def anchor(self, key, side, at=0.5):
        x, y, w, h = self.boxes[key]
        return {"t": (x + w * at, y), "b": (x + w * at, y + h), "l": (x, y + h * at), "r": (x + w, y + h * at)}[side]

    def edge(self, a, sa, b, sb, label="", dashed=False, at_a=0.5, at_b=0.5, label_at=None, via=None, label_pos=None):
        (x1, y1), (x2, y2) = self.anchor(a, sa, at_a), self.anchor(b, sb, at_b)
        pts = [(x1, y1)]
        if via:
            pts += via
        elif sa in "tb" and sb in "tb":
            my = (y1 + y2) / 2 if label_at is None else label_at
            pts += [(x1, my), (x2, my)]
        elif sa in "lr" and sb in "lr":
            mx = (x1 + x2) / 2
            pts += [(mx, y1), (mx, y2)]
        elif sa in "lr":
            pts += [(x2, y1)]
        else:
            pts += [(x1, y2)]
        pts.append((x2, y2))
        d = "M" + " L".join("%.1f %.1f" % p for p in pts)
        self.paths.append('<path d="%s"%s marker-end="url(#arrow)"/>' % (d, ' stroke-dasharray="5 4"' if dashed else ""))
        if label:
            if label_pos is None:
                # Midpoint of the longest segment.
                segs = list(zip(pts, pts[1:]))
                (ax, ay), (bx, by) = max(segs, key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
                label_pos = ((ax + bx) / 2, (ay + by) / 2)
            self.labels.append('<div class="el" style="left:%dpx;top:%dpx">%s</div>' % (label_pos[0], label_pos[1], label))

    def write(self, out):
        page = ['<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">',
                '<meta name="size" content="%dx%d">' % (W, self.h),
                '<meta name="output" content="diagrams/%s.png">' % self.name,
                '<title>%s</title>' % escape(self.title),
                '<link rel="stylesheet" href="../brand.css">',
                "<style>%s</style>\n</head>\n<body>" % (STYLE % {"w": W, "h": self.h}),
                '<div class="frame brk"></div>',
                '<div class="head">%s<span class="fig">FIG. %s</span><span class="title">%s</span><span class="note">%s</span></div>'
                % (MARK, self.fig, self.title, self.note)]
        page += self.parts
        page.append('<svg class="wires" width="%d" height="%d"><defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" '
                    'markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 1 L9 5 L0 9 z" fill="#b0b0b0"/></marker></defs>'
                    '<g fill="none" stroke="#8c8c8c" stroke-width="1.4">%s</g></svg>' % (W, self.h, "".join(self.paths)))
        page += self.labels
        page.append("</body>\n</html>\n")
        out.write_text("\n".join(page), encoding="utf-8")


def ecosystem():
    d = Diagram("ecosystem", "01", "How Nexo fits together", 840, "local · no network")
    for i, (key, title, sub) in enumerate([("you", "You", "talk to your agent · use the pages"),
                                           ("agents", "AI agents", "run nexo for you · any provider"),
                                           ("ci", "Automation", "CI jobs · --json · exit codes")]):
        d.box(key, 80 + i * 360, 112, 320, 78, title, sub, "actor")
    d.box("cli", 80, 262, 1040, 110, "<code>nexo</code> command-line tool",
          "degree · calendar · vault · project · work · orchestrate · agent · obsidian · doctor · privacy\n"
          "Python standard library only · deterministic · one JSON object per command with --json", "core", "core · nexo-kit 0.2.0")
    d.box("vault", 80, 450, 330, 156, "Obsidian vault",
          "your notes, owned by you\n.nexo/ config · manifest · base\nlock · transaction journals\nAGENTS.md · Home.md · indexes",
          "", "data")
    d.box("proj", 435, 450, 330, 156, "Git projects",
          ".nexo-project.toml (optional)\ntask contracts · scope checks\ndecision records\nAGENTS.md + .nexo/skills/", "", "data")
    d.box("ext", 790, 450, 330, 156, "Vault extension",
          "one .py file in an adopted vault\nyour personal commands\nloaded only for the vault named\nin your user configuration",
          "opt", "<b>optional</b> · nexo run")
    d.box("obs", 80, 668, 685, 122, "Obsidian · Nexo Navigator plugin",
          "the degree, calendar and project pages in tabs, through the CLI;\na sidebar navigator with focus mode, which never writes notes", "", "plugin · nexo obsidian install")
    d.box("city", 790, 668, 330, 122, "Nexo City",
          "the vault as a 3D city;\noff until you add its package", "opt", "<b>optional</b> · plugin")
    for key in ("you", "agents", "ci"):
        d.edge(key, "b", "cli", "t", at_b={"you": 160 / 1040, "agents": 520 / 1040, "ci": 880 / 1040}[key])
    d.edge("cli", "b", "vault", "t", "transactions", at_a=165 / 1040)
    d.edge("cli", "b", "proj", "t", "reads git", at_a=520 / 1040)
    d.edge("cli", "b", "ext", "t", "nexo run", dashed=True, at_a=875 / 1040)
    d.edge("vault", "b", "obs", "t", "same files", dashed=True, at_b=165 / 685)
    return d


def modules():
    d = Diagram("modules", "02", "Package structure", 790, "src/nexo/")
    d.box("cli", 80, 110, 1040, 100, "<code>cli.py</code> · <code>errors.py</code>",
          "argument parsing · output (JSON or text) · exit codes 0 ok · 1 findings · 2 invalid · 3 conflict · 4 recovery", "core", "interface")
    cols = [("Study", "degree\nacademic_calendar\nscheduler\n*_app\nlocalapp\ndemo"),
            ("Vault", "vault\nnotes\nindexes\ncontext\naudit\ndiscovery"),
            ("Projects", "projects\ncontracts\nwork\nlanes\nworkflows\nkickoff\nprompts"),
            ("Agents", "agents\norchestration\npackages\n+ skills"),
            ("Upkeep", "updates\nmigrations\nobsidian\npersistence"),
            ("Safety", "privacy\narchives\nextensions")]
    for i, (title, sub) in enumerate(cols):
        d.box("c%d" % i, 80 + i * 177.2, 262, 154, 236, title, sub, "")
    d.group(64, 240, 1072, 276, "commands")
    d.boxes["grp"] = (64, 240, 1072, 276)
    d.box("tx", 80, 570, 340, 110, "<code>transaction.py</code>",
          "vault lock · journal · before-images\nrecovery · rollback · exclusive create", "core", "foundation")
    d.box("mf", 440, 570, 330, 110, "<code>manifest.py</code> · <code>config.py</code>",
          "ownership records · hashes\nTOML schema validation", "", "foundation")
    d.box("paths", 790, 570, 330, 110, "<code>paths.py</code> · <code>records.py</code>",
          "symlink-free containment\nvalidated JSON records", "", "foundation")
    d.raw('<div class="el" style="left:600px;top:735px;letter-spacing:.12em">package data: vault template with both plugins · agent skills · local pages · demo data</div>')
    d.edge("cli", "b", "grp", "t")
    d.edge("grp", "b", "mf", "t", "", at_b=160 / 330)
    return d


def transaction():
    d = Diagram("transaction", "03", "A vault transaction", 640, "init · index · update · resolve · migrate · rollback")
    steps = [("lock", "Lock", "flock .nexo/lock\nwait at most 10 s"),
             ("recover", "Recover", "roll back any\ninterrupted transaction"),
             ("stage", "Stage", "before-images and new\nfiles, fsynced"),
             ("journal", "Journal", "state prepared,\nthen applying")]
    for i, (k, t, s) in enumerate(steps):
        d.box(k, 80 + i * 270, 120, 230, 110, t, s, "core" if i == 0 else "", "%d" % (i + 1))
    for a, b in zip(steps, steps[1:]):
        d.edge(a[0], "r", b[0], "l")
    d.box("apply", 890, 300, 230, 110, "Apply", "check targets still match\nconfig + manifest last", "", "5")
    d.box("validate", 620, 300, 230, 110, "Validate", "the vault state\nis consistent", "", "6")
    d.box("commit", 350, 300, 230, 110, "Committed", "journal marked\ncommitted", "ok", "7 · <i>done</i>")
    d.edge("journal", "b", "apply", "t")
    d.edge("apply", "l", "validate", "r")
    d.edge("validate", "l", "commit", "r")
    d.box("fail", 890, 480, 230, 110, "Error · Ctrl-C · crash", "at any step after\nthe journal exists", "bad", "<u>failure</u>")
    d.box("rb", 620, 480, 230, 110, "Roll back", "restore before-images;\nfiles changed by others\nare kept, not deleted", "", "")
    d.box("same", 350, 480, 230, 110, "Vault as before", "immediately, or by the\nnext command or\nnexo vault recover", "", "")
    d.edge("apply", "b", "fail", "t", "", dashed=True)
    d.edge("fail", "l", "rb", "r", dashed=True)
    d.edge("rb", "l", "same", "r", dashed=True)
    d.box("note", 80, 300, 230, 290, "Guarantees",
          "One writer at a time.\n\nNothing is overwritten\nthat changed since\nthe plan.\n\nThe 10 newest updates\nkeep data for\nnexo vault rollback.", "ext", "")
    return d


def update():
    d = Diagram("update", "04", "Managed updates", 780, "nexo vault update")
    ins = [("mine", "Your file", "as it is now in the vault"),
           ("base", "Base version", ".nexo/base/&lt;path&gt;: what Nexo\nlast installed"),
           ("tpl", "New template", "shipped with the\ninstalled Nexo")]
    for i, (k, t, s) in enumerate(ins):
        d.box(k, 80, 120 + i * 130, 240, 110, t, s, "", "input")
    d.box("plan", 390, 245, 250, 120, "Plan", "read-only by default\n--apply: one transaction", "core", "nexo vault update")
    for k in ("mine", "base", "tpl"):
        d.edge(k, "r", "plan", "l")
    rows = [("replace", "unedited: replaced", ""),
            ("merge_managed_block", "Nexo block of AGENTS.md", ""),
            ("regenerate", "indexes are rebuilt", ""),
            ("add", "new product file", ""),
            ("keep_deleted", "you deleted it; stays so", ""),
            ("release", "not shipped; now yours", ""),
            ("conflict", "edited: writes .nexo-new", "warn")]
    for i, (code, text, cls) in enumerate(rows):
        d.raw('<div class="row %s" style="left:720px;top:%dpx;width:400px;height:46px"><code>%s</code><span>%s</span></div>'
              % (cls, 120 + i * 54, code, text))
    d.group(704, 104, 432, 396, "plan entries")
    d.boxes["rows"] = (704, 104, 432, 396)
    d.edge("plan", "r", "rows", "l", at_b=(300 - 104) / 396)
    d.box("new", 720, 560, 400, 150, "<code>Home.md.nexo-new</code>",
          "beside your untouched file;\nmerge what you want, then resolve.\nexit code 1 while conflicts remain", "warn", "conflict")
    d.box("resolve", 390, 560, 250, 150, "Resolve", "nexo vault resolve PATH FILE\nkeep yours (default) or\n--take-upstream", "", "")
    d.box("undo", 80, 560, 240, 150, "Undo", "nexo vault rollback PATH ID\nif no file changed since;\nlatest transaction first", "", "")
    d.edge("rows", "b", "new", "t", at_a=0.5)
    d.edge("new", "l", "resolve", "r")
    d.edge("resolve", "l", "undo", "r", dashed=True)
    return d


def extension():
    d = Diagram("extension", "05", "How nexo run trusts an extension", 690, "trust is explicit")
    steps = [("run", "<code>nexo run</code>", "ARGS are passed\nthrough untouched", "core", "1"),
             ("user", "User config", "first that exists:\n$NEXO_CONFIG\n$XDG_CONFIG_HOME/…\n$HOME/.config/…", "", "2"),
             ("vault", "Named vault", "its .nexo/config.toml\ndeclares extension =\n\"path/to/file.py\"", "", "3"),
             ("path", "Path checks", "regular .py file,\ninside the vault,\nno symlinks", "", "4"),
             ("main", "Call <code>main()</code>", "main(context, argv)\nimported without\nbytecode in the vault", "ok", "5")]
    for i, (k, t, s, c, tag) in enumerate(steps):
        d.box(k, 80 + i * 212, 120, 192, 170, t, s, c, tag)
    for a, b in zip(steps, steps[1:]):
        d.edge(a[0], "r", b[0], "l")
    fails = [("user", "no config, or\nno vault = …"), ("vault", "not adopted, or\nno extension"), ("path", "symlink, outside\nthe vault, no main")]
    for k, s in fails:
        x = d.boxes[k][0]
        d.box(k + "x", x, 366, 192, 120, "exit 2", s, "bad", "<u>refused</u>")
        d.edge(k, "b", k + "x", "t", "", dashed=True)
    d.box("out", 928, 366, 192, 120, "Exit code", "the extension prints\nits own output;\nnon-int return → 0", "", "result")
    d.edge("main", "b", "out", "t")
    d.box("ctx", 80, 530, 1040, 112, "<code>context.vault</code> · <code>context.settings</code> · <code>context.config_path</code>",
          "absolute vault path · the [extension] table of the user config · the config file that named the vault.\n"
          "A vault found on disk, cloned or passed as an argument is never executed. nexo run holds no vault lock.", "ext", "ExtensionContext")
    return d


def contract():
    d = Diagram("contract", "06", "Task contracts for parallel work", 560, "nexo project")
    steps = [("wt", "Worktree", "git worktree add\n../wt-parser -b parser", "", "1"),
             ("ct", "Contract", "nexo project contract\nrecords the base commit;\nyou list allowed paths", "core", "2"),
             ("work", "Work", "an agent or a person\nfollows the contract\n(nexo-task-contract skill)", "", "3"),
             ("scope", "Scope check", "nexo project scope\nexit 1 on any violation", "warn", "4"),
             ("review", "Review", "nexo project review-context\n+ nexo-review skill,\nideally another reviewer", "", "5"),
             ("merge", "Merge · record", "your normal Git merge;\nnexo project decision\nnexo project wrapup", "ok", "6")]
    pos = [(80, 120), (440, 120), (800, 120), (800, 330), (440, 330), (80, 330)]
    for (k, t, s, c, tag), (x, y) in zip(steps, pos):
        d.box(k, x, y, 320, 140, t, s, c, tag)
    d.edge("wt", "r", "ct", "l")
    d.edge("ct", "r", "work", "l")
    d.edge("work", "b", "scope", "t", at_a=0.3, at_b=0.3)
    d.edge("scope", "t", "work", "b", "fix violations", dashed=True, at_a=0.75, at_b=0.75, label_pos=(1040, 300))
    d.edge("scope", "l", "review", "r")
    d.edge("review", "l", "merge", "r")
    d.raw('<div class="el" style="left:600px;top:512px">store contracts outside the worker\'s checkout · scope covers commits, index, '
          'working tree, untracked files, git config and hooks</div>')
    return d


def protection():
    d = Diagram("protection", "07", "Layers of protection for a vault", 640, "backup and recovery")
    layers = [("Transactions", "interrupted writes: crash, power loss, Ctrl-C", "automatic · nexo vault recover", "ok", "built in"),
              ("Rollback", "an update or resolution you want to undo", "nexo vault rollback PATH ID · 10 newest updates", "ok", "built in"),
              ("Version control", "mistaken edits and deletions, history of every note", "commit the vault to Git; ignore .nexo/lock and .nexo/transactions/", "", "yours"),
              ("Off-machine backup", "disk failure, theft, ransomware", "a backup tool of your choice, optionally wrapped in an extension command", "", "yours")]
    for i, (t, against, how, c, badge) in enumerate(layers):
        y = 116 + i * 124
        d.box("l%d" % i, 80, y, 1040, 104, t,
              "<span style='color:var(--text-3)'>PROTECTS AGAINST</span>  %s\n<span style='color:var(--text-3)'>HOW</span>  %s" % (against, how),
              "core" if i == 0 else "", "layer %d" % (i + 1))
        d.raw('<div class="badge %s" style="left:auto;right:%dpx;top:%dpx;position:absolute">%s</div>'
              % ("ok" if badge == "built in" else "mine", W - 1120 + 14, y + 12, badge.upper()))
    return d


def main():
    out = HERE / "diagrams"
    out.mkdir(exist_ok=True)
    for build in (ecosystem, modules, transaction, update, extension, contract, protection):
        diagram = build()
        diagram.write(out / (diagram.name + ".html"))
        print("diagrams/%s.html" % diagram.name)


if __name__ == "__main__":
    main()
