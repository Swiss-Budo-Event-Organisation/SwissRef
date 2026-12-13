---
name: upstream-pr
description: The pull request workflow of the SwissRef repository, which works from a fork. Open pull requests against the upstream repository (Swiss-Budo-Event-Organisation/SwissRef), never the fork; hand CI to the app's Auto-fix so failures get fixed; and after the merge, sync the fork, update the local main and delete the feature branch with scripts/finish_pr.py. Use this whenever a pull request is opened, pushed, watched or cleaned up in this repository — "open a PR", "create a PR", "ship this", "is CI green", "the PR was merged", "clean up the branch", "sync my fork" — even when the user doesn't say "upstream".
---

# Pull requests against upstream

This checkout is a fork. `origin` is the contributor's fork, and `upstream` is `Swiss-Budo-Event-Organisation/SwissRef`, where review and CI happen and where `main` is merged. A pull request against the fork reaches nobody, so every pull request goes to upstream, from a branch pushed to the fork.

The workflow has three phases. Do whichever one matches where the work stands.

## 1. Open the pull request

1. Commit on a feature branch, never on `main`. Use the commit style from `CONTRIBUTING.md`: Conventional Commits, with the reason in the body.
2. Check that the branch starts from the current upstream `main`: run `git fetch upstream main` and `git merge-base --is-ancestor upstream/main HEAD`. If upstream has moved on, merge `upstream/main` into the branch first; CONTRIBUTING says to merge, not rebase.
3. Push the branch to the fork: `git push -u origin <branch>`.
4. Open the pull request against upstream, from the fork's branch:
   ```sh
   gh pr create --repo Swiss-Budo-Event-Organisation/SwissRef --base main \
     --head <fork-owner>:<branch> --title "…" --body-file <file>
   ```
   Take `<fork-owner>` from `git remote get-url origin`. Without `--repo`, `gh` may pick the fork. If a pull request against the fork already exists by mistake, close it with a comment pointing to the upstream one.
5. Write the body like the earlier upstream PRs (`gh pr list --repo Swiss-Budo-Event-Organisation/SwissRef --state merged -L 3 --json body`): what changed and why, grouped in sections, then anything a reviewer should know, then the checks that were run. Write the title as CONTRIBUTING's Workflow section says for squash merges.

## 2. Get CI through

CI is `.github/workflows/django.yml`. The Checks section of `CONTRIBUTING.md` lists what it runs and the command to run each check locally.

Don't watch CI with a loop, `sleep`, `gh pr checks --watch` or a polling agent. The app watches the pull request and wakes the session when something happens, which costs nothing while CI runs. A polling agent would spend tokens on every check, and it would lack the context to fix anything.

- **In the Claude desktop app:** the pull request is bound to the session (`mcp__ccd_pr__get_status`; bind with `mcp__ccd_pr__bind_pr` if it isn't). Then offer to turn on Auto-fix (`mcp__ccd_pr__set_monitor`, `auto_fix: true`). The user approves it. Then on each CI failure, conflict or review comment, the session is woken up with the details.
- **In a terminal session:** tell the user to type `/steward`. It watches the pull request and handles CI failures, conflicts and comments until the PR is merged or closed.

When a check fails:
1. Read the failing job's log (`gh run view <run-id> --repo Swiss-Budo-Event-Organisation/SwissRef --log-failed`).
2. Reproduce the failure locally with the check's command from CONTRIBUTING's Checks table. If Node isn't installed, run the frontend checks in the dev image from `frontend/`. The image exists only after `docker compose build app-frontend` (or a `docker compose up --build`):
   ```sh
   MSYS_NO_PATHCONV=1 docker run --rm -v "$(pwd -W):/app" -v /app/node_modules referee-frontend:V0.1-dev sh -c "npm ci --silent && npm run lint && npm run format:check && npm test && npm run build"
   ```
   Leave out `MSYS_NO_PATHCONV=1` and `-W` outside Git Bash.
3. Fix the cause, not the check, and push a new commit. Don't force-push; CONTRIBUTING's Workflow section says why. Say in one line what failed and what was changed.

Stop and ask the user, instead of retrying, if the same check fails twice for the same reason, or if the failure is outside the change (flaky infrastructure, a secret, the runner). Never merge the pull request: merging is the maintainers' decision.

## 3. After the merge

Once the pull request is merged upstream, run the cleanup from the repository root:

```sh
python .claude/skills/upstream-pr/scripts/finish_pr.py <branch> --dry-run
python .claude/skills/upstream-pr/scripts/finish_pr.py <branch>
```

Run the dry run first and show the user what it would do. The script:
1. Confirms on GitHub that the branch's upstream pull request is merged. If it isn't, it changes nothing and exits with code 2.
2. Syncs the fork's `main` with upstream (`gh repo sync`), fetches, and fast-forwards the local `main`. If another branch is checked out, it updates `main` without switching away from it.
3. Checks that the squash commit is in the local `main`, then deletes the feature branch locally and on the fork.

The branch is force-deleted (`git branch -D`) because upstream squash-merges, so git never sees it as merged. That's why the script first gets the merge confirmed by GitHub and finds the squash commit in `main`. If it stops with uncommitted changes, ask the user before stashing or committing them.
