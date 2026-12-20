# Chess Trainer — Project Brief

> **Status:** living document. It describes what the project is, how it is built and the order in which it gets built. Open decisions are marked ⚠️ (see §11).
> **For contributors and AI agents:** read this file before changing anything. If something here is unclear or contradicts the code, ask before inventing.

**Repository:** `chess-trainer` (public, GPL-3.0)
**Description:** Opening trainer you run on your own computer: a bot plays your repertoire, Stockfish takes over when theory ends, and every game is saved to review. Real clocks, Chess960, PGN, Chess.com and Lichess import. Multilingual. Docker or desktop app, no accounts.
**Topics:** `chess` `chess-trainer` `chess-openings` `chess960` `pgn` `stockfish` `python-chess` `fastapi` `duckdb` `docker` `claude`

---

## 1. Context

Chess Trainer is an **open-source chess trainer** you run on your own machine. It started as an opening trainer, which is still its core: you pick a color and the openings/variations you want to drill; a bot plays the book lines at random, and when theory ends (or someone leaves it) Stockfish takes over. Every game is saved, and it shows at the end where you left theory. Around that it has grown into a place to train in general: games against Stockfish with real clock presets, Chess960, starting from any saved game, and a review board for your own games, imported from PGN, Chess.com or Lichess, with an evaluation bar.

It started as a personal single-file HTML prototype. This project rebuilds it from scratch as a modular application: Python backend, plain JavaScript frontend, Stockfish and DuckDB, all in one Docker image. The prototype is **not** part of the repository; §4 and §4.1 are the full specification of the expected behavior and look.

**Scope:** a **local, single-user** app. Everyone clones it and runs `docker compose up` on their own machine. No central server, no accounts, no login. By default the app listens on `127.0.0.1` only.

**Desktop app (decided 2026-11-10):** besides Docker, the same app ships as an installable desktop program, so a player who does not know Docker can use it. `desktop/launcher.py` starts the same server on `127.0.0.1` and shows it in a native window (pywebview), packaged per system by PyInstaller with its own Stockfish. Docker stays the reference way to run it. The window opens at once with a starting message, since the first start loads the book into a new database (23 s measured on a desktop PC), then shows the app; if the server cannot start (port taken, database locked), it shows an error page naming the log file instead (`desktop.starting`, `desktop.launchError`). The desktop app keeps its database in the user's data folder (`platformdirs`), not next to the program. Minimum systems, measured on 2026-11-10 from the CI builds and stated in `HOW_TO_INSTALL*.md`: 64-bit Windows 10 or 11; macOS 11 Big Sur or newer (the highest minimum among the bundle's binaries, on both Macs); Linux with glibc 2.35 or newer, such as Ubuntu 22.04, because the Linux package is built on `ubuntu-22.04`. A newer runner raises these.

**Languages (0.7.0):** the UI, the opening names, Help, About, the README and the installation guide are in 27 languages: English (US), English (UK), Portuguese (Brazil and Portugal), Spanish (Latin America and Spain), German, French, Italian, Turkish, Polish, Dutch, Indonesian, Vietnamese, Swedish, Danish, Norwegian Bokmål, Finnish, Russian, Ukrainian, Hindi, Simplified Chinese, Japanese, Korean, and, right to left, Arabic, Persian and Hebrew. The author reviews English (US), Brazilian Portuguese and Latin American Spanish; the other 24 are machine-made and say they are unreviewed. What differs per language is data (§8).

**Target user:** club and online players (roughly 800–1800) who want to drill their repertoire and review their games, with long time controls, optionally hiding the moves on screen to write them on a paper scoresheet.

## 2. Goals

1. Implement everything described in §4 and §4.1.
2. Split it into modules: Python backend, ES-module JavaScript frontend, book in JSON files loaded into DuckDB.
3. Run with `docker compose up` from a single image containing Python, Stockfish and the frontend.
4. Store the book and games in a local DuckDB file (no browser storage for data).
5. UI, opening names and docs in many languages (§8; 27 in 0.7.0, three of them reviewed), structured so a new language is data, not code.

## 3. Stack (decided)

| Layer | Choice | Notes |
|---|---|---|
| Backend | Python 3.12+, FastAPI, Uvicorn | **Single worker** (DuckDB allows one writing process per file) |
| Rules / PGN | python-chess | Parses PGN with variations, validates moves, renders SVG for reports |
| Engine | Stockfish (official binary, **latest release**) | Driven through `chess.engine` (async) |
| Database | DuckDB (local file in `./data`) | Book and translations, book evaluations, games |
| Frontend | Plain HTML + CSS + JS, ES modules, **no build step, no Node** | Types via JSDoc. chessops and the Merida pieces are vendored, no CDN |
| Python packaging | uv (`pyproject.toml` + `uv.lock`) | |
| Container | Multi-stage Dockerfile + `docker-compose.yml` | Slim final image, non-root user, healthcheck |
| Desktop | PyInstaller (one folder) + pywebview + platformdirs | `desktop/`, dependency group `desktop`. Linux uses pywebview's Qt backend (wheels, no system packages). Fixed port 47800, because UI preferences live in `localStorage`, which belongs to an origin |
| Tests | pytest (backend), Playwright (browser flows) | |
| CI | GitHub Actions: ruff, tests, repertoire validation, text checks (codespell on code, LanguageTool and Vale on the docs and UI strings, which also run locally), image build; desktop builds on Linux, Windows and macOS (arm64 and Intel), uploaded to a draft Release on a `v*` tag; the image published to `ghcr.io/nielsencampos/chess-trainer` (amd64 and arm64) on the same tag; the GitHub Pages site, built on pull requests and published from `main` when its content, generator or workflow changes (§8); a weekly rebuild against the newest Stockfish; Dependabot weekly for uv and actions (the base image is named through an `ARG`, which Dependabot does not follow: `docker compose build --pull` updates it) | `ci.yml`, `desktop.yml`, `image.yml`, `pages.yml`, `weekly.yml`, `dependabot.yml` |

## 4. Required behavior

