#!/usr/bin/env bash
# Prepare step of the release (called by @semantic-release/exec, after the
# changelog is written): commits CHANGELOG.md to the branch through the GitHub
# API instead of `git push`. GitHub signs commits that a GitHub App creates
# through the API, so the release commit shows as Verified, which a commit made
# by git in the runner never does. The commit is made with the token of the
# release app, a bypass actor of the ruleset of main.
#
# The local checkout is then moved to the new commit, so that semantic-release
# tags it (and not the commit before it) and pushes only the tag.
#
# Usage: bash commit-changelog.sh <version>
# Environment: GITHUB_TOKEN (token of the release app), GITHUB_REPOSITORY,
# BRANCH (default: main).
set -euo pipefail

version="${1:?usage: commit-changelog.sh <version>}"
branch="${BRANCH:-main}"
export GH_TOKEN="${GITHUB_TOKEN:?GITHUB_TOKEN is not set}"

head_oid=$(git rev-parse HEAD)

# The request goes in as JSON on stdin: the changelog is too long for an argument.
oid=$(
  jq -n \
    --arg repo "${GITHUB_REPOSITORY}" \
    --arg branch "${branch}" \
    --arg head "${head_oid}" \
    --arg headline "chore(release): ${version} [skip ci]" \
    --rawfile contents CHANGELOG.md \
    '{
      query: "mutation($input: CreateCommitOnBranchInput!) { createCommitOnBranch(input: $input) { commit { oid } } }",
      variables: { input: {
        branch: { repositoryNameWithOwner: $repo, branchName: $branch },
        expectedHeadOid: $head,
        message: { headline: $headline },
        fileChanges: { additions: [ { path: "CHANGELOG.md", contents: ($contents | @base64) } ] }
      } }
    }' |
    gh api graphql --input - --jq '.data.createCommitOnBranch.commit.oid'
)

echo "Committed CHANGELOG.md as ${oid} (signed by GitHub)"
git fetch --quiet origin "${branch}"
git reset --hard "${oid}"
