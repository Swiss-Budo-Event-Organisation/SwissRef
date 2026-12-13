# SwissRef

This checkout is a fork: `origin` is the contributor's fork, and `upstream` is `Swiss-Budo-Event-Organisation/SwissRef`.

- **Pull requests:** open them against `upstream` `main` (`gh pr create --repo Swiss-Budo-Event-Organisation/SwissRef --head <fork-owner>:<branch>`), never against the fork. The `upstream-pr` skill (`.claude/skills/upstream-pr/`) has the whole workflow: opening the pull request, getting CI through, and the cleanup after the merge.
- **Contributing:** `CONTRIBUTING.md` has the branch, commit and testing rules.
- **Release branches:** never push to a `release/*` branch, and never commit on one. For a fix, branch off the release branch (`fix/<short-topic>`), push the branch to the fork and open a pull request against that release branch. CI runs on pull requests against `release/**`, and a maintainer merges.
