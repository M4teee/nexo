"""Cheap static checks, with the standard library only: dead imports and copied functions."""

import ast
import collections
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "nexo"

LONG = {("transaction.py", "apply_transaction"): 123,
        ("workflows.py", "transition"): 127,
        ("orchestration.py", "route"): 124,
        ("packages.py", "plan"): 120,
        ("cli_parsers.py", "_work_parser"): 110}


class CodeHealthTests(unittest.TestCase):
    def setUp(self):
        self.trees = {p.name: ast.parse(p.read_text(encoding="utf-8")) for p in sorted(SRC.glob("*.py"))}

    def test_no_unused_imports(self):
        for name, tree in self.trees.items():
            if name == "__init__.py":
                continue
            used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
            imported = {(a.asname or a.name).split(".")[0] for n in ast.walk(tree)
                        if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
            self.assertEqual(imported - used, set(), name)

    def test_no_module_level_name_is_forgotten(self):
        used = collections.Counter()
        for path in [*SRC.rglob("*.py"), *(REPO / "scripts").glob("*.py"), *(REPO / "tests").glob("*.py")]:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    used[node.id] += 1
                elif isinstance(node, ast.Attribute):
                    used[node.attr] += 1
                elif isinstance(node, (ast.ImportFrom, ast.Import)):
                    used.update(a.name for a in node.names)
        forgotten = []
        for name, tree in self.trees.items():
            for node in tree.body:
                names = [node.name] if isinstance(node, (ast.FunctionDef, ast.ClassDef)) else \
                    [t.id for t in node.targets if isinstance(t, ast.Name)] if isinstance(node, ast.Assign) else []
                forgotten += ["{}: {}".format(name, n) for n in names if not used[n] and not n.startswith("__")]
        self.assertEqual(forgotten, [])

    def test_no_function_is_copied_between_modules(self):
        bodies = collections.defaultdict(set)
        for name, tree in self.trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.end_lineno - node.lineno >= 5:
                    bodies[ast.dump(ast.Module(node.body, []))].add((name, node.name))
        copies = [sorted(places) for places in bodies.values() if len({module for module, _ in places}) > 1]
        self.assertEqual(copies, [], "move the function to a shared module (records.py, paths.py)")

    def test_layers(self):
        """Imports at the top of the modules form no cycle, and the domain rules stay free of files and commands."""
        needs = {}
        for name, tree in self.trees.items():
            found = [n for n in tree.body if isinstance(n, ast.ImportFrom) and n.level]
            needs[name[:-3]] = {m for n in found for m in ([n.module] if n.module else [a.name for a in n.names])}
        order = []
        def visit(module, path=()):
            self.assertNotIn(module, path, "import cycle: " + " -> ".join(path + (module,)))
            if module not in order:
                for other in sorted(needs.get(module, ())):
                    visit(other, path + (module,))
                order.append(module)
        for module in needs:
            visit(module)
        for module in ("degree_plan", "degree_record", "study_time", "study_load", "timetable", "scheduler", "ics", "kickoff", "lanes", "workflows"):
            self.assertFalse(needs[module] & {"vault", "transaction", "paths", "config", "projects"}, module)
            system = {a.name for n in ast.walk(self.trees[module + ".py"]) if isinstance(n, ast.Import) for a in n.names}
            self.assertFalse(system & {"os", "subprocess", "shutil", "socket"}, module)

    @unittest.skipUnless((REPO / "docs").is_dir(), "the documentation is not shipped in the sdist")
    def test_the_reference_lists_every_command_as_it_is(self):
        result = subprocess.run([sys.executable, "scripts/build_cli_reference.py", "--check"], cwd=REPO, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_long_functions_do_not_grow(self):
        """New functions stay under 100 lines; the long ones that exist may only shrink (lower the number when they do)."""
        for name, tree in self.trees.items():
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    limit = LONG.get((name, node.name), 100)
                    self.assertLessEqual(node.end_lineno - node.lineno + 1, limit, "{}: {}".format(name, node.name))


if __name__ == "__main__":
    unittest.main()
