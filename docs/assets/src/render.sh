#!/bin/sh
# Render the documentation graphics (banner, cover, logos, diagrams) from the HTML sources in this directory.
#
#   NEXO_FONTS=/path/to/fonts sh docs/assets/src/render.sh [PAGE.html ...]
#
# NEXO_FONTS must contain InterTight.ttf, IBMPlexMono-Regular.ttf, IBMPlexMono-Medium.ttf and IBMPlexMono-SemiBold.ttf
# (both families are SIL Open Font License; see README.md). BROWSER may point to any Firefox-based browser binary;
# its headless --screenshot mode renders each page at 2x. Every page declares its size and output path in
# <meta name="size"> and <meta name="output">. Outputs are optimized with optimize.py.
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
ASSETS="$(dirname "$SRC")"
: "${NEXO_FONTS:?Set NEXO_FONTS to a directory with the Inter Tight and IBM Plex Mono .ttf files}"
if [ -z "${BROWSER:-}" ]; then
  for b in /Applications/Firefox.app/Contents/MacOS/firefox /Applications/Zen.app/Contents/MacOS/zen "$(command -v firefox || true)"; do
    [ -x "$b" ] && BROWSER="$b" && break
  done
fi
[ -n "${BROWSER:-}" ] || { echo "No Firefox-based browser found; set BROWSER." >&2; exit 2; }

BUILD="$(mktemp -d)"; PROFILE="$(mktemp -d)"
trap 'rm -rf "$BUILD" "$PROFILE"' EXIT
cp -R "$SRC"/. "$BUILD"/
ln -s "$NEXO_FONTS" "$BUILD/fonts"

if [ "$#" -eq 0 ]; then set -- $(cd "$BUILD" && ls *.html diagrams/*.html 2>/dev/null); fi
for page in "$@"; do
  meta() { sed -n "s/.*<meta name=\"$1\" content=\"\([^\"]*\)\".*/\1/p" "$BUILD/$page" | head -1; }
  size="$(meta size)"; out="$(meta output)"
  [ -n "$size" ] && [ -n "$out" ] || { echo "skip $page (no size/output meta)"; continue; }
  w="${size%x*}"; h="${size#*x}"
  "$BROWSER" --headless --profile "$PROFILE" --screenshot "$ASSETS/$out" --window-size="$((w * 2)),$((h * 2))" \
    "file://$BUILD/$page" >/dev/null 2>&1
  echo "$page -> $out ($((w * 2))x$((h * 2)))"
done
python3 "$SRC/optimize.py" "$ASSETS"
