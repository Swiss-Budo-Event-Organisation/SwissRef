# Contributing

Thanks for helping with SwissRef.

## Before you start

- **Bugs and ideas:** open an issue in [Swiss-Budo-Event-Organisation/SwissRef](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/issues). For a bug, include the steps to reproduce it, what you expected and what happened.
- **Larger changes:** discuss them in an issue first.
- **Security problems:** don't open a public issue. Report them privately as described in [SECURITY.md](SECURITY.md).

## Setting up

Start the development stack as described in the [README](README.md#getting-started).

For backend work outside Docker, install [uv](https://docs.astral.sh/uv/), then run in `backend/`:

```sh
uv sync                     # dependencies and dev tools
uv run pre-commit install   # checks every commit
uv run manage.py test       # tests, no other services needed
```

For frontend work outside Docker, install [Node.js](https://nodejs.org) 26, then run in `frontend/`:

```sh
npm ci
npm test
VITE_API_URL=http://localhost:8000 npm run dev   # with the backend of the stack running
```

Stop the stack's `app-frontend` first, since both use port 8080.

## Workflow

1. Fork the repository, or create a branch if you have write access. Branch off an up-to-date `main` and give the branch a descriptive name.
2. Keep each pull request to one topic. Separate refactoring and formatting from changes in behaviour.
3. Open the pull request against `main`. Describe what changed and why, and how you tested it.
4. If `main` moves on while your PR is open, merge `main` into your branch.
5. Don't force-push a branch that has an open PR. Reviewers may have read the old commits. Fix things with new commits.
6. CI has to pass, and a maintainer has to approve the PR before it is merged.
7. Maintainers squash-merge: the PR becomes one commit on `main`, and the PR title becomes its subject. Write the title like a commit subject.

## Releases and hotfixes

Releases are cut from `main`. A release that needs fixes after the cut gets a `release/<major>.<minor>` branch, such as `release/1.0`, created by a maintainer.

### Changelog and release notes

Releases are made by the **Release** workflow, which an admin of the repository starts by hand from the Actions tab on `main` (nobody else, and no other branch, can run it). [semantic-release](https://semantic-release.org) (`.releaserc.json`) takes the commit subjects since the last tag and works out the version: `feat` raises the minor version, `fix`, `perf`, `refactor` and `revert` the patch version, and a breaking change (`!` or a `BREAKING CHANGE:` footer) the major version. The project follows [Semantic Versioning](https://semver.org): a breaking change is only released with a new major version, so mark one with `!` or a `BREAKING CHANGE:` footer only when it is meant to ship as such. Without such a commit, nothing is released. The _dry-run_ input only shows the next version and the notes.

`CHANGELOG.md` is written by semantic-release (`@semantic-release/release-notes-generator` and `@semantic-release/changelog` with the `conventionalcommits` preset, configured in `.releaserc.json`) from the commit subjects, so a subject should read as a changelog entry. The types are grouped as in [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/): `feat` becomes _Added_, `fix` _Fixed_, `perf` and `refactor` _Changed_ and `revert` _Removed_. Dependency updates (`chore(deps)` and `chore(deps-dev)`, the subjects Dependabot writes) become _Dependencies_, so that a release shows which updates it holds; they don't start a release by themselves. Other commits of the types `chore`, `ci`, `docs`, `test`, `build` and `style` are left out. The preset has no group for _Deprecated_ and _Security_; the generated headings are the preset's own.

The workflow then

1. adds the section of the version at the top of `CHANGELOG.md` and commits the file directly to `main` as `chore(release): <version>`,
2. tags that commit `v<version>` and creates the GitHub release with the same notes, and
3. builds the images from the tag, publishes them as `<version>` and attaches their SBOMs to the release.

The version is written nowhere in the repository: the backend's `version` in `pyproject.toml` is a placeholder, and the frontend takes it from the `SWISSREF_VERSION` build argument of the image (`dev` otherwise).

The commit to `main` is made with the token of a GitHub App (repository variable `RELEASE_APP_CLIENT_ID`, secret `RELEASE_APP_PRIVATE_KEY`), which needs write access to the contents of the repository and has to be a bypass actor of the ruleset _Protect main and release/\*_ (Settings > Rules > Rulesets).

- **Nobody pushes to a `release/*` branch directly.** Branch off the release branch, give the branch a descriptive name such as `fix/<short-topic>`, and open the pull request against the release branch instead of `main`.
- **CI** runs on every push and pull request to `main` and to `release/**`, with the same checks as in [Checks](#checks).
- **Fix `main` first**, when the bug exists there too, and then port the fix to the release branch (`git cherry-pick -x`), so that it isn't lost in the next release.

## Commit messages

Commit messages and PR titles follow [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/):

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

- **Type:** `feat` for a new feature, `fix` for a bug fix. For other changes use `build`, `chore`, `ci`, `docs`, `perf`, `refactor`, `style` or `test`.
- **Scope:** optional, the part that changed, such as `backend` or `frontend`.
- **Description:** short and in the imperative, such as `feat(backend): add export of applications`.
- **Body:** explain the reason when it isn't obvious.
- **Breaking changes:** add `!` before the colon, or a `BREAKING CHANGE:` footer that says what breaks. This raises the major version, so use it only for a change that really breaks existing setups or the API.

The tests should pass after every commit. The PR is squashed in the end, but working commits keep it easy to review and let `git bisect` find a fault within the PR.

## Guidelines

- **Tests:** every change in behaviour comes with tests, and every bug fix with a test that fails without it.
- **Formatting and linting:** the pre-commit hooks take care of the backend and the repository files. The frontend is formatted with [Prettier](https://prettier.io) (`cd frontend && npm run format`) and linted with ESLint, including accessibility rules ([jsx-a11y-x](https://github.com/es-tooling/eslint-plugin-jsx-a11y-x)). [Checks](#checks) has the commands that check both.
- **Docstrings:** backend functions and methods use [Google-style docstrings](https://google.github.io/styleguide/pyguide.html#38-comments-and-docstrings): a one-line summary, then, where it helps, a longer description and the sections `Args:`, `Returns:`, `Yields:` and `Raises:`. Describe what the code does and why, not how; leave out the types, the annotations have them. A short function can do with the summary line alone. Ruff checks the sections.

    ```python
    def delete_registrations(users: QuerySet[User]) -> int:
        """Delete registrations that were never approved, for good.

        Args:
            users: The registrations to delete.

        Returns:
            How many registrations were deleted.

        Raises:
            ValueError: If one of the users was approved.
        """
    ```

- **Design:** follow the [design guideline](frontend/DESIGN.md): tokens, status colours, components, navigation within 5 clicks, Swiss conventions. Update it together with changes to the design.
- **Accessibility:** the frontend tests run [axe](https://github.com/dequelabs/axe-core) on the main pages with `expectNoAxeViolations()` from `src/test/axe.ts`. Use it in tests of new pages. jsdom can't check colour contrast, so check new colours in both themes by hand.
- **Texts and translations:** the interface is in English, German (Swiss spelling, "du") and French ("vous"). Content entered by users stays as written.
  - **Frontend:** texts are in `frontend/src/locales/<language>/<area>.json`. Add each new text to all three languages; a test fails if one is missing.
  - **Backend:** wrap texts users see in `gettext_lazy` (or `gettext` inside functions), then update the catalogues, fill in the new entries in `backend/locale/{de,fr}/LC_MESSAGES/django.po`, compile them and commit the `.po` and `.mo` files:
    ```sh
    docker compose exec app-backend uv run --no-sync manage.py makemessages -l de -l fr --no-location --no-obsolete
    docker compose exec app-backend uv run --no-sync manage.py compilemessages --ignore=.venv
    ```
    A test fails if an entry is untranslated or fuzzy, or if a `.mo` file doesn't match its `.po` file.
- **Database changes:** commit the migrations together with the model changes. A pull request has at most one migration per app: combine them before you open it, or before you push again.
- **Queries:** the number of database queries stays the same however many items there are, so no query per row of a list. Test it by counting the queries with few and with many items.
- **Routes:** every route declared in `frontend/src/App.tsx` can be reached, and every page in `src/pages/` has one. `src/App.routes.test.tsx` checks this with the frontend tests, so run them after any change to the routes.
- **Settings:** values that differ between deployments are read from the environment. Add new ones to the matching example file (`.env.prod.example`, `backend/.env.example`).
- **Dependencies:** add them with the package manager (`uv add` or `npm install`) and commit the updated lock files. Don't edit lock files by hand. Keep upgrades separate from feature work.

## Checks

CI (`.github/workflows/django.yml`) runs these checks on every pull request. Run the ones for the parts you changed before you push.

| Check | Run locally |
|---|---|
| Pre-commit hooks: Ruff, uv lock file, file checks | `cd backend && uv run pre-commit run --all-files` |
| Backend tests with coverage, on Python 3.13, 3.14 and 3.15 (3.14 is the version of development and the images) | `cd backend && uv sync --locked && uv run coverage run manage.py test` |
| Backend tests on Postgres | `cd backend && TEST_DATABASE_URL=postgres://postgres:postgres@localhost:5432/postgres uv run manage.py test`, with a Postgres server running (the development stack's works) |
| No missing migrations | `cd backend && uv run manage.py makemigrations --check --dry-run --settings=ref_sys.settings.test` |
| Frontend lint, including the accessibility rules | `cd frontend && npm run lint` |
| Frontend formatting | `cd frontend && npm run format:check` |
| Frontend tests with coverage | `cd frontend && npm run coverage` |
| Frontend type check and build | `cd frontend && npm run build` |
| Production images, then the whole stack started and smoke-tested | `docker compose --env-file .env.prod -f docker-compose.production.yml build` (needs a `.env.prod`, see the [README](README.md#deployment)) |

With the development stack running, the backend and frontend commands also work in the containers: `docker compose exec app-backend uv run --no-sync …` and `docker compose exec app-frontend npm …`.

When you add a check to CI, add a row here in the same pull request.

`npm run typecheck` checks the frontend's types without building. Dependabot opens pull requests for updated dependencies, images and actions every week.

## Test coverage

Both parts report which code the tests run. CI shows the backend's summary on the run's page and keeps both HTML reports as artifacts of the run (`backend-coverage`, `frontend-coverage`).

| Part | Run the tests with coverage | See the report |
|---|---|---|
| Backend | `cd backend && uv run coverage run manage.py test` | `uv run coverage report` for the files with uncovered lines, `uv run coverage html` for `backend/htmlcov/index.html` |
| Frontend | `cd frontend && npm run coverage` | the summary in the terminal, the details in `frontend/coverage/index.html` |

Coverage shows what isn't tested, not that the tests are good: test the behaviour, not the lines.

### Writing tests

- **Factories:** build test data with the factories instead of creating objects by hand: `backend/ref_sys/tests/factories.py` (`make_user`, `make_superuser`, `member_of`, `grant`, `make_event`, `make_competition`, …) and `frontend/src/test/factories.ts` (`makeEvent`, `makeCompetition`, `makeLocation`). Pass only the fields the test is about. Add a factory when the same object is built in more than one file.
- **Helpers:** the frontend renders with `renderWithProviders()` from `src/test/utils.tsx`; tests of whole pages use `src/test/app.tsx`. The public forms of the backend send `guard_fields()` from `api/tests/helpers.py`.
- **One behaviour per test**, named after what it checks. Assert the result, not only the status code.
- **Time:** don't wait with `sleep()`. Mock `django.utils.timezone.now` or use `vi.useFakeTimers()`, and set dates relative to now when the test depends on it.

## License

The project is licensed under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). By contributing, you agree that your contributions are licensed under the AGPL-3.0, the same license as the project.
