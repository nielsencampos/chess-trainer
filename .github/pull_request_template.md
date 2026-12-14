## What changed

What this pull request does and why. Link the issue it closes (`Fixes #n`) or belongs to.

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Opening book (`openings/`)
- [ ] Translation
- [ ] Documentation
- [ ] Refactor
- [ ] Other (please describe):

## How to test

1.
2.
3.

## Checklist

- [ ] Read the parts of `docs/PROJECT_BRIEF.md` this change touches
- [ ] `uv run ruff check . && uv run ruff format --check .`
- [ ] `uv run pytest` (and `-m engine` / `-m e2e` when the engine or the browser flows change)
- [ ] `uv run python -m catalog.validate` (when `openings/` or `catalog/` change)
- [ ] `uv run codespell`
- [ ] LanguageTool and Vale (`scripts/check_text.py`, `scripts/vale.sh`) when docs or UI strings change
- [ ] New UI text goes through `web/i18n/{locale}.json` in every language of `i18n/locales.toml`
- [ ] Generated docs (`README*.md`, `HOW_TO_INSTALL*.md`, `docs/HELP*.md`, `docs/ABOUT*.md`) rebuilt by their scripts, not edited by hand
- [ ] UI tested in a browser at 1280x720 (say what was tested below)
- [ ] No line `id` in `openings/` changed or reused; new lines record their `source`
- [ ] Schema changes are a new numbered migration in `app/db/migrations/`
- [ ] Desktop build checked (`scripts/desktop_smoke.py`) when `desktop/` or what it bundles changes
- [ ] New third-party assets are GPL-3.0 compatible and listed in `THIRD_PARTY_LICENSES.md`

Leave a box unticked when it does not apply, and say why below if it is not obvious.

## Notes

What was tested and what was not, decisions, and anything left for later.
