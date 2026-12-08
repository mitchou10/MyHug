# Contributing

Thank you for helping. This page says how a change goes from an idea to a merged pull request: how to write the issue,
the branch, the commits and the pull request, and what to run before you push. [En français](CONTRIBUTING.fr.md).

The issue and pull request templates of GitHub repeat the parts that matter, so you meet them where you write.

## The path of a change

1. **An issue** says what is wanted and why (see below). Small fixes may go straight to a pull request.
2. **A branch** from an up-to-date `main`, named `type/short-name`: `feat/preannotation-queue`, `fix/image-os-updates`,
   `docs/readme`. One branch for one change.
3. **Commits** that follow Conventional Commits (below).
4. **A pull request** against `main`, with a title that follows the same rules, and `Closes #N` in its description.
5. **The checks** run on the pull request: one check, `gate`, says whether everything passed. It is merged when it does.
   Merges are **squash merges**: the title of the pull request becomes the commit on `main`.

## Commits

Every commit, and the title of every pull request, is checked by CI:

```
type(scope): what changed, in the present tense, lower case, no full stop

A body if the why is not obvious: what was wrong, what is done instead, what is not done.
Lines of at most 100 characters.

Closes #123
```

- **Types**: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.
- **Scope** (optional, in brackets): the part that changes, such as `annotation`, `preannotation`, `models`, `datasets`,
  `sdk`, `frontend`, `worker`, `docker`, `helm`. Several parts, or the whole repository: no scope.
- **The first line** is at most 100 characters, starts with a lower case letter and has no full stop. A body and a footer
  come after an empty line, each line at most 100 characters (aim for 90).
- **`Closes #N`** goes in the body or the footer, one per issue, so that merging closes the issue.
- **A breaking change** is `feat!:` or has a `BREAKING CHANGE:` footer.
- Do not edit the `CHANGELOG.md` files or the version numbers: release-please writes them from the commits. `feat` and
  `fix` (and `perf`, `refactor`, `build`, `revert`) appear in the changelog; `docs`, `style`, `test`, `ci` and `chore` do
  not, and do not bump a version on their own.
- A commit appears in the changelog of every service whose folder it touches (`backend/`, `frontend/`, `worker/`), and
  always in the global one.

## Issues

- **The title** is written like a commit: `feat(sdk): the interface to write a preannotator and run it`. A bug is
  `fix(scope): …`. An **epic**, a piece of work cut into several issues, is `epic(scope): …` and lists them.
- **The body** has these sections, in this order, and leaves out the ones that do not apply:

  | Section | Says |
  |---|---|
  | `## What` | What is wanted, as a short list of things that will exist. Routes, tables, screens, commands: be concrete |
  | `## Why` | For an epic, or when the reason is not obvious: the problem and who has it |
  | `## Depends on` | The issues or pull requests that must come first (`#139`) |
  | `## Out of scope` or `## Not here` | What is left out on purpose, and where it will go |
  | `## Done when` | For an epic: how we know it is finished |

- Write issues, commits, pull requests and code in **English**. The product has its texts in English and in French
  (`frontend/src/i18n/locales`): a new text goes in both. The documents of the platform in `docs/` that are in French
  stay in French.
- One issue is one change that can be reviewed in one go. When it cannot, make an epic.

## Pull requests

- Title: like a commit. Description: `Closes #N`, then `## What`, `## Not here` (what the issue asked and was left out,
  with the reason) and `## Tests` (what you ran, with the numbers). The template has them.
- Keep it to one change. Say what you did **not** do.
- Do not commit secrets: keys, tokens, `.env` files (gitleaks scans every pull request).
- A change of the API or of the models of the database comes with what follows from it (below).

## Before you push

Run what CI runs, for the parts you changed.

```bash
# backend (needs the test database: docker compose -f docker-compose.test.yaml up -d --wait)
cd backend
uv run ruff format --check . && uv run ruff check . && uv run ty check app
DATABASE_URL=postgresql+asyncpg://app:app@localhost:55433/app uv run pytest

# frontend
cd frontend
pnpm exec tsc -b --force && pnpm test && pnpm build

# sdk (the README is checked too: its code blocks are formatted)
cd sdk
uv run ruff format --check . README.md && uv run ruff check . && uv run ty check myhug && uv run pytest

# worker
cd worker && uv run ruff check . && uv run pytest
```

Then, when they apply:

- **A route, a schema or an answer of the API changed.** Regenerate the three files that follow from it (CI fails for each
  one that is stale):
  ```bash
  cd backend && uv run python scripts/export_openapi.py     # openapi.json
  cd ../sdk && uv run python scripts/generate.py            # the models of the SDK
  cd ../frontend && pnpm generate:api                       # the types of the frontend
  ```
- **A table of the database changed.** Add a migration (`uv run alembic revision --autogenerate -m "…"`), read it (a check
  constraint is not seen by the autogeneration), and run `alembic upgrade head`, `alembic downgrade -1` and
  `alembic upgrade head` again.
- **A text of the app changed.** Change `en.json` and `fr.json` together.
- **A new behaviour.** A test that fails without it. For the SDK, the same test runs for the blocking and the asyncio
  client.
- **A way of working changed.** Update the page of `docs/` that talks about it, in its language.

## Where things are

The [documentation index](docs/README.md) says where each part is explained; [getting started](docs/getting-started.md)
says how to run the project.
