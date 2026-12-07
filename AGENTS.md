# Agent Guidelines

## Git
- Never run `git commit` autonomously. Always stage the changes (when requested), describe the issue and fix, suggest a commit message, and wait for explicit human confirmation before committing.
- Prefer small, focused commits that group related changes together.
- Prefix commit messages with a tag: `[feature]` (changes intended behaviour), `[minor]` (minor non-breaking change, e.g. a new default), `[bugfix]`, `[refactor]`, `[style]`, `[test]`, `[docs]` or `[chore]`.
- Pre-commit hooks (ruff, mypy, codespell, check-manifest, ...) run on commit; make sure they pass.

## Testing
- Add offline unit tests (using `tmp_path` and fake/mock sessions where appropriate) whenever fixing a bug or adding functionality.
- Tests marked `integration` (external services/lab data) and `slow` are skipped by default; pass `--run-integration` or `--runslow` to run them.
- Check that a new test fails without the fix (e.g. by reverting the source file), not only that it passes with it.
- `flz.PARAMETERS` is imported separately in `flexiznam.main`, `flexiznam.schema.datasets` and `flexiznam.camp.sync_data`; when faking the config, monkeypatch it in every module the code under test uses.
- When running checks outside a git checkout, set `SETUPTOOLS_SCM_PRETEND_VERSION_FOR_FLEXIZNAM=0.0.0`.

## Changelog
- Update `CHANGELOG.md` under `## Unreleased` (using `### Breaking changes`, `### Main changes`, `### Bugfix`, or `### Minor` as appropriate) when making changes important enough to mention to users or maintainers.
- Skip changelog entries for trivial internal refactors, typo-only edits, or temporary WIP changes.

## Development Checks
- Run `uv run ruff check`, `uv run ruff format --check`, `uv run ty check`, and `uv run pytest` before committing (note: `ty` excludes `tests/` per `pyproject.toml`).

## CI and releases
- CI and PyPI releases use the znamlab reusable workflows in `.github/workflows/`. Keep them pinned to released tags (never `@main`) rather than writing custom YAML.
- PyPI publishing uses Trusted Publishing (OIDC): never add a `PYPI_API_TOKEN` secret.

## Credentials
- Never print, log or commit Flexilims/MCMS passwords or tokens, or the password file created by `flexiznam add-password`.
