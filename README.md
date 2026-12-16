# dab_orders_demo

A Databricks Asset Bundle (DAB) demo: **one** notebook and **one** job, deployed to
**2 targets** across **two** Azure Databricks workspaces that share one Unity Catalog
metastore. The job runs `src/nb-test.ipynb`, which simply print hello world

The point of the demo is the **development cycle**, not the code:
how two developers work in isolation, how changes are promoted dev → prod,
and how the bundle state decides what gets created, updated, or deleted.

---

## Environment

- **Azure Databricks**, two workspaces: **dev** and **prod**, one Unity Catalog metastore.
- **Catalogs are created outside the bundle** by an admin (`dev`, `dev_shared`, `prod`).
  On Azure each catalog needs a managed location (external location + storage credential
  on ADLS). The bundle only **references** them by name via `${var.catalog}`.
- Developers use **VS Code + the Databricks extension + the Databricks CLI**, each signed
  in with their own OAuth profile (`devA`, `devB`).
- Two **service principals** drive automation from GitHub Actions: `sp-dev` (dev workspace)
  and `sp-prod` (prod workspace).

---

## Targets

| Target | Workspace | Folder | Mode | Deployed by |
|---|---|---|---|---|---|
| `dev` | dev | `/Workspace/Shared/.bundle/...` | production | **Actions as `sp-dev`** on merge to `dev` |
| `prod` | prod | `/Workspace/Shared/.bundle/...` | production | **Actions as `sp-prod`** on merge to `main` (after approval) |

---

## What the bundle manages

Everything under `resources:` is created and owned by the bundle. Catalogs are **not**.

| Object | In the bundle? | File | Notes |
| Job `job-test` | ✅ Yes | `resources/job-test.yml` | Store config of job-test that created from UI before |

The notebook `nb-test.ipynb` only print 'hello world'
```

---

## Branching and promotion

```
feature/<dev>  →  PR  →  dev  →  PR (+ approval)  →  main
 git folder              dev                         prod
```

- `feature/<dev>` → each developer's personal git folder point to the feature branch they are developing.
- `dev` → the shared copy in the dev workspace (`dev_shared`), deployed by `sp-dev` on merge.
- `main` → prod, deployed by `sp-prod` on merge, **behind a GitHub Environments approval gate**.

Promotion is **always dev first, then prod**. Nothing reaches prod without passing through
`dev_shared` and the approval gate. Developers run `bundle validate` themselves before pushing;
Actions handles every deploy after a merge.

---

## Development flow (UI-first)

1. In your Repos folder, create a Git folder pointing to `feature/<name>`.
2. Write `src/nb-test.ipynb` in the Git folder, test it, then commit and push.
3. Open a PR `feature/<name>` → `dev`. CI validates and deploys the notebook to
   `/Workspace/Shared/.bundle/dab_orders_demo/dev/files/src`. Merge.
4. In the dev workspace UI, create `job-test` pointing at the deployed notebook.
   Run it until it succeeds.
5. Copy yml config of `job-test`, create `resources/job-test.yml` and paste into .yml file.
Adjust notebook_path to be relative -> ../src/nb-test.ipynb

6. Commit `resources/job-test.yml`, push, and open a PR `feature/<name>` → `dev`.
   Merge. CI deploys dev, and a new job is created.
7. Now there will be 2 duplicated job-test job, one created on UI (owner = yourself) and the new one created by CI (owner = sp-dev)
Verify the new one run success with notebook_path pointing to the shared folder, then remove the one with owner = yourself.
8. After this step, confirm notebook + job on dev is working properly
9. Open a PR `dev` → `main`. Merge, then approve the `prod` environment.
   CI deploys prod, which creates the job there with `sp-prod` as the run identity.

## Changing the job

Edits go through the UI first, then back into code:
E.g: Add 1 more job
1. Add task in job-test, edit and test the job in the dev UI.
2. Copy the new yml config, paste again in resources/job-test.yml in git folder
3. Check that `notebook_path` is still `../src/nb-test.ipynb`, change if needed
4. Commit, then PR `feature/<name>` → `dev` → `main` (check changes)
5. By default, if we don't change resource-key, then this only consider as updating the job, the job-test already exists in dev + prod will be update (not delete then recreate)

**Warnings**
- Notebooks: Never edit the deployed copy under /Workspace/Shared/.bundle/. Edit src/nb-test.ipynb in the Git folder, then deploy. Changes made on the deployed copy are overwritten on the next deploy.
- Jobs: You can edit job-test in the dev UI to test changes, but copy the final config back to resources/job-test.yml and commit it. Otherwise the next deploy overwrites the UI change.

---

## CI/CD (GitHub Actions)

Deploys run as service principals, authenticated by `DATABRICKS_CLIENT_ID` /
`DATABRICKS_CLIENT_SECRET` (or the `ARM_*` trio for Entra ID secrets). The target's `host`
in `databricks.yml` decides which workspace each job touches.

- **On PR** → `bundle validate` only (no deploy). Branch protection blocks the merge if it fails.
- **On merge to `dev`** → `sp-dev` deploys `dev_shared` and runs the job.
- **On merge to `main`** → after an approval gate, `sp-prod` deploys `prod` and runs the job.

Branch protection:
- `dev`: require PR + 1 approval + the `validate` check.
- `main`: require PR from `dev` + 1 approval + the `validate` check.
- No direct pushes to `dev` or `main`.

---

## Prerequisites (admin, one-time)

1. Two Unity Catalog–enabled workspaces (dev, prod) on the same metastore.
2. Service principals `sp-dev` (dev) and `sp-prod` (prod), each with workspace access,
   serverless jobs compute, and an OAuth secret.
3. GitHub repo secrets for `sp-dev` and `sp-prod`, plus a `prod` Environment with a required reviewer.
