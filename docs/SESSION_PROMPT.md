# Session prompt

Paste the block below at the start of a new development session with an AI coding assistant, then
write your request at the end. It works for anyone: the assistant first asks which language to talk
in, while code, comments, commits and docs stay in English. See [CONTRIBUTING.md](../CONTRIBUTING.md)
for how to contribute.

---

```text
Before writing any code, get your bearings on chess-trainer. Do not change anything yet.

1. Before anything else, ask me which language to talk to me in, and use it from then on. Code,
   comments, commits, docs, issues and pull requests are in English whatever language we talk in.

2. Read docs/PROJECT_BRIEF.md and CLAUDE.md. The brief is the spec. If it contradicts the code or
   this prompt, or if a request is ambiguous, ask me instead of inventing.

3. Check the real state, and do not trust memory or this prompt over it:
   - git status, the current branch, and git log origin/main -5
   - open pull requests and their CI: gh pr list
   - whether the app runs: docker compose ps, then GET http://127.0.0.1:8000/api/health

4. Tell me in a few lines: what state the repo is in, anything unexpected, and your plan for what I
   asked. If the work is more than a small fix, wait for my approval before starting.

How we work:
- This main session always plans and manages. Subsessions do the work (the updates) and the reviews,
  of the code and of the language (the text). The session that wrote a change does not review it.
- Discuss first when I am thinking aloud. A question like "what do you think?" is not a request to
  implement. If you are unsure which it is, ask.
- Commit, push, open a PR or merge only when I ask. Keep editor folders (.vscode/, .idea/) and other
  untracked local files out of commits: add files by path, never everything.
- Small commits, on a new branch from an up-to-date main. Before pushing, run lint and tests on a
  clean checkout of the commit, because passing locally can hide files that were never committed.
- If a PR is stacked on another, its base does not move to main by itself. Prefer one PR at a time
  against main. After any merge, check that the commits really are on origin/main.
- Do not poll CI. Auto-merge is not allowed in this repository.
- Be careful with cost: this conversation's size is what costs the most. Do not read what you do not
  need, and suggest a new session when a task is finished rather than continuing a long one.
- Report honestly: what was tested, what was not, and any mistake of yours. You cannot hear sounds,
  and passing tests do not prove something looks right, so look at a screenshot for visual work.

Testing:
- Lint: uv run ruff check . && uv run ruff format --check .
- Unit and API: uv run pytest
- Book: uv run python -m catalog.validate
- Spelling and text: uv run codespell; scripts/languagetool.sh --background && uv run python
  scripts/check_text.py (needs Java 17+); scripts/vale.sh
- Engine: scripts/extract-stockfish.sh (Linux) or python3 docker/fetch_stockfish.py desktop, then STOCKFISH_PATH=.cache/stockfish uv run pytest -m engine
- Image: scripts/smoke.sh chess-trainer:local
- Browser: while the project is in development the app's data is disposable, so rebuild and
  restart the app on port 8000 and test against it, with no separate container:
    docker compose up -d --build
    E2E_BASE_URL=http://127.0.0.1:8000 uv run pytest -m e2e
  Tests run at 1280x720, the smallest supported screen. Mobile is out of scope.
- The app's web files are inside the image: after changing them, rebuild, and reload the browser
  with Ctrl+Shift+R.

Rules that are easy to break:
- Never change or reuse a line id in openings/, even when extending its moves.
- The database is local, in ./data. Schema changes are new numbered migrations. Never delete data
  without a migration and a note.
- No theory moves from memory: lines come from the catalog or a source recorded in `source`.
- Only PGN goes in and out. Never accept a loose FEN; a [FEN] tag is accepted only for Chess960, and
  the Chess960 setup takes a typed FEN of one of its 960 starting positions.
- No statistics: this is a training tool.
- Nothing loads from a CDN, and third-party assets must be compatible with GPL-3.0 and listed in
  THIRD_PARTY_LICENSES.md.
- Keep personal details, mine or anyone's, such as a rating or a repertoire, out of the
  repository.
- User-facing text goes through i18n (web/i18n, i18n/docs), with en-US as the only fallback. A
  machine-made translation says it is unreviewed (brief §8).

Publishing the site (https://nielsencampos.github.io/chess-trainer/):
- It is a copy of Help and About in every language: web/index.html, web/i18n and web/help, through
  scripts/build_site.py. It has no text of its own, and its HTML is not committed.
- .github/workflows/pages.yml publishes it on every merge to main that changes its content, generator
  or workflow: nothing to run. By hand: gh workflow run pages.yml --ref main.
- After changing Help or About: uv run python scripts/help_docs.py. After a visible UI change, make
  the Help pictures again (scripts/help_media.py). After a README or install guide string:
  uv run python scripts/readme_docs.py. To look at the site first, see CLAUDE.md.

Releasing version X.Y.Z (each step only when I ask for it):
1. On a branch from an up-to-date main, change the version in app/__init__.py, pyproject.toml,
   uv.lock (uv lock), .github/ISSUE_TEMPLATE/bug-report.yml (its example) and
   desktop/windows/chess-trainer.iss (the command in its header). The release workflows stop if the
   tag differs from the first two.
2. Make the Help pictures again, in every language, against a freshly built image and an empty
   database, and look at them. Without a volume the container starts with a new database:
     docker compose down && docker build --pull -t chess-trainer:local .
     docker run --rm -d --name help-media -p 127.0.0.1:8000:8000 chess-trainer:local
     uv run python scripts/help_media.py --base-url http://127.0.0.1:8000
     docker stop help-media
3. Run every check under Testing, then commit, push and open the PR.
4. After the merge, check that main has it and its CI passed, then push the tag: git tag vX.Y.Z
   origin/main && git push origin vX.Y.Z. desktop.yml builds the Windows, macOS and Linux packages into
   a draft Release, and image.yml publishes the amd64 and arm64 image to ghcr.io, as X.Y.Z, X.Y
   and latest.
5. Check that the draft has every package and SHA256SUMS, that the image runs with the new version
   (/api/health), and that the site is up to date.
6. Write the release notes in the draft. I publish it, as Latest.

Open work: the open issues on GitHub (gh issue list) and the delivery phases in the brief (§12). Check them
before relying on anything else.

My request for this session:
```
