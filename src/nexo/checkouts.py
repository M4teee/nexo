"""What changed in a checkout, compared through a Git folder that nobody else wrote.

Git obeys the repository it reads: its configuration names programs to run (filters, monitors), and its hooks, its
attributes or the marks of its index can hide a change. So the files are compared from a Git folder made here for each
checkout, with a configuration of its own; from the repository it only takes the objects, a copy of the index, the ignore
rules and attributes, and a few settings that say how the disk stores a file. ``forged_objects`` checks the objects. What
a filter of the repository itself would undo (``nbstripout --install``) therefore counts as a change.

A submodule is one more checkout, at any depth: its paths carry its folder as a prefix.
"""

import hashlib
import os
import shutil
import tempfile
import unicodedata
from pathlib import Path

from .errors import ValidationError
from .projects import git, git_stream, resolve_commit

GIT_METADATA_NAMES = {".gitignore", ".gitattributes", ".gitmodules"}
_DIFF_OPTIONS = ("--name-only", "--no-renames", "-z", "--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty")
_DISK_SETTINGS = r"^core\.(autocrlf|eol|safecrlf|filemode|ignorecase|precomposeunicode|symlinks|sparsecheckout)$"
_OPERATIONS = ("MERGE_HEAD", "MERGE_AUTOSTASH", "CHERRY_PICK_HEAD", "REVERT_HEAD", "sequencer", "rebase-merge", "rebase-apply")
_FILE_SETTINGS = r"^core\.(excludesfile|attributesfile)$"


def fold(text):
    return unicodedata.normalize("NFC", text).casefold()


def paths(cwd, *args, env=None):
    result = git(cwd, *args, binary=True, env=env)
    if b"could not open directory" in result.stderr:
        raise ValidationError("Git could not read part of the checkout, so nothing can be said about it: {}".format(
            result.stderr.decode("utf-8", "replace").strip()))
    output = result.stdout
    return [item.decode("utf-8", "surrogateescape") for item in output.split(b"\x00") if item]


def git_folders(folder):
    """(Git folder, the one it shares with its worktrees) of the checkout whose root is ``folder``, or None. With no ``.git``
    there, or a damaged one, Git would answer for the repository around it."""
    if not os.path.lexists(folder / ".git"):
        return None
    found = [git(folder, "rev-parse", "--path-format=absolute", option, check=False).stdout.rstrip("\n")
             for option in ("--show-toplevel", "--absolute-git-dir", "--git-common-dir")]
    if not all(found) or not Path(found[0]).samefile(folder):
        return None
    return Path(found[1]).resolve(), Path(found[2]).resolve()


def folders_in_index(data, size):
    """{folder: tree id} that an index (version 2 or 3) says it has already worked out. A commit records them as they are,
    and no command of Git shows them. The format is in gitformat-index(5)."""
    at = 12
    for _ in range(int.from_bytes(data[8:12], "big")):
        name = at + 40 + size + (4 if data[at + 40 + size] & 0x40 else 2)
        at += (data.index(b"\0", name) - at) // 8 * 8 + 8
    while at < len(data) - size:
        kind, length = data[at:at + 4], int.from_bytes(data[at + 4:at + 8], "big")
        body, at = data[at + 8:at + 8 + length], at + 8 + length
        if kind == b"TREE":
            break
    else:
        return {}
    found, open_folders = {}, []  # each folder comes before the ones inside it: [path, how many are left]
    while body:
        name, _, rest = body.partition(b"\0")
        counts, _, body = rest.partition(b"\n")
        entries, inner = map(int, counts.split())
        while open_folders and not open_folders[-1][1]:
            open_folders.pop()
        path = name
        if open_folders:
            path = open_folders[-1][0] + name + b"/"
            open_folders[-1][1] -= 1
        open_folders.append([path, inner])
        if entries >= 0:
            found[path], body = body[:size].hex(), body[size:]
    return found


