# Branching and releases

How work gets from a new branch to the client. The reasons are in
[ADR-0007](adr/0007-branching-and-release-strategy.md).

## The branches

| Branch | What it is | Rules |
|---|---|---|
| `main` | The source of truth. The only branch the client sees and the only one Render deploys. | Pull requests only, squash-merged. Never force-pushed. |
| `development` | A disposable test bed for the current batch. | Never branch from it. Never merge it into anything. Reset to `main` after every release. |
| `migration` | The line of schema changes: model changes and migration files only. | Additive migrations only. Update it from `main` before writing a migration. Reset to `main` when everything on it has landed. |
| `feature/…`, `fix/…`, `chore/…`, `docs/…` | Normal work. | Cut from `main`. Deleted after landing, never reused. |
| `hotfix/…` | A fix for something broken on `main` that the client can see. | Cut from `main`. May skip `development`. No migrations. |

Names are `<type>/<issue>-<slug>`, without the number when there is no issue:
`feature/12-auto-publish-limit`, `fix/15-expiry-race`, `hotfix/login-500`,
`docs/local-quick-start`.

## The checks

There is no CI, so run these by hand wherever this page says "run the checks". The
Docker commands run from `backend/`.

```sh
docker compose run --rm backend alembic heads   # expect exactly one line
docker compose run --rm backend pytest
docker compose run --rm portal npm run build    # typecheck, then build
```

## Start a piece of work

```sh
git switch main && git pull
git switch -c feature/12-auto-publish-limit
```

If it needs a schema change, [add the migration](#add-a-migration) first, then merge it
in:

```sh
git merge migration
```

## Add a migration

Migrations are written on `migration` and nowhere else, so they stay in one numbered
line.

```sh
git switch migration
git merge main                 # build on what the client has
# change the models, then create the migration (backend/README.md, "New migration")
git commit -am "Add <what> to the schema"
git push
```

Only additive changes: a new table, or a new column that is nullable or has a default.
The migration can reach the client before the code that uses it, with another feature
that merged `migration` later, so the released code must run unchanged on the new schema.
A rename, a drop or a new required column takes an additive migration now and a clean-up
migration in a later release.

Only model changes and migration files go on this branch. Feature code goes on the
feature branch.

When every migration on it has landed on `main`, reset it:

```sh
git switch migration && git reset --hard main && git push --force-with-lease
```

## Test on `development`

```sh
git switch development
git merge feature/12-auto-publish-limit
git push
```

Then run it locally (`backend/README.md`) and test the batch together.

- Resolve a conflict in this merge. Don't merge `development` into the feature branch to
  get rid of it: that would carry the other features' unreleased work into `main`.
- If two branches in the batch bring the same schema line, there is nothing to do. If
  Alembic reports two heads here, a migration was written outside `migration`: move it
  there.
- The database `development` runs on is a local throwaway. Never point `development` at
  the production database.

## Land a branch on `main`

When the change has passed testing:

```sh
git switch feature/12-auto-publish-limit
git merge main        # merge, don't rebase: development already holds these commits
```

Run [the checks](#the-checks), push, and open a pull request into `main`. Squash-merge
it, with a title that says what changed: that title is the commit on `main`. Then delete
the branch:

```sh
git switch main && git pull
git branch -D feature/12-auto-publish-limit   # -D: a squash leaves it looking unmerged
git push origin --delete feature/12-auto-publish-limit
```

Follow-up work gets a new branch from `main`.

## Release

Render's auto-deploy is off, so nothing reaches the client until you deploy.

1. Land every approved branch of the batch on `main`.
2. `git switch main && git pull`, then run [the checks](#the-checks). This is the first
   time this exact combination runs, so don't skip it.
3. Tag it and push the tag. Add `-2` for a second release on the same day.

   ```sh
   git tag release-2026-12-06 && git push origin release-2026-12-06
   ```

4. Deploy the backend and the portal by hand in Render
   ([deployment-render.md](deployment-render.md), "Routine deploys").
5. Reset `development` and wipe the local database:

   ```sh
   git switch development && git reset --hard main && git push --force-with-lease
   (cd backend && docker compose --profile tunnel down -v)
   ```

6. Merge any branch that is still in progress into the fresh `development` again.

To roll back, redeploy the previous tag. The database is not rolled back; additive
migrations are what make the older code safe on the newer schema.

## Hotfix

For something broken on `main` right now that the client can see. Keep it as small as
possible. A fix that needs a migration takes the normal route.

```sh
git switch main && git pull
git switch -c hotfix/login-500
```

Fix it, run [the checks](#the-checks), open a pull request into `main` and squash-merge
it. Then check, tag and deploy as in [Release](#release), steps 2 to 4, without resetting
`development`. Before deleting the branch, put the fix into the batch under test:

```sh
git switch development && git merge hotfix/login-500 && git push
```

Branches in progress get the fix when they next merge `main`.

## A change that needs unreleased work

- **By default, wait** until the other change is on `main`, then cut from `main`.
- **If the two are one deliverable,** do them on one branch. They land and are reverted
  together.
- **Otherwise stack them:** cut the second branch from `main`, merge the first branch
  into it, and say in its pull request that it depends on the first. It must not land
  before the first. Once the first has landed, merge `main` into the second; conflicts in
  the first branch's files are the squash showing the same content twice, so take
  `main`'s version. If the first is rejected, its code has to come out of the second.

## GitHub and Render settings

Set once, by hand:

- **GitHub, `main`:** require a pull request before merging; block force-pushes and
  deletion.
- **GitHub, repository:** allow squash merging only.
- **Render, backend and portal:** auto-deploy off; branch `main`.
