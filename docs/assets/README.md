# Documentation assets

Images used by the README and the documentation. They are documentation only: nothing here is part of the `nexo-kit` package.

```
docs/assets/
├── banner/     nexo-banner.png (README header), nexo-social.png (repository social preview, 1280 × 640 at 2x)
├── brand/      nexo-mark.svg, nexo-logo-dark.png, nexo-logo-light.png
├── city/       screenshots of the Nexo City companion plugin (1600 px JPEG)
├── navigator/  screenshots of the Nexo Navigator plugin (PNG, 2x)
├── degree/     screenshot of the degree graph on the synthetic demo (scripts/degree_demo.py)
├── calendar/   screenshots of the study calendar on the synthetic demo vault
├── work/       screenshots of the project workspace on the synthetic demo (scripts/work_demo.py)
├── diagrams/   architecture and workflow diagrams (PNG)
└── src/        sources and tools to regenerate everything above
```

## Visual identity

The identity is shared with the Nexo City interface: near-black graphite surfaces, white marks, thin registration corners, uppercase letter-spaced monospace labels, and sharp corners. Accent colors are used sparingly: green for success, red for failure, amber for optional or attention.

| Token | Value | Use |
|---|---|---|
| `--win` / `--panel` / `--panel-2` | `#1c1c1c` / `#111111` / `#191919` | backgrounds and boxes |
| `--line` / `--line-2` | `#2f2f2f` / `#4a4a4a` | borders |
| `--text` / `--text-2` / `--text-3` | `#eeeeee` / `#b0b0b0` / `#8c8c8c` | text levels |
| `--ok` / `--bad` / `--amber` / `--amber-t` | `#46d160` / `#ff4433` / `#f3a530` / `#ead9a2` | status accents |
| Wordmark and titles | Inter Tight 600 | |
| Labels, code and body text in images | IBM Plex Mono 400–600 | |

The mark is nine rotated squares arranged in a diamond (`brand/nexo-mark.svg`). The full token list is in `src/brand.css`.

## Regenerating

Requirements (documentation tooling only, not Nexo dependencies):

- a Firefox-based browser for headless screenshots (`firefox`, or set `BROWSER`);
- Python 3 with Pillow for compression;
- the fonts **Inter Tight** (variable `.ttf`) and **IBM Plex Mono** Regular, Medium and SemiBold, both under the SIL Open Font License 1.1, available from the Google Fonts repository. They are not committed. Put them in one directory with these names: `InterTight.ttf`, `IBMPlexMono-Regular.ttf`, `IBMPlexMono-Medium.ttf`, `IBMPlexMono-SemiBold.ttf`.

```sh
python3 docs/assets/src/diagrams.py                       # write diagrams/*.html from the specs
NEXO_FONTS=/path/to/fonts sh docs/assets/src/render.sh    # render every page and optimize the PNGs
NEXO_FONTS=/path/to/fonts sh docs/assets/src/render.sh diagrams/update.html   # one page
```

Each HTML page declares its size and output path in `<meta name="size">` and `<meta name="output">` and is rendered at twice that size. `optimize.py` then reduces the PNGs to a 256-color palette (dithered for the banner).

When a command, an option or a workflow changes, update the matching diagram in `src/diagrams.py`; the diagrams describe the implementation and must not drift from it.

## Navigator screenshots

The `navigator/` images are captures of the built plugin (`src/nexo/data/vault-template/.obsidian/plugins/nexo-navigator/`) rendered by `obsidian-plugin/tests/preview.html`: the real `main.js` and `styles.css` on a synthetic demo vault, against a simulated Obsidian API, in a WebKit browser at 2x. They are not captures of a running Obsidian; the surrounding sidebar color and fonts are Obsidian's defaults, and the fonts are the system fallbacks most users will see. To regenerate them, serve the repository root over HTTP and capture these pages at the given viewport sizes with any browser screenshot tool, at 2x:

| Image | Page | Viewport |
|---|---|---|
| `navigator-dark.png` | `preview.html?theme=dark` | 672 × 688 |
| `navigator-light.png` | `preview.html?theme=light` | 672 × 688 |
| `navigator-widths.png` | `preview.html?theme=dark&layout=widths` | 886 × 608 |

Put the PNGs in `navigator/` and run `python3 docs/assets/src/optimize.py docs/assets`, which reduces them to a 256-color palette.

## Degree screenshot

`degree/graph.png` is a capture of the degree graph served by `nexo degree open` on the synthetic demo vault, never on a real student's data: build it with `nexo demo /tmp/nexo-demo`, run `nexo degree open --vault /tmp/nexo-demo --no-browser`, open the printed address at a 1440 × 900 viewport (1x), select *Operating Systems* and capture the page with any browser screenshot tool.

## Calendar screenshots

`calendar/month.png` and `calendar/week.png` are captures of the study calendar served by `nexo calendar open` on the synthetic demo vault, never on real data: build it with `nexo demo /tmp/nexo-demo` (dates move to the current semester), run `nexo calendar open --vault /tmp/nexo-demo --no-browser`, open the printed address at a 1440 × 900 viewport (1x), and capture the month view, the week view with one of today's study sessions selected and the *Time* view (`calendar/time.png`, 1200 × 800).

`calendar/timer.png` is `obsidian-plugin/tests/timer.html`, which draws the plugin's own timer with invented data: serve the repository root over HTTP and capture it at 1424 × 420.

## Project workspace screenshots

`work/overview.png`, `work/delivery.png`, `work/board.png`, `work/notebook.png`, `work/prompts.png` and `work/workflows.png` are captures of the project workspace served by `nexo work open` on the synthetic demo, never on real projects: build it with `PYTHONPATH=src python scripts/work_demo.py /tmp/work-demo`, run `PYTHONPATH=src python -m nexo work open --vault /tmp/work-demo/vault --no-browser`, open the printed address at a 1440 × 900 viewport (1x), open *Notes API* and capture the overview, the same view with M-1 open once the building stops moving, the board, notebook (*Ideas* selected), prompts (P-1) and workflows (W-1) views with the pointer away from the side rail. `work/course.png` and `work/lanes.png` are the requirements and the plan of *Campus Shuttle*, the invented course project of the same demo. The plan shows the names of the configured workers: point `NEXO_ORCHESTRATION_CONFIG` to an invented configuration first.

## City screenshots

The `city/` images are real captures of the Nexo City plugin running in Obsidian on a demo vault of synthetic notes. The demo-vault generator and the capture tool live with the plugin's source: the tool sets a camera position, renders the WebGL canvas at 3200 × 1600, and restores the previous view. Never capture a personal vault for public images. `src/city/banner-backdrop.jpg` is a 1600 × 500 render made the same way for the banner.

To import new captures:

```sh
python3 docs/assets/src/optimize.py docs/assets --city /path/to/png-captures
```

This resizes them to 1600 pixels wide and saves them as JPEG; no other processing is applied. Before committing, inspect every image at full size for personal names, paths, dates or note titles, and keep the full-resolution captures out of the repository.