- The bot picks at random among the next book moves. When theory ends or someone leaves it, the engine takes over at the selected strength.
- "Bot may deviate", a setup option, off by default: the bot can leave its line on purpose, so the user trains against an opponent who leaves theory (§6, bot deviation).
- Color selection (White/Black), selected openings and **selected variations** (a collapsible multi-select per opening). Each selected variation has the same chance of being drawn.
- Theory = selected variations only. Playing a move from an unselected variation counts as a deviation.
- User deviations are recorded with the expected move(s) and shown at the end of the game.
- Clock: bullet, the presets of a DGT 3000 for blitz, rapid and classical, or no clock. Bullet: 30 s, 1, 2, with no increment. Clocks show tenths of a second below 10 s. The bot's clock runs from the user's move until its reply is shown, search included. Blitz: 5, 10, 3 + 2 s, 5 + 2 s US delay. Rapid: 25, 25 + 10 s, 25 + 10 s delay, 25 + 5 s US delay. Classical: 60, 120, 120 + 30, 120 + 60, 120 + 60 + 30, 120 + 60 + 60, 90 + 30 s, 90 + 30 + 30 s, 100 + 50 + 15 + 30 s, 115 + 5 s delay, 120 + 15 + 30 s delay, 120 + 60 + 15 + 30 s delay, 115 + 60 + 5 s US delay. A later period is added on completing move 40, then move 60; a DGT adds it when a clock reaches 0:00 instead.
- The engine never searches for longer than the bot's clock allows. Bot response time "Instant" or "Human" (human-like, based on the clock).
- "Show moves" checkbox in the right bar, shown only while a game is played, on by default and kept per browser: unchecked hides the opening name and the move list, headings included, during the game (to write moves on paper, or to play without hints), in every time control, and it can be toggled at any moment, mid-game included. Everything shows again at the end of the game. Out-of-theory warning (its own setup option), auto-play next game.
- End of game: under the move list, the result, variation, how far theory went, deviations, and copy or download the PGN. The board keeps the final position and the left column shows the menu again, with no item active: any of them leaves the game, and New Game starts the next one with the last choices.
- Green/cream board (a1 is dark), Merida SVG pieces (the only set), light and dark theme, click **and** drag to move.
- Board flips to the user's color. The board sits in a wooden frame (`--board-frame`, the same in both themes), and the coordinates are on the frame, on all four sides, in cream, with the files in capitals. Highlights: last move, selected square, legal targets (dot; ring for captures), king in check.
- Sounds recorded by the author (`web/sounds/*.wav`, GPL-3.0 like the rest of the project), played with Web Audio: start, end, move, capture, castling, check and the clock being pressed. A move plays one sound, in this order: castling, capture, check, else a plain move. The clock sounds only in a timed game, after each move's sound has finished. The bot's sounds play at 94% speed, so slightly lower. Moving through a review plays each move's sound, with no clock; opening it is silent. An on/off button and a volume control are kept per browser. There is no low-time warning, as in a real game.
- Promotion picker (Q/R/B/N) as an overlay on the board.
- Premove: while the bot thinks, one move can be queued. It plays as soon as the bot replies if it is legal, and is dropped otherwise. It promotes to a queen. Clicking elsewhere or right-clicking cancels it, and an option in the setup turns it off.
- Resign needs a second click to confirm (no browser dialogs). Resigning before the bot's reply is shown is a loss by resignation, and the reply is dropped, even a mate.
- Help, About and Scoresheet, menu items, show as pages in the board area in place of the board; the left bar keeps only the menu. Scoresheet: a printable A4 scoresheet modeled on an official one (event, site, date, round, board, time control, opening, both players with rating, FIDE or national ID and club, 120 numbered moves in four columns, result, and the signatures of both players and the arbiter). It carries the logo and says, on screen and on paper, that it is not official and is for training only. It is in the chosen language, shows scaled to the area on screen, and prints alone on one page, or saves as PDF, from the browser's print dialog.
- Help: how to use each screen, in collapsible sections, with pictures and short animations of the real app in the chosen language (`web/help/<locale>/*.webp`, made by `scripts/help_media.py` from a running app: run it again after a visible UI change). The same guide is in the repository as `docs/HELP.md` and `docs/HELP.<locale>.md` for every UI language, and the About page as `docs/ABOUT*.md`, written from the pages' strings by `scripts/help_docs.py`; a test fails while they are out of date. It opens with two notices: never use the app, or any engine, during a game against another person; and the evaluation here is a quick hint, so a real analysis belongs on Chess.com, Lichess or another tool, from the exported PGN. A "How to train" section gives the author's advice: losing is part of it, each time control has a job, start with the opponent's moves, train as in a tournament (physical board and clock, the printed scoresheet, and why: they make you memorize, think before each move and calculate, up to playing in your head), and analyze before looking at the evaluation.
- About: a page after Help with the author, how the project started, and, in chronological order, the people, books and platforms behind it, with links that open in a new tab (Wikipedia articles in the chosen language when one exists, else in English; each link has a `data-wiki-<lang>` title per Wikipedia that has the article), and other legends in alphabetical order, each with a line about them. A Thanks section credits the open work the app is built on: Niklas Fiekas (python-chess, chessops and Lichess's openings catalog), Stockfish, Lichess, Armando Hernandez Marroquin (the Merida pieces) and Badrap (@badrap/result). It also says why train here: the study stays private on your own computer, and it costs nothing. Proper names and links are not translated. It has text and links only, no pictures or logos, so no third-party asset ships with it.
- Help and About are also online, in every language, on the project's site (§8), which has nothing else.

### 4.1 Visual specification

Smallest supported screen: HD (1280x720). Layout: a 380 px sidebar on the left that scrolls on its own (logo with the language picker beside it and the notation picker right below that, menu: New Game, Saved Games, Openings, Import Game(s), Scoresheet, Help and About, the screen chosen in it, and versions), the board in the middle as the largest square that fits the window, and a 350 px bar on the right with the "Show moves" checkbox (during a game), the opening name, the move list, and under it the end-of-game card, resign, theme and sound. With "Show moves" unchecked, the opening name and the move list are hidden with their headings until the end of the game. Both bars can be resized, between 350 and 700 px while leaving room for the board, by dragging or with the arrow keys (double-click restores the width), and hidden and shown again with a button that stays visible. The logo is a quarter of the width of the left bar, and the board grows into the free space. These choices are kept per browser. Bot name and clock above the board, user name and clock below, status chips under the board ("Your move", "In theory", "Left theory at move N" after a deviation, "Line ended at move N" when the drawn line simply ended, "Check").

Design tokens (CSS custom properties), taken from the logo: the dark theme uses the Merida ink `#1f1a17` with cream text and green fills, and the light theme is its opposite, near-neutral warm grays with ink text; both keep the board green for buttons and other accents:

| Token | Light | Dark |
|---|---|---|
| `--bg` | `#ecebe8` | `#1f1a17` |
| `--surface` / `--surface-2` | `#fbfaf9` / `#f3f2ef` | `#2a2420` / `#332c27` |
| `--ink` / `--muted` | `#1f1a17` / `#5f5a55` | `#eeeed2` / `#b3ae98` |
| `--line` | `#d6d3ce` | `#463d35` |
| `--accent` / `--accent-soft` | `#5e7d45` / `#e2dfda` | `#8fae6b` / `#3a4130` |
| `--fill` / `--on-fill` / `--fill-line` (active tab, primary button, selected option, running clock) | `#5e7d45` / `#fbfaf9` / `#5e7d45` | `#8fae6b` / `#1f1a17` / `#8fae6b` |
| `--warn` / `--bad` | `#a8641c` / `#b03c2c` | `#e0a35c` / `#e9806f` |
| board light / dark | `#eeeed2` / `#769656` | same |
| last move / selected | `rgba(246,246,105,.55)` / `.8` | same |

- Logo and favicon: one icon, `web/logo.svg` (and `web/logo.png` for the touch icon), four board squares with C and T on the light diagonal and a pen and a clock on the dark one. It is drawn by hand in the Merida style, on its 50-unit grid and filling the square like a piece: C and T as black pieces (ink `#1f1a17`, white detail lines) on a small stepped base, a fountain pen and a stopwatch as white pieces with a soft shade. It shows as the favicon, and at a quarter of the width of the left bar, at its top.
- Fonts (Google Fonts through Fontsource, vendored): Familjen Grotesk (UI), JetBrains Mono (clocks, move list, numbers), in the `latin`, `latin-ext` and `vietnamese` subsets, and JetBrains Mono also in `cyrillic`. Familjen Grotesk has no Cyrillic, so Commissioner (`cyrillic` subset, 400/600/700), next in the UI font stack, draws it (#34): its x-height and width are the closest to Familjen Grotesk, and Latin letters in a Cyrillic line still come from Familjen Grotesk. Neither font has Devanagari, so Noto Sans Devanagari (`devanagari` subset, 400/600/700) follows them in both the UI and the mono stacks (#35); Hindi keeps Western digits, which, like the Latin letters of a Hindi line, come from Familjen Grotesk and JetBrains Mono. Noto Sans Arabic (`arabic` subset, which has the Persian letters too) and Noto Sans Hebrew (`hebrew` subset), 400/600/700, follow it in both stacks for Arabic, Persian and Hebrew (#37), which keep Western digits as well. Each `@font-face` has its subset's `unicode-range`, so a page loads a subset only when its text needs it; the registry's `scripts` (§8) name the subsets a language needs, and a test checks that their ranges cover every letter of its UI file. A script Familjen Grotesk lacks gets a vendored font of its own under the SIL Open Font License in the same way, never a system font, so it looks the same on Linux, Windows and macOS; only a script whose fonts are too large to ship (CJK, tens of MB) uses a system-font chain. Chinese (`zh-CN`), Japanese (`ja`) and Korean (`ko`) do (#36): `tokens.css` gives each `:lang()` a `--font-cjk` chain, the macOS, Windows and Linux fonts in that order (among others, PingFang SC, Microsoft YaHei, Noto Sans CJK SC; Hiragino Sans, Yu Gothic UI, Meiryo, Noto Sans CJK JP; Apple SD Gothic Neo, Malgun Gothic, Noto Sans CJK KR; the full chains are in `tokens.css`), after the vendored fonts in both stacks, so Latin letters and digits in a CJK line still come from Familjen Grotesk and JetBrains Mono. Han characters are drawn differently in each language, so the chain follows the page's `lang`, which `i18n.js` sets.
- Theme follows `prefers-color-scheme`, with a manual override.
- Clock takes the fill colors on the side to move and red under 20 s or 10% of the starting time, whichever is less.
- Move list in scoresheet style: numbered rows, white and black columns, out-of-theory moves in `--warn`, the user's deviation in bold `--bad`. The header holds the notation quick switch, a sample move in the notation in use (§8).

## 5. Architecture

```
chess-trainer/
├── app/
│   ├── main.py            # FastAPI: mounts the API and serves web/
│   ├── api/               # routes.py: every /api route (repertoires, games, import, lines, locales, evaluate, health…)
│   ├── book/              # opening files → DuckDB sync, book read from the database
│   ├── game/              # variation draw, theory tracking, bot pace, final report, imports, review, store
│   ├── engine/            # Stockfish process, strength levels
│   ├── db/                # DuckDB connection, versioned SQL migrations
│   └── locales.py         # the locale registry (§8)
├── openings/              # the book: one JSON per opening family (§6)
├── evals/                 # book.json: Stockfish's evaluation of every book position (§6)
├── catalog/               # pinned Lichess catalog, reference only: seed and validation (§6)
├── i18n/                  # locale registry, glossaries, sources of opening names, doc strings (§8), not served
├── data/                  # chess-trainer.duckdb, bind-mounted, not versioned (§7)
├── desktop/               # launcher, PyInstaller spec, installers and icons (§1)
├── docker/                # fetch_stockfish.py, for the image and the desktop build (§9)
├── scripts/               # text checks, smoke tests, Help pictures, generated docs and site
├── site/                  # the GitHub Pages site's frame and language picker (§8), not in the image
├── web/
│   ├── index.html
│   ├── css/
│   ├── js/                # board.js, clock.js, game.js, api.js, i18n.js, setup.js…
│   ├── i18n/              # en-US.json, pt-BR.json, es-419.json and the other languages
│   ├── help/              # Help pictures per locale, from scripts/help_media.py
│   ├── fonts/             # vendored fonts (§4.1)
│   ├── sounds/            # the author's recorded sounds (§4)
│   └── pieces/            # Merida SVG pieces (license in THIRD_PARTY_LICENSES.md)
├── docs/                  # this brief, HELP*.md and ABOUT*.md (generated), SESSION_PROMPT.md (a prompt for AI assistants)
├── tests/                 # pytest + Playwright
├── .github/               # CI workflows, Dependabot, issue templates
├── .claude/               # project skills: ponytail, ponytail-audit, ponytail-review (§10)
├── CLAUDE.md
├── Dockerfile
├── docker-compose.yml
├── LICENSE                # GPL-3.0
├── THIRD_PARTY_LICENSES.md
├── README*.md            # one per UI language, generated from i18n/docs (§8)
└── HOW_TO_INSTALL*.md    # the desktop app's install guide, one per UI language (§8)
```

**Responsibilities**
- **Browser:** board, move input, clock, screens. Validates moves locally with chessops for instant feedback.
- **Server:** source of truth for the repertoire, variation draw, bot moves (book or Stockfish), game recording.
- Everything ships in the container: FastAPI serves `web/`, so JS, CSS and pieces come from the image. Nothing loads from a CDN; the app works without internet, except for importing games from a site (§7), which the user starts.

## 6. The book: our JSON files in git, DuckDB as the working store

**Decision (2026-11-07):** every opening of the Lichess catalog is available to drill, in our own format. Any line can be drilled with either color: the color is chosen in the setup, not stored with the line.

"Source → serving layer":
- **Source (versioned in git):** `openings/<group>/<family>.json`, 122 families in four groups: `kings-pawn`, `queens-pawn`, `flank` and `others`. Less common families of the first three sit in an `others/` folder. The tree on screen is group > opening > subgroup > line, the same as the folders and files. They are ours: lines can be edited, extended or removed through PRs.
- **Working store (DuckDB):** on startup the backend loads these files into tables (§7). The app reads the book only from the database.
- **User lines (next step):** openings imported from the UI (paste PGN, Lichess study) go through the same validation into the database with `source = 'user'`, and can be exported to JSON. A sync never touches them.
- Loading is idempotent: only changed files are reloaded (file hash). A failed load changes nothing.

File format:

```json
{
  "id": "caro-kann-defense",
  "names": { "en-US": "Caro-Kann Defense", "pt-BR": "Defesa Caro-Kann", "es-419": "Defensa Caro-Kann" },
  "order": 3,
  "variants": [
    {
      "names": { "en-US": "Advance Variation", "pt-BR": "Variante do Avanço", "es-419": "Variante del Avance" },
      "lines": [
        {
          "id": "line-3f2a9c10b7d4e681",
          "names": { "en-US": "Advance Variation, Short Variation" },
          "eco": "B12",
          "opening": "Caro-Kann Defense: Advance Variation, Short Variation",
          "moves": ["e4", "c6", "d4", "d5", "e5", "Bf5", "Nf3"],
          "source": "lichess-org/chess-openings@3ba6b20 (CC0-1.0)"
        }
      ]
    }
  ],
  "lines": []
}
```

- `id` (family) must match the file name. `names.en-US` is required and is the fallback; other locales are optional.
- `id` (line) is stored and **never changes**, even if the moves are extended, because saved games and their PGN (`VariantId`) refer to it. A line that disappears becomes `active = false` and is never deleted.
- `eco` and `opening` are optional. `opening` is the exact catalog name of the line's final position and is validated against the catalog. A line we extended or imported drops it, or it fails validation.
- `order` places a family within its group, from a curated list of well-known openings, not from measured popularity. `null` puts it under "Others".
- `variants` are subgroups. `lines` directly in the family are its loose lines, shown under "Others".
- Names in `pt-BR` and `es-419` were generated by rules and a glossary and have not been reviewed by a chess player. A name that could not be translated safely is left out and falls back to `en-US`. `catalog/validate.py` reports the coverage per locale.
- Family names were checked on 2026-11-09 against the pt and es Wikipedia articles and their Wikidata labels, ignoring case (we keep title case): where an article exists its name is used, with three choices made by the user (Abertura Ruy López/Apertura Española, Sistema London, Abertura Viena). Families without an article were translated by rule, so every family now has both names. Wikipedia has almost no articles for subgroups and lines. On the same day every subgroup and line name still missing in pt-BR or es was filled by rule, segment by segment ("Classical Variation" → "Variação Clássica"/"Variante Clásica", proper names kept), and English words the first pass had left ("Variação Symmetrical") were translated, so every name now exists in all three languages. These rule names are unreviewed.
- On 2026-11-15 (#29) `catalog.names` recorded where every pt-BR and es name came from (`i18n/names/`): Wikipedia where it gives the same name, the glossary's name rules, and `machine = true` for the names of the 2026-11-09 pass that neither reproduces (about two thirds), with a note saying so. English words that pass had left in about 200 names per language (Positional, Penguin, Fried Liver, Warsaw…) were translated, places in the form that language's Wikipedia uses. Where Wikipedia names a family for the same opening differently, the author took its name (Abertura Larsen, Abertura Sokolsky, Defesa Petroff, Defesa Berlinense…) and kept the name in the book where the article is broader; each kept one has a note. In Brazilian Portuguese, variation is "Variante" in the names too, as in the UI and the glossary.
- In #32 the locale codes `en` and `es` became `en-US` and `es-419`, in the `names` of every `openings/` file too; no name changed.
- From #32 on, the names of each new locale are filled by `catalog.names` alone and are machine-made where neither Wikipedia nor the glossary gives them; none is reviewed. English (UK) takes the English Wikipedia's titles ("Alekhine's Defence", "Caro–Kann Defence"), "{name} Defence" by rule, and the rest as in `en` with British spelling. Spanish (Spain) follows es-419 where Wikipedia is the same (its opening names are the same in Spain), with its own glossary and `translate` list; its machine names were translated from the es-419 ones. Portuguese (Portugal) does the same from pt-BR, in Portugal's words and spelling (Moscovo, Polaca, Jugoslava, Sistema Londres), with its own glossary: Brazil's slang for a blunder is not used. German has no reviewed locale to follow: its names come from the German Wikipedia, the glossary's hyphenated rules, and machine translation segment by segment, with proper names in the German Wikipedia's spelling (Aljechin, Tschigorin), which the glossary's `translate` list sends to machine translation. French works the same way, with the French Wikipedia's spelling (Tchigorine, Kortchnoï) and French sentence case within each segment ("Défense sicilienne, Variante Najdorf"); a Wikidata label, or what follows a family's name in a title, always starts with a capital. Italian works the same way, with the Italian Wikipedia's spelling (Alechin, Čigorin).
- `moves` is a flat list of SAN moves. There are no side variations: an alternative is another line, so each one has the same chance in the draw.

**Lichess catalog** (`lichess-org/chess-openings`, CC0), pinned in `catalog/`, is **reference only**. The bot does not play from it. It is used to:
1. Seed `openings/` once (done on 2026-11-07; the seed script was removed in #59, and `catalog/generate_openings.py` keeps only the line id rule and the JSON layout of the opening files).
2. Validate `eco` and `opening`, matching by position (EPD), because catalog names repeat and lines transpose (`catalog/validate.py`).
3. Name any position: during and after the game, show the name of the last named position reached, even outside the selected lines.

A newer catalog does not enter by itself: comparing it with `openings/` and accepting the differences through a PR is still to be built.

**Known limit:** the catalog lists named positions, not repertoire replies, so seeded lines are often short, can end on either side's move and include offbeat gambits. Nothing is selected by default; the user picks what to drill, with search by name, ECO or moves.

**Selection and draw**
- A book is a set of positions (EPD) with their moves, so transpositions are recognized.
- At game start one selected variation is drawn with equal chance, and the bot follows it.
- If the user plays a move from another selected variation, the bot redraws among the selected variations containing that position.
- When the drawn variation ends, theory ends and the engine takes over, even if another selected variation continues (decided 2026-11-16, #59): the next move is out of theory and is not a deviation, and an engine move never counts as theory, even one that a selected variation plays, so the bot does not go back to the book.
- Until then, theory is the union of the selected variations. A user move outside it, when that union has a move for the position, is a deviation. Once out of theory a game does not return to it, except through a take-back.

**Bot deviation** (decided 2026-11-10): the bot can leave its line on purpose.
- Setup: a "Bot may deviate" checkbox, off by default. Checked, it shows two choices: *from move* 3, 4, 5, 6 or 7 (default 3) and *chance per move* 20, 30, 40, 50, 60 or 70% (default 30%). All three are kept per browser, like the other setup choices. It does nothing for Chess960 or "From position", which have no book.
- The die: on each bot move from the chosen move number on (3. as White, 3... as Black), while the game is in theory and the drawn line still has a move for the bot, the bot rolls the chosen chance. On a hit it deviates instead of playing the book move. At most one bot deviation per game; after it the game is out of theory and the engine plays at the selected level, as when a line ends. A take-back that undoes the deviation undoes it completely, and the die rolls again.
- The move: first, a move that some active line of the whole book plays in that position and that no selected line plays there, drawn with equal chance (a known sideline). If the book has none, the engine's best move among the moves no selected line plays there, accepted only if it is not worse than the position's best move by more than `bot_deviation.max_loss_cp` in `app/engine/levels.toml` (100 cp). Both are short searches at full strength (0.2 s each at most, within the bot's clock). A move that transposes into a selected line is never a deviation. If no move qualifies, the bot plays its book move and the die rolls again on its next move.
- A bot deviation is never a user deviation: it does not count against the user. It shows as a "Bot deviated at move N" chip, the same move icon as the user's deviation, a line on the end-of-game card in the same form as the user's deviation, and a PGN comment `Bot deviation: line expected <SAN>`. It is saved with the move in `moves_json`, so a resumed game keeps it.

**Evaluation bar:** while moving through a saved game or a book line, and on the final position of a game just played, a bar to the left of the board shows Stockfish's evaluation at full strength (1 s per position, kept in memory, never saved), from White's side, with the number or the mate in moves. A position whose PGN move carries `[%eval]` (Lichess's analysis) shows that value at once instead. It never shows during a game. The browser sends the position on screen; this is the only FEN the server takes outside a PGN, and it never comes from the user.

**Book evaluations:** every position of the book is evaluated once, deep (depth 32), by `uv run python -m app.book.evaluate_book`. The result is `evals/book.json`, keyed by EPD, so transpositions share an entry and the line files in `openings/` stay untouched; it records the engine version and depth, and a new run only redoes what is missing or shallower. The app loads it into DuckDB at start and the bar answers book positions from it at once; any other position is evaluated live.

**Move icons:** the move list never colors the text. A book move and the move that left the book carry an icon. Icons for brilliant, great, best, excellent, good, inaccuracy, mistake, miss and blunder are drawn and ready for the move review, which is not built yet. All icons are the app's own drawings.

**Take back:** with premoves off, a button next to Resign undoes the user's last move, for a misclick. It works only until the bot's reply is shown, so with the Instant pace there is practically no time for it. The clocks, theory and deviations go back to before the move, and the saved game and its PGN show nothing of it. A game the user's move ended stays ended.

Loading **fails loudly** on an illegal move or an empty book: the app does not start.

## 7. Database (DuckDB)

Local file `data/chess-trainer.duckdb`, bind-mounted (`./data`) so it is visible on the host and easy to back up. Numbered SQL migrations (`app/db/migrations/001_init.sql`…), applied on startup.

Repertoire tables:
- `catalog_loads` — content_hash, source_commit, loaded_at
- `repertoires` — repertoire_id (family), source (`repo` for `openings/`, `user`), file_path, file_hash, loaded_at, group_key, sort_order
- `variants` — variant_id (the line id), repertoire_id, eco, opening (catalog name), pgn, moves_san (list), final_epd, source, active, subgroup_json
- `names` — entity_type (`repertoire`/`variant`/`catalog`), entity_id, locale, name. Translations live here.
- `book_moves` — repertoire_id, variant_id, epd_before, ply, uci, san. The book tree, flattened for fast lookup.
- `openings_catalog` — eco, name (en), pgn, epd (final position), source_commit
- `book_evals` — epd, cp, mate, best, depth, loaded from `evals/book.json`; `book_eval_loads` — content_hash, engine, positions, loaded_at

Game table:
- `games` — one row per game, rewritten on every move: game_id (UTC timestamp to the microsecond plus a random part, such as `20261107131159012345-agjrbaghrbag-rkajgrjabgaa`), status (`active`/`finished`), started_at, ended_at, user_color, time_control, level, pace, variant_ids, current_variant_id, result, termination, in_theory, theory_until_ply, moves_json, deviations_json, bot_deviation_json (migration 006), user_clock_ms, bot_clock_ms, ui_json, pgn, eco, opening, app_version, engine_name, source (`app` or imported), white, black, content_hash (to find duplicates).

Migrations are tracked in `schema_migrations`. UI preferences are not in the database: they are kept per browser (`localStorage`).

**Decision (2026-11-07):** this is a training tool, so it keeps no statistics. Games are saved to continue them and to export them.

**Resuming:** opening the page always continues an unfinished game, after a reload, a closed tab, a restarted container or a powered-off computer. Clocks stop while the app is closed and continue from the values of the last saved move. Resigning is how a game is given up. A premove is not saved. A game whose lines left the book, or whose saved game was deleted, goes on without theory. The exception is a game that has a null move, because it was started from a game that versions up to 1.0.2 imported: the board cannot show such a game, so opening the page ends it as abandoned, and it stays in Saved Games.

**PGN:** the Seven Tag Roster plus `ECO`, `Opening`, `TimeControl`, `Termination` and `VariantId`, with `[%clk]` on each move and deviations as comments. It can be copied or downloaded at the end of a game. The "Saved games" tab lists finished games with filters, and exports the selected ones into one PGN file, oldest first. It also deletes the selected ones for good, after a second click as for Resign; an active game cannot be deleted, only resigned.

**Menu:** seven buttons in the sidebar, hidden during a game: New Game, Saved Games, Openings and Import Game(s), then the pages Scoresheet, Help and About (§4). New Game chooses how the game starts: Opening, Saved game or Chess960. Choosing the lines to train is part of New Game. Openings works like Saved Games: it searches the book's lines, opens one on the board to go through its moves, and exports the ticked ones as PGN. Nothing is played there, and what is ticked there has nothing to do with training.

**Starting from a saved game:** pick a finished game and a move. "Train the line" makes it a one-line book, so the bot plays its moves, yours are checked and Stockfish takes over at the end. "From position" starts the board at that move against Stockfish. A move after which the game is over, such as a mate, cannot be chosen. A repetition on the way to the position does not end the new game, though its positions still count towards a later one. Chess960 games cannot be played from yet, nor can games with no moves, or with a null move (`--`) that versions up to 1.0.2 imported.

**Chess960:** one of the ways to start in New Game. Instead of choosing openings, a die picks one of the 960 starting positions and the board shows it; the user can roll again or paste the FEN of a starting position. This is the only place a FEN is typed, and it accepts nothing but those 960 positions. There is no book, so Stockfish plays from the first move and no move is marked as in or out of theory. To castle, click the king and then a square between it and the rook, or the rook itself; the rook is needed because a castling may have no free square between them, or only squares that are normal king moves. The game is saved with `[FEN]` and `[Variant "Chess960"]`.

**Review:** saved games and book lines open on a read-only board, moved with buttons at the top of the right bar, above the opening name, the arrow, Home and End keys, or by clicking a move. The review shows what the PGN says, and computes nothing: the site's classification as the move icon (Chess.com's `[%c_effect]` type, else the NAG: `$3` brilliant, `$1` great, `$6` inaccuracy, `$2` mistake, `$9` miss as Chess.com uses it, `$4` blunder), position symbols (`$15` ⩱ and the like), the clocks above and below the board (`[%clk]`), the time each move took (Chess.com's `[%timestamp]`, else from the clocks and a simple increment), comments without their `[%...]` commands, and the side variations as rows under the move they branch from. A variation move can be clicked and stepped through; a new game starts only from a main-line move. A saved game can start a new game from the move on screen. Chess960 games can be reviewed, but a new game cannot start from them yet.

**Importing games:** a menu item of its own takes pasted text or a `.pgn` file with one or more games. A file is read as UTF-8, with or without a byte order mark, as UTF-16 when it starts with that encoding's mark, or as Windows-1252 when its bytes are not valid UTF-8, as older chess programs write it. A bad game is listed with its reason and never stops the others. A null move (`--`) in the main line is an invalid move; in a side variation it is kept. At most 5000 games are read from one text or file (`MAX_GAMES`), and the summary says when there were more. Duplicates (same players, date and moves) are skipped, except that a duplicate of an imported game replaces the saved PGN when it carries more analysis (NAGs, evaluations, text comments, variations; clocks do not count), such as a game first fetched from a site and then downloaded from its analysis page. A game played here is never replaced. Side variations and comments are kept for the review; only the main line is ever played from. Only PGN is accepted: never a loose FEN, and a `[FEN]` tag only for Chess960. Imported games keep the PGN's result, since the app does not know which side was the user.

**Importing from a site:** the same menu item fetches a player's public games from Chess.com or Lichess by username, for this month or the last 3, 6 or 12 months, and passes them through the same import. It is the only feature that needs internet, and the request is made only when the user asks. Only standard and Chess960 games are asked for; at most the newest 1000 games of the period are kept, and the summary says when the period had more. Lichess games come with clocks, its server analysis when the game had one (`[%eval]`, inaccuracy/mistake/blunder comments and the better line as a variation) and the opening. Chess.com's public API has clocks but no per-move evaluations. Nothing is sent to the sites but the username and the period; no token is used, and exporting to the sites is not planned.

Rules:
- One connection per process, one cursor per request. Uvicorn runs with `--workers 1`.
- Backup procedure documented in the README.

## 8. Internationalization

- UI strings in `web/i18n/{locale}.json` with stable keys (`setup.play`, `end.deviation`…).
- A string with a `{count}` that needs plurals has one key per plural form of the language (`saved.count.one`, `saved.count.other`, and `few`/`many` where the language has them, as `Intl.PluralRules` names them).
- Opening and variation names come from the `names` table (loaded from the `names` of each `openings/` file, §6), falling back to `en-US`.
- The name of a position (the Lichess catalog's, in English: during a game, on the end-of-game card, in reviews and saved games) is shown in the chosen language. Every catalog name is the `opening` of a book line and reads as its family's name, a separator and the line's name, so the browser rebuilds it from their translations. An untranslated line keeps its English name after the translated family; a name that does not split that way stays in English. PGN `Opening` tags stay in English.
- Default locale `en-US`, switchable with a language picker beside the logo, at the top of the left bar, and kept per browser, like the other UI preferences. Switching redraws the page in place, mid-game included; a key a language lacks falls back to English. The picker lists every file in `web/i18n`, each named by its own `locale.name` key.
- Move notation: PGN export and import, stored moves and `openings/*.json` are **always English SAN**, in every language (the PGN standard; Chess.com and Lichess use it). What the screen shows follows the player's choice (#53): figurines (the default, the same in every language), English letters (international, PGN) or the UI language's letters (Cf3 in Portuguese, Sf3 in German), with a "Notation:" picker right below the language picker, kept per browser. A quick switch in the move list's header cycles through the three and changes the same preference; like a language switch, it redraws everything in place, mid-game included. Every move on screen follows it: the move list in a game and in review (variations included), the end-of-game card and the moves of the book lines in New Game and Openings. Plain text that cannot hold a picture (the options of a select) shows English letters for figurines. Hovering a move, or focusing it with the keyboard, shows it in the other two notations. Only the piece letter changes: squares, `x`, `+`, `#`, `=` and `O-O` stay, and the board coordinates stay `A`–`H` / `1`–`8`. Figurines are the white Merida pieces at text size, for both sides and in both themes, never the Unicode chess glyphs (Windows and macOS draw them as emoji); each carries the English letter as transparent text, so copying a move gives SAN. A move is isolated from the surrounding text, for RTL layouts. Castling takes the UI font, since the mono font's letter O reads as a zero. Search by moves accepts English and local letters, with or without a space after the move number. The piece letters of each language are the `[[pieces]]` rows of its glossary, copied into the `notation.pieces` key of its UI file (a test keeps them equal); a language without them shows English letters.
- Adding a language = one UI file in `web/i18n`, its entry in the locale registry, its glossary, its doc strings in `i18n/docs` (and its `.vale.ini` section), and that locale in the `names` of the `openings/` files with their sources, no code changes. UI files exist for 27 locales, in the registry's order: `en-US`, `en-GB`, `pt-BR`, `es-419`, `es-ES`, `pt-PT`, `de`, `fr`, `it`, `tr`, `pl`, `nl`, `id`, `vi`, `sv`, `da`, `nb`, `fi`, `ru`, `uk`, `hi`, `zh-CN`, `ja`, `ko`, `ar`, `fa` and `he`. `en-US`, `pt-BR` and `es-419` are reviewed (pt-BR and es-419 on 2026-11-09, again in #29 and #59); the other 24, added in #32 to #37 and #56, are machine-made and unreviewed (`reviewed = false` in the registry). Help and About are translated in every language. A variant of English (`en-GB`) holds only the strings that differ from `en-US` (British spelling); every other language has every key. Every code carries its region where the language has more than one: `en-US` English (US) and `en-GB` English (UK), `es-419` Español (Latinoamérica) (419 is the UN code for Latin America and the Caribbean) and `es-ES` Español (España), `pt-BR` and `pt-PT`. `es-419` is Latin American Spanish on purpose, in vocabulary ("computadora") and form of address ("tú"). Until #32 the codes were `en` and `es`: migration 007 renames them in the database, and the browser replaces a saved `en` or `es` with the new code.
- The fallback is always `en-US` (English, US), for every language, with no chain between languages (`pt-PT` does not fall back to `pt-BR`). It is fixed in the code, not a registry field.

**Docs in every language** (decided 2026-11-16, #58). The README and the installation guide of the desktop app exist in every UI language: `README.md` and `HOW_TO_INSTALL.md` in English (US), `README.{locale}.md` and `HOW_TO_INSTALL.{locale}.md` for the others, written by `scripts/readme_docs.py` from one template per doc (`i18n/docs/README.md`, `i18n/docs/HOW_TO_INSTALL.md`: tables, commands, file names and links, the same in every language) and per-language strings (`i18n/docs/{locale}.json`, outside `web/`, so the browser never loads them). Like the UI, a key a language lacks shows the `en-US` text, and `en-GB` holds only what differs. A test fails while a file is out of date, a language lacks its strings or a key, a relative link or anchor is broken, or a bold or italic does not close. Each doc starts with the list of the other languages, each named in its own language, in the registry's order. `docs/HELP*.md` and `docs/ABOUT*.md` come from the Help and About screens the same way (`scripts/help_docs.py`), and the Help pictures are per locale (`web/help/{locale}/`).

**Site** (2026-12-15). <https://nielsencampos.github.io/chess-trainer/> is a copy of the Help and About pages in every UI language, with no text of its own. `scripts/build_site.py` writes it with the standard library only: the markup is `#help-page` and `#about-page` of `web/index.html`, filled with the strings of `web/i18n` and the pictures of `web/help`, under the app's `tokens.css`, `base.css`, `pages.css`, fonts and logo; `site/` holds only the header, the language picker and the root page. Each language has a folder with Help (`/<locale>/`) and About (`/<locale>/about.html`), with its `lang` and `dir` from the registry and the translation and bug notices of the app. The root opens the browser's language, else another variant of it (the registry's first: `es-MX` opens `es-419`), else `en-US`; without JavaScript it lists the languages. The theme follows the system, with no manual override. Every address is relative, so it works under `/chess-trainer/`; nothing loads from a CDN. The generated HTML is not committed: `.github/workflows/pages.yml` builds it on pull requests that change what it is made of, and publishes it on the same changes to `main`, or by hand (`workflow_dispatch`). So the site follows `main`, not the latest release. Tests build the whole site and check every page, link and picture, and the browser tests check the root and the picker.

**Translation notice.** Every language invites corrections, in its own words, on the Help and About screens and at the top of its README, install guide, Help and About docs, reviewed languages included (`notice.corrections`); a language with `reviewed = false` says instead that it is machine-made and unreviewed (`notice.unreviewed`). Both end with `notice.unreviewed.link`, a link to the Translation fix issue form with the language prefilled (`?template=translation-fix.yml&language=<code>`). Below it, `notice.bug` and `notice.bug.link` point to the Bug report issue form (`?template=bug-report.yml`), and the README has a section that does the same. The text checks follow the registry for the docs as for the UI: LanguageTool by each file's language code, where the registry has one, and Vale by the `.vale.ini` section of the file name.

**Locale registry** (`i18n/locales.toml`, outside `web/`, so it is not served, but it ships with the app). One table per locale, `[locales.<code>]`, with what differs per language as parameters:
- `direction`: `ltr` or `rtl`. `/api/locales` returns it as each locale's `dir`, with `reviewed`. `i18n.js` sets it as `<html dir>` with the `lang`, so the logical CSS mirrors the page (menu bar on the right, sidebar handles and arrows from the side they sit on). Arabic (`ar`), Persian (`fa`) and Hebrew (`he`) are right to left (#37). Chess artifacts and playback controls stay LTR: the board with its coordinates and evaluation bar, the clocks, the printed scoresheet and the review's first, previous, next and last buttons, like a media player's and the arrow keys, never mirror (`dir="ltr"`), while flip, play from here and close mirror with the rest; moves, move numbers with their move ("12. Nf3", `1.e4` in a string) and book lines are isolated left to right. Every language keeps Western digits (0-9) and the Gregorian calendar, dates included (`-u-ca-gregory-nu-latn`; Persian would show the Persian calendar otherwise, decided 2026-11-16, #59).
- `scripts`: the scripts its text needs, for the fonts: `latin`, `latin-ext`, `vietnamese`, `cyrillic`, `devanagari`, `cjk`, `arabic`, `hebrew`.
- `languagetool`: its LanguageTool code for `scripts/check_text.py`. Left out, the language is skipped, not failed.
- `vale`: the Vale styles for its UI strings in `scripts/vale.sh`, such as `["ChessTrainer", "PtBR", "UI"]`. Left out, the language is skipped.
- `wikipedia`: the language code of its Wikipedia, for the opening names (`pt` for pt.wikipedia.org). Left out, the code's first part in lowercase (`pt-BR` → `pt`, `es-419` → `es`).
- `wikipedia_variant`: the variant its Wikipedia shows titles in, for a Wikipedia that writes its language in more than one way: `zh-cn` for `zh-CN`, since the Chinese Wikipedia's titles mix Traditional and Simplified Chinese. `catalog.names` then asks that Wikipedia for each article's title in the variant (cached with the lookups), links the article at the variant's path (`zh.wikipedia.org/zh-cn/…`) and takes no label of the bare language, which may be in another variant. Left out, titles are taken as they are.
- `reviewed`: true when the author reviews it (`en-US`, `pt-BR`, `es-419`); false for a machine-translated language.

A test fails when a `web/i18n` file has no entry, or an entry has no file. The app does not start with a bad registry.

**Glossary** (`i18n/glossary/{locale}.toml`): one `[[terms]]` row per chess term the UI uses (check, checkmate, castling, piece names, opening, variation, gambit, defense, accepted, declined and so on), with `term` (the English term), `translation`, and either `source` (the Wikipedia or Wikidata page it came from) or `machine = true` when no page has it, plus an optional `note` for a choice that was made and an optional `avoid`, the words the UI must not use for that term (an older translation, a synonym). Every glossary has the same terms as `en-US.toml`. A `[[pieces]]` row per piece gives the language's piece letter for the move notation: `piece` (the English SAN letter: K, Q, R, B, N, P), `letter` (it may have more than one character, like Russian Кр) and `source` or `machine = true`, all six or none. A glossary may also have a top-level `translate` list: single English words of the opening names that its language translates ("Exchange", "Vienna", "Dragon"), so a name rule never keeps them as proper names and the names that have one go to machine translation. A language that writes proper names in its own script sets the top-level `keep_names = false` (Russian and Ukrainian: "Najdorf" is "Найдорф"; Hindi: "नायडॉर्फ़"): its rules then build only names made of exact terms, and every name with a proper name goes to machine translation, which writes the name in that script. The UI strings and the rule-built opening names of a language use its glossary terms. `scripts/vale_glossary.py` turns each glossary's `avoid` words into a Vale style, `Glossary{Name}` (`GlossaryPtBR`), which the locale's `vale` styles and its docs section in `.vale.ini` list, so `scripts/vale.sh` fails when an avoided word comes back; a test fails while the styles are out of date.

```toml
[[terms]]
term = "check"
translation = "xeque"
source = "https://pt.wikipedia.org/wiki/Xeque"

[[terms]]
term = "move"
translation = "lance"
source = "https://pt.wikipedia.org/wiki/Glossário_de_enxadrismo#Lance"
note = "The author's choice (reviewed), not \"jogada\" or \"movimento\"."
avoid = ["jogada", "jogadas", "movimento", "movimentos"]
```

**Sources of opening names** (`i18n/names/{locale}.toml`): the names stay in the `names` of the `openings/` files (§6); this file records where each one of that locale came from. Families are keyed by id, subgroups by family id and English name, lines by line id. Each entry has the `name` it was recorded for and exactly one origin: `source` (a Wikipedia or Wikidata page), `rule = true` (built from the glossary, segment by segment, §6) or `machine = true`, plus an optional `note`, and an optional `rejected`: a page that names the item wrongly (a vandalized Wikidata label, an unrelated article), added by hand with a `note`, which `catalog.names` then never takes a name from (#37). A test fails when a locale with this file has a name without an entry, an entry whose name changed, or an entry for something the book does not have. `catalog/validate.py` reports, per locale, how many names are sourced, rule-built, machine-translated or not recorded yet.

```toml
[families.caro-kann-defense]
name = "Defesa Caro-Kann"
source = "https://pt.wikipedia.org/wiki/Defesa_Caro-Kann"

[subgroups.caro-kann-defense."Advance Variation"]
name = "Variante do Avanço"
rule = true

[lines.line-3f2a9c10b7d4e681]
name = "Variante do Avanço, Variante Curta"
machine = true
```

**Filling a locale's names** (`uv run python -m catalog.names <locale>`, `catalog/names.py`). Every wave of languages runs the same tool. For each family, subgroup and line, in that order:
1. *Wikipedia or Wikidata.* The English name is looked up on the English Wikipedia ("Caro-Kann Defense"; "Caro-Kann Defense, Advance Variation" for a subgroup or line), following redirects; a redirect to a section or to the family's own article, and a disambiguation page, count as no article, and so does a broader article: one that several families reach, or a family's article reached by a subgroup or line, names only the opening it is titled for ("Borg Defense" → King's Pawn Game is no article for the Borg Defense; spelling, dashes, a possessive and case aside). The item's article in the locale's Wikipedia gives the name, without a "(…)" ending, or else its Wikidata label, unless that label only copies the English name (a Dutch label "Torre Attack" is no name; English locales aside); a subgroup or line drops the family's localized name before it. A name that matches the book's or the rule's ignoring case keeps their title case. A reviewed locale with the same Wikipedia (`es-419` for `es-ES`, `pt-BR` for `pt-PT`) is followed: where its author kept another name than Wikipedia's, the article gives no name, and where they match, the name takes its title case. The page is recorded as `source`.
2. *The glossary*, segment by segment: the name is split at its commas, and every segment must be a glossary term or match a term with a `{name}` placeholder (`term = "{name} Variation"`, `translation = "Variante {name}"`), where `{name}` is a proper name kept as it is (`{name-}` keeps it with its words joined by hyphens, for compounds: `translation = "{name-}-Angriff"` gives "Max-Lange-Angriff"): capitalized words, none of them a glossary term, in the glossary's `translate` list or a label ending in a colon ("Accepted:"). Recorded as `rule = true`. The run lists the texts it kept as proper names, to catch English words the glossary lacks ("Symmetrical").
3. *Machine translation.* What is left goes to `i18n/machine/{locale}.toml`, one entry per name with its `en` and an empty `name`. Once filled in, the next run moves each into `openings/` with `machine = true` and removes it from the file.

A name with a `source`, and any name of a reviewed locale, is never replaced without `--overwrite`: the run only records an origin that gives exactly that name (Wikipedia ignoring case, or the glossary), and lists the names where Wikipedia differs (`DIFFERS`), for the author to decide. `en-US` is refused: it is the source of every name. Lookups are cached for every language at once in `i18n/wikipedia.json`, versioned, so a rerun needs no internet and gives the same result; `--offline` fails instead of looking up what the cache lacks.

Search in New Game and Openings matches a family, subgroup or line by its name as shown and by its English name. PGN `Opening` tags stay in English; the localized names are display only.

## 9. Engine

- **Always the latest Stockfish.** The Dockerfile resolves the newest official release (GitHub `official-stockfish/Stockfish`, `releases/latest`) at build time and downloads the right binary for the architecture (amd64, arm64). Since `sf_19` the official binaries are *universal*: they detect the CPU at run time, so there is no flavor to pick.
- The desktop build takes the official release for its own system with `docker/fetch_stockfish.py desktop` (Linux x86-64 or arm64, Windows x86-64, and the universal macOS binary), with the same digest check and `VERSION` file.
- A build arg `STOCKFISH_VERSION` defaults to `latest` and can be set to a specific tag to reproduce an old build or work around a bad release. Only `sf_19` or newer is accepted (older releases have no universal binary and no Linux arm64 build); anything older fails the build with a clear message.
- The resolved version is recorded: `/api/health` and a `VERSION` file in the image are the authority, shown in the UI footer, and stored per game (`games.engine_name`). The image label holds the version that was requested, because a `LABEL` is fixed before the download runs; it names a real version only when a tag is passed explicitly (as CI does).
- Updating = rebuilding the image (`docker compose build --pull`). A scheduled CI job (weekly) rebuilds and runs the tests against the newest release, so a breaking Stockfish change is caught early.
- Five levels mapped to `Skill Level`, `UCI_LimitStrength`/`UCI_Elo` and depth/movetime, configurable in `app/engine/levels.toml`. Each shows a nominal rating beside its name: Warm-up (800-), Club (1320), Strong (1900), Master (2600), Max (3500+). The ratings are on Stockfish's `UCI_Elo` scale, chosen on 2026-11-10 and not measured; they are not Chess.com or Lichess ratings. `UCI_Elo` has a floor of 1320, so Warm-up limits the search instead.
- One long-lived Stockfish process behind a queue: one search at a time.
- The "Human" response time is decided by the backend, based on the clock.

## 10. Claude Code: CLAUDE.md and project skills

- `CLAUDE.md` — overview, how to run, how to test, conventions (code and identifiers in English; user-facing text through i18n), never change a line id (`VariantId`), link to this brief.
- Skills in `.claude/skills/`, from `DietrichGebert/ponytail` at `96608e0` (MIT, in `THIRD_PARTY_LICENSES.md`), copied as they are; to update, copy the newer files and change the commit here:
  - **ponytail** — the smallest change that fully solves the task; levels `lite`, `full`, `ultra`.
  - **ponytail-review** — reviews a change (a diff, a branch, a PR): correct, safe, tested, lean.
  - **ponytail-audit** — audits the whole repository and ranks what to fix. It changes nothing.
- Skills planned, none written yet:
  - **add-opening** — takes a PGN or Lichess study, writes it in the format of §6, validates, runs tests and opens a PR.
  - **review-catalog** — checks a new catalog commit against `openings/`: what changed and what to accept.
  - **release** — bumps version, changelog, tag and Docker image.
  - **db-migration** — creates the next numbered migration with a test.

## 11. Decisions

**Closed**
- Local, open-source, single-user app, no login. Listens on `127.0.0.1` by default.
- Book: `openings/*.json` in git as source, seeded from the Lichess catalog, DuckDB as working store, translated names in a table. Any line plays with either color.
- No statistics: the goal is training.
- Built from scratch; the HTML prototype is not in the repository.
- English SAN for PGN and stored data always; the screen follows the player's notation (§8, #53).
- **License: GPL-3.0.** Compatible with Stockfish and the Merida pieces. `THIRD_PARTY_LICENSES.md` lists Stockfish, chessops, @badrap/result, the openings catalog, the fonts and the Merida pieces. Lichess's Maestro (CC BY-NC-SA) and Alpha (non-commercial) sets are excluded because of their non-commercial terms.
- Stockfish: always the latest official release, resolved at build time (§9), with an override for a specific version.
- Stockfish runs only on the server side: in the container, or bundled with the desktop app. No Stockfish WASM in the browser; the app does not run without the backend.
- Openings catalog: import all of `lichess-org/chess-openings` as reference; `openings/` starts with all of its lines.

**Future sources for user lines** (reviewed case by case)
- Lichess studies exported as PGN.
- Other sites (e.g. chessme.io): check their terms before copying lines into this public repository.

**Open ⚠️**
1. Lichess opening explorer **live** (the bot plays what people at your rating actually play; needs internet) or **reference only** when building PGNs (app stays fully offline)? Default until decided: reference only. Note: the explorer API now requires authentication (HTTP 401 without a token, checked 2026-11-07), so a live mode would need a per-user token.

## 12. Delivery phases

1. **Foundation** (done): repo layout, Docker, FastAPI serving the frontend (built from §4/§4.1), the book in `openings/*.json` loaded into DuckDB, validation tests, the real Stockfish with provisional levels. *Done when: every item in §4 works in the browser at HD (1280x720) and larger.*
2. **Data** (done): opening name on screen, recording of games, moves and deviations. UI preferences stay per browser.
3. **Engine on the server** (done): native Stockfish. The levels in `app/engine/levels.toml` stay uncalibrated (see 1.0.0 below).
4. **Languages** (done): en, pt-BR and es with a language picker; then 0.7.0 (epic #26, done 2026-11-16): 27 languages, the locale registry, glossaries and recorded name sources, right-to-left layout, move notation per language, and the README and install guide in every language.
5. **Desktop app** (proof of concept on Linux done; CI builds for Linux, Windows and macOS, the draft Release on a tag and `HOW_TO_INSTALL*.md` written, in every UI language since #58): signing later: the project has no paid Apple Developer account, so macOS blocks the app the first time, and the installation guide shows how to open it.
6. **1.0.0** (done 2026-12-12; scope decided 2026-11-10): recorded sounds, provided by the author, in place of the generated ones (done 2026-11-15), a Bug report issue form linked from Help, About and the README, and the macOS signing limit stated in the README. Not planned, and kept as they are: starting a new game from a saved Chess960 game, measuring the bot levels, and a chess player's review of the pt-BR and es-419 opening names.
7. **Backlog:** opening-only drill mode, PDF report with diagrams. Take-back and sounds are built.

## 13. Working rules

1. One phase at a time. At the end of each: what changed, how to test it, what was left for later.
2. Every book move is validated by tests, never by memory.
3. Never change or reuse a line id (`VariantId`), and never delete database data without a migration and a note.
4. Test in a browser at 1280x720 before calling something done, and state what was tested.
5. If anything in this brief is ambiguous or conflicting, ask before inventing.
