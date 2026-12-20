#!/bin/sh
# Nexo · build and install the Nexo Navigator Obsidian plugin into a vault.
#
#   ./install.sh                     install into the vault Obsidian knows (asks which one when there are several)
#   ./install.sh --vault PATH        install into that vault
#   ./install.sh --dev               contributor setup: .venv, editable install, build and tests
#   ./install.sh --help              every option (--no-enable, --uninstall, --restore, --list-backups)
#
# Needs only Python 3.8 or newer (3.11+ for --dev); no Node.js and no npm packages. Windows: py scripts\install.py
# Guide: docs/obsidian.md
set -eu
cd "$(dirname "$0")"

need_minor=8
for arg in "$@"; do [ "$arg" = "--dev" ] && need_minor=11; done

python=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c "import sys; sys.exit(0 if sys.version_info >= (3, $need_minor) else 1)" >/dev/null 2>&1; then
    python=$candidate
    break
  fi
done

if [ -z "$python" ]; then
  echo "error: Python 3.$need_minor or newer is needed and was not found." >&2
  case "$(uname -s)" in
    Darwin) echo "  macOS: run 'xcode-select --install' (includes python3), or 'brew install python@3.13', or get it from https://www.python.org/downloads/" >&2 ;;
    Linux)  echo "  Linux: install it with your package manager, e.g. 'sudo apt install python3' or 'sudo dnf install python3'" >&2 ;;
    *)      echo "  Get it from https://www.python.org/downloads/" >&2 ;;
  esac
  echo "  Then run ./install.sh again." >&2
  exit 1
fi

exec "$python" scripts/install.py "$@"