class Checkout:
    """One checkout: where it is, the commit to compare it with and the ones it adds, and how to ask Git about it."""

    def __init__(self, folder, prefix, git_dir, common_dir, parent):
        self.folder, self.prefix, self.git_dir, self.common_dir = folder, prefix, git_dir, common_dir
        self.base, self.tips, self.staged_tree = None, [], None
        self.missing = []  # submodules with a commit to compare that is not in this computer
        self.clean = Path(tempfile.mkdtemp(dir=parent))
        self.env = {"GIT_DIR": str(self.clean), "GIT_WORK_TREE": str(folder), "GIT_INDEX_FILE": str(self.clean / "index"),
                    "GIT_OBJECT_DIRECTORY": str(self.clean / "objects"), "GIT_COMMON_DIR": str(self.clean)}
        for name in ("objects/info", "refs", "info"):
            (self.clean / name).mkdir(parents=True)
        (self.clean / "HEAD").write_text("ref: refs/heads/none\n", encoding="ascii")
        (self.clean / "objects" / "info" / "alternates").write_bytes(os.fsencode(common_dir / "objects") + b"\n")
        for source, name in ((git_dir, "index"), (common_dir, "info/attributes"), (common_dir, "info/exclude"), (common_dir, "shallow"),
                             *((git_dir, shared.name) for shared in git_dir.glob("sharedindex.*"))):
            if (source / name).is_file():
                shutil.copyfile(source / name, self.clean / name)
        (self.clean / "config").write_text(self._config(), encoding="utf-8", errors="surrogateescape")

    def _config(self):
        lines = ["[core]", "\trepositoryformatversion = 1", "\tbare = false", "\thooksPath = " + os.devnull]
        for pattern, kind in ((_DISK_SETTINGS, ()), (_FILE_SETTINGS, ("--type=path",))):
            result = git(self.folder, "config", "--includes", *kind, "-z", "--get-regexp", pattern, check=False).stdout
            for entry in filter(None, result.split("\0")):
                key, _, value = entry.partition("\n")
                if kind:
                    value = str(self.folder / value)
                lines.append('\t{} = "{}"'.format(key.partition(".")[2], value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")))
        kind = git(self.folder, "rev-parse", "--show-object-format", check=False).stdout.strip()
        return "\n".join(lines + (["[extensions]", "\tobjectformat = sha256"] if kind == "sha256" else [])) + "\n"

    def git(self, *args, **options):
        return git(self.folder, *args, **{"env": self.env, **options})

    def paths(self, *args, **more):
        return paths(self.folder, *args, env={**self.env, **more})

    def has(self, commit):
        return self.git("cat-file", "-e", commit + "^{commit}", check=False).returncode == 0

    def entries(self, tree=None):
        """{path: (mode, object id)} of a commit or, without one, of the index (a conflict has no single object: None)."""
        found = {}
        # ls-tree: "<mode> <type> <oid>\t<path>"; ls-files -s: "<mode> <oid> <stage>\t<path>"
        for entry in self.paths("ls-tree", "-r", "-z", tree) if tree else self.paths("ls-files", "-s", "-z"):
            meta, _, path = entry.partition("\t")
            mode, second, third = meta.split()
            found[path] = (mode, third) if tree else (mode, second) if third == "0" else None
        return found

    def submodules(self, tree=None):
        return {path: entry[1] for path, entry in self.entries(tree).items() if entry and entry[0] == "160000"}

    def recorded_submodules(self):
        """{path: (commit in the base, other commits recorded later for it)}: in the commits after the base, which a merge
        brings, and in the index."""
        before = self.submodules(self.base)
        later = {name: set() for name in before}
        for tree in (*self.tips, None) if before else ():
            for name, oid in self.submodules(tree).items():
                later.get(name, set()).add(oid)
        if before:
            found = iter(self.paths("--literal-pathspecs", "log", "--format=", "--no-show-signature", "--raw", "--no-abbrev", "-m", "--no-renames",
                                    "--no-ext-diff", "-z", *self.tips, "^" + self.base, "--", *before))
            for meta, name in zip(found, found):  # ":<mode> <mode> <oid> <oid> <letter>", "<path>"
                if meta.split()[1] == "160000":
                    later.get(name, set()).add(meta.split()[3])
        return {name: (old, later[name] - {old}) for name, old in before.items()}

    # ------------------------------------------------------------ changes

    def staged(self):
        """Files whose entry in the index is not the one in the base, conflicts and files announced with ``add -N`` included."""
        before, now = self.entries(self.base), self.entries()
        return {path for path in before.keys() | now.keys() if path not in before or path not in now or before[path] != now[path]}

    def write_staged_tree(self):
        """Keep, outside the repository, the tree made of the entries of the index, without its conflicts."""
        entries = "".join("{} {}\t{}\0".format(*entry, path) for path, entry in self.entries().items() if entry)
        staged = {**self.env, "GIT_INDEX_FILE": str(self.clean / "staged")}
        git(self.folder, "update-index", "-z", "--index-info", env=staged, stdin=os.fsencode(entries))
        self.staged_tree = git(self.folder, "write-tree", "--missing-ok", env=staged).stdout.strip()

    def forged_history(self):
        """Whether the commit graph, a copy of the history that Git prefers to the commits, says something else than them."""
        store = self.common_dir / "objects"
        return any(os.path.lexists(store / "info" / name) for name in ("commit-graph", "commit-graphs")) and self.git(
            "-c", "core.commitGraph=true", "commit-graph", "verify", "--no-progress", "--object-dir", str(store), check=False).returncode != 0

    def unfinished(self):
        """The merge, rebase or similar that is half done here: the next commit would take its parents or its stash from it."""
        return [name for name in _OPERATIONS if os.path.lexists(self.git_dir / name)]

    def forged_index(self):
        """Whether the index says that some folder is not what its own entries make. The next commit would record that."""
        copy = self.clean / "folders"
        if not (self.clean / "index").is_file():
            return False
        shutil.copyfile(self.clean / "index", copy)
        for version in "42":  # Git only writes it again, whole and in the format that is read here, if the version changes
            self.git("update-index", "--no-split-index", "--index-version", version, env={**self.env, "GIT_INDEX_FILE": str(copy)})
        real = {b"": self.staged_tree}
        for entry in self.git("ls-tree", "-r", "-d", "-z", self.staged_tree, binary=True).stdout.split(b"\0")[:-1]:
            meta, _, path = entry.partition(b"\t")
            real[path + b"/"] = meta.split()[2].decode()
        return any(real.get(folder) != oid for folder, oid in folders_in_index(copy.read_bytes(), len(self.staged_tree) // 2).items())

    def edited(self):
        """Files on disk that differ from the base, comparing contents.

        The comparison starts from an index made here: the checkout's own can be written so that Git takes an edited file as
        unchanged (skip-worktree and assume-unchanged marks, or the size and times of the new file)."""
        fresh = {"GIT_INDEX_FILE": str(self.clean / "fresh")}
        self.paths("-c", "core.sparseCheckout=false", "read-tree", self.base, **fresh)
        changed = self.paths("-c", "core.sparseCheckout=false", "diff", *_DIFF_OPTIONS, self.base, "--", **fresh)
        if self.git("config", "--type=bool", "core.sparseCheckout", check=False).stdout.strip() == "true":
            # In a sparse checkout, a file that is simply not checked out is not a change.
            left_out = {entry[2:] for entry in self.paths("ls-files", "-v", "-z") if entry[:1] in "Ss"}
            changed = [path for path in changed if path not in left_out or os.path.lexists(self.folder / path)]
        return changed

    def changed(self):
        """Every path that differs from the base: in the commits, the index and the disk."""
        found = self.staged().union(self.edited())
        for tip in self.tips:
            found.update(self.paths("diff", *_DIFF_OPTIONS, self.base, tip, "--"))
        found.update(self.paths("ls-files", "--others", "--exclude-standard", "-z"))
        # An untracked .gitignore can ignore itself (and everything else); ignored
        # Git metadata files are therefore always reported.
        found.update(path for path in self.ignored() if fold(path.rsplit("/", 1)[-1]) in GIT_METADATA_NAMES)
        for name in self.submodules(self.base):
            if (self.folder / name).is_dir() and git_folders(self.folder / name) is None:  # not checked out: an empty folder
                found.update(path.relative_to(self.folder).as_posix() for path in (self.folder / name).rglob("*") if path.is_symlink() or not path.is_dir())
        return found

    def ignored(self):
        return self.paths("ls-files", "--others", "--ignored", "--exclude-standard", "-z")

    def committed(self):
        """Every path touched by a commit after the base, even if a later commit undid it: merging brings those commits in.

        A merge counts only for what it changed itself (``-c``); what it brought is in the comparison with the base."""
        return self.paths("-c", "log.showRoot=true", "log", "--format=", "--no-show-signature", "-c", *_DIFF_OPTIONS, *self.tips, "^" + self.base, "--")

    def embedded(self):
        """Commits of other repositories, in a commit or in the index, that the base did not have."""
        return set(self.submodules()).union(*map(self.submodules, self.tips)) - set(self.submodules(self.base))

    def kept_submodules(self):
        """Submodules of the base that are still one everywhere."""
        return set(self.submodules(self.base)).intersection(self.submodules(), *map(self.submodules, self.tips))

    def symlinks(self):
        """The links recorded in each commit and in the index, as one {path: target} map for each."""
        for tree in (*self.tips, None):
            yield {self.prefix + path: self.git("cat-file", "blob", entry[1], binary=True).stdout.decode("utf-8", "surrogateescape")
                   for path, entry in self.entries(tree).items() if entry and entry[0] == "120000"}

    def forged_objects(self):
        """Objects that the comparison reads and whose content is not the one their name says.

        Git finds an object by its name and seldom checks it, so writing the new version of a folder under the old name hides
        the change. Every commit before the base counts too: one with other parents would hide what a merge brings."""
        trees = [self.base, *self.tips, self.staged_tree]
        wanted = set(self.git("rev-parse", *(tree + "^{tree}" for tree in trees)).stdout.split())
        wanted.update(self.git("rev-list", self.base).stdout.split())
        wanted.update(self.git("rev-list", "--objects", "--no-object-names", *self.tips, "^" + self.base).stdout.split())
        for tree in trees:
            wanted.update(entry.split()[2] for entry in self.paths("ls-tree", "-r", "-t", "-z", tree) if entry.split()[1] != "commit")
        found, answered = [], 0
        with tempfile.TemporaryFile() as names:
            names.write("".join(oid + "\n" for oid in sorted(wanted)).encode())
            names.seek(0)
            with git_stream(self.folder, "cat-file", "--batch", stdin=names, env=self.env) as process:
                for header in iter(process.stdout.readline, b""):
                    answered += 1
                    oid, kind, *size = header.decode().split()
                    if not size:
                        continue  # missing in a partial clone: it is compared by its name alone
                    left, digest = int(size[0]), hashlib.new("sha256" if len(oid) == 64 else "sha1")
                    digest.update("{} {}\0".format(kind, left).encode())
                    while left:
                        block = process.stdout.read(min(left, 1 << 20))
                        if not block:
                            break
                        digest.update(block)
                        left -= len(block)
                    process.stdout.read(1)
                    if digest.hexdigest() != oid:
                        found.append(oid)
        if process.returncode or answered != len(wanted):
            raise ValidationError("Git could not read every object of {}: the repository is damaged. Look at `git fsck`.".format(self.folder))
        return found


def open_checkouts(info, base, scratch):
    """The checkout and its submodules, the outer ones first; their Git folders go in ``scratch``, that the caller deletes."""
    first = Checkout(info["active_root"], "", info["git_dir"], info["common_dir"], scratch)
    first.base, first.tips = base, [resolve_commit(first.folder, "HEAD")]
    pending, found = [first], []
    while pending:
        outer = pending.pop(0)
        outer.write_staged_tree()
        found.append(outer)
        for name, (old, recorded) in outer.recorded_submodules().items():
            folders = git_folders(outer.folder / name)
            if folders is None:
                if recorded or os.path.lexists(outer.folder / name / ".git"):
                    outer.missing.append(outer.prefix + name)
                continue
            inner = Checkout(outer.folder / name, outer.prefix + name + "/", *folders, scratch)
            head = git(inner.folder, "rev-parse", "--verify", "--quiet", "HEAD^{commit}", check=False).stdout.strip()
            wanted = {old, *recorded, head}
            if not head or not all(map(inner.has, wanted)):
                outer.missing.append(outer.prefix + name)
                continue
            inner.base, inner.tips = old, sorted(recorded | {head})
            pending.append(inner)
    return found


def without_explained(checkouts, found):
    """``found`` without the submodules that are still one and of which another path says which of their files changed."""
    links = {checkout.prefix + name for checkout in checkouts for name in checkout.kept_submodules()} & set(found)
    return set(found) - {link for link in links if any(path.startswith(link + "/") for path in found)}


def changed_paths(checkouts):
    return without_explained(checkouts, {checkout.prefix + path for checkout in checkouts for path in checkout.changed()})


def committed_paths(checkouts):
    return {checkout.prefix + path for checkout in checkouts for path in checkout.committed()}
