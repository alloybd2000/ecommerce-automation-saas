## Branching

Follow `docs/branching.md` for every branch, merge and release; the reasons are in `docs/adr/0007-branching-and-release-strategy.md`.

- Cut every branch from `main`, named `feature/`, `fix/`, `hotfix/`, `chore/` or `docs/` + `<issue>-<slug>`.
- Never commit or push to `main` directly: it takes squash-merged pull requests only.
- Never branch from `development` or merge it into another branch.
- Write schema changes on the `migration` branch only, additive only, and merge it into the feature branch.
- Update a branch by merging `main` into it, not by rebasing.

## Agent skills

### Issue tracker

Issues live as local markdown files under `.scratch/<feature>/` until the GitHub repo is set up after the first sprint. See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the default triage labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one root `CONTEXT.md` plus `docs/adr/`. See `docs/agents/domain.md`.
