# dab_orders_demo

A Databricks Asset Bundle (DAB) demo with one notebook and one job, deployed to two
targets across two Azure Databricks workspaces. The job runs `src/nb-test.ipynb`,
which prints "Hello World".

The point of the demo is the development cycle, not the code: how a developer works
on a feature branch, how changes are promoted from dev to prod, and how bundle state
decides what gets created, updated, or deleted.

## Environment

- Azure Databricks, two workspaces: dev and prod.
- Developers use VS Code, the Databricks extension, and the Databricks CLI, signed in
  with their own OAuth profile.
- Two service principals drive automation from GitHub Actions: `sp-dev` (dev workspace)
  and `sp-prod` (prod workspace).

## Targets

| Target | Workspace | Mode | Root path | Deployed by |
|---|---|---|---|---|
| `dev` | dev | production | `/Workspace/Shared/.bundle/dab_orders_demo/dev` | GitHub Actions as `sp-dev`, on merge to `dev` |
| `prod` | prod | production | `/Workspace/Shared/.bundle/dab_orders_demo/prod` | GitHub Actions as `sp-prod`, on merge to `main`, after approval |

Both targets use `mode: production`, so names are not prefixed and schedules are live.

## What the bundle manages

| Object | File | Notes |
|---|---|---|
| Job `job-test` (key `job_test`) | `resources/job-test.yml` | Config copied from the job first created in the dev UI |
| Notebook `nb-test.ipynb` | `src/nb-test.ipynb` | Prints "Hello World" |

## Branching and promotion

```
feature/<name>  →  PR  →  dev  →  PR (+ approval)  →  main
  Git folder          dev workspace          prod workspace
```

- `feature/<name>`: each developer's Git folder, pointing to the feature branch they work on.
- `dev`: merged code is deployed to the dev workspace by `sp-dev`.
- `main`: merged code is deployed to prod by `sp-prod`, behind a GitHub Environment approval gate.

Promotion is always dev first, then prod. Nothing reaches prod without passing through
dev and the approval gate. Actions handles every deploy after a merge.

## Development flow (UI-first)

1. In your Repos folder, create a Git folder pointing to `feature/<name>`.
2. Write `src/nb-test.ipynb` in the Git folder, test it, then commit and push.
3. Open a PR from `feature/<name>` to `dev`. CI validates and deploys the notebook to
   `/Workspace/Shared/.bundle/dab_orders_demo/dev/files/src`. Merge.
4. In the dev workspace UI, create `job-test` pointing at the deployed notebook.
   Run it until it succeeds.
5. Copy the YAML config of `job-test` into `resources/job-test.yml`. Change
   `notebook_path` to the relative path `../src/nb-test.ipynb`.
6. Commit `resources/job-test.yml`, push, and open a PR from `feature/<name>` to `dev`.
   Merge. CI deploys dev and creates a new `job-test` owned by `sp-dev`.
7. Two `job-test` jobs now exist in dev: the one you created in the UI (owner: you) and
   the one CI created (owner: `sp-dev`). Before deleting anything, turn off the schedule
   on the UI job so the two don't run in parallel. Verify that the `sp-dev` job runs
   successfully against the shared notebook path, then delete the job you own.
8. Confirm the notebook and job work correctly on dev.
9. Open a PR from `dev` to `main`. Merge, then approve the `prod` environment. CI deploys
   prod, which creates `job-test` there with `sp-prod` as the run identity.

## Changing the job

Edits go through the UI first, then back into code. Example: adding a task.

1. Add the task to `job-test` in the dev UI, then edit and test the job.
2. Copy the new YAML config and paste it into `resources/job-test.yml` in the Git folder.
3. Check that `notebook_path` is still `../src/nb-test.ipynb`. Change it if needed.
4. Commit, then open a PR from `feature/<name>` to `dev`, then from `dev` to `main`.
   Review the changes in each PR.
5. Because the resource key `job_test` is unchanged, this updates the existing job in
   dev and prod. It does not delete and recreate it.

**Warnings**

- **Notebooks:** never edit the deployed copy under `/Workspace/Shared/.bundle/`. Edit
  `src/nb-test.ipynb` in the Git folder and deploy. Changes to the deployed copy are
  overwritten on the next deploy.
- **Jobs:** you can edit `job-test` in the dev UI to test changes, but copy the final
  config back to `resources/job-test.yml` and commit it. Otherwise the next deploy
  overwrites the UI change.

## CI/CD (GitHub Actions)

Deploys run as service principals, authenticated with `DATABRICKS_CLIENT_ID` and
`DATABRICKS_CLIENT_SECRET`. The target's `host` in `databricks.yml` decides which
workspace each deploy touches.

- **On PR:** `bundle validate` only, with no deploy. Branch protection blocks the merge
  if it fails.
- **On merge to `dev`:** `sp-dev` deploys the `dev` target.
- **On merge to `main`:** after approval, `sp-prod` deploys the `prod` target.

Branch protection:
- `dev`: require a PR, one approval, and the `validate` check.
- `main`: require a PR from `dev`, one approval, and the `validate` check.
- No direct pushes to `dev` or `main`.

## Prerequisites (one-time, admin)

1. Two Azure Databricks workspaces (dev and prod) on the same Unity Catalog metastore.
2. Service principals `sp-dev` (dev) and `sp-prod` (prod), each with workspace access,
   serverless jobs compute, and an OAuth secret.
3. GitHub repository secrets for `sp-dev` and `sp-prod`, and a `prod` environment with
   a required reviewer.
