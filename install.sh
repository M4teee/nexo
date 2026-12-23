#!/bin/sh
# Nexo · canonical installer for the Nexo CLI, vault, Obsidian plugins, CSS snippet and City check.
#
#   ./install.sh --check --vault ~/Documents/Nexo   plan only: detects, checks prerequisites, writes nothing
#   ./install.sh --vault ~/Documents/Nexo           install or upgrade everything; safe to rerun
#   ./install.sh --vault PATH --adopt               manage an existing non-Nexo folder without editing notes
#   ./install.sh --dev                              contributor setup: .venv, editable install, builds and tests
#   (Windows: install.cmd takes the same options; this script also works in Git Bash)
#   ./install.sh --help                             every option (--no-cli, --no-update, --no-enable, --json, ...)
#
# Requires Python 3.11 or newer; standard library only (no Node.js or npm packages needed).
# Standard: docs/install/standard.md
set -eu

REPO_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

has_python311() {
  "$1" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >/dev/null 2>&1
}

python=""
for candidate in python3.15 python3.14 python3.13 python3.12 python3.11 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 && has_python311 "$candidate"; then
    python="$candidate"
    break
  fi
done

if [ -z "$python" ]; then
  for bindir in /opt/homebrew/bin /usr/local/bin; do
    for candidate in python3.15 python3.14 python3.13 python3.12 python3.11 python3; do
      if [ -x "$bindir/$candidate" ] && has_python311 "$bindir/$candidate"; then
        python="$bindir/$candidate"
        break 2
      fi
    done
  done
fi

if [ -z "$python" ]; then
  echo "error: Python 3.11 or newer is required and was not found." >&2
  case "$(uname -s)" in
    Darwin)
      echo "  macOS: run 'brew install python@3.13' or download Python 3.11+ from https://www.python.org/downloads/" >&2
      ;;
    Linux)
      echo "  Linux: install Python 3.11+ with your package manager, e.g. 'sudo apt install python3' or 'sudo dnf install python3'" >&2
      ;;
    MINGW*|MSYS*|CYGWIN*)
      echo "  Windows: run 'winget install Python.Python.3.13' or download it from https://www.python.org/downloads/" >&2
      ;;
    *)
      echo "  Install Python 3.11 or newer from https://www.python.org/downloads/" >&2
      ;;
  esac
  echo "  Then run ./install.sh again." >&2
  exit 1
fi

exec "$python" "$REPO_DIR/scripts/install.py" "$@"
