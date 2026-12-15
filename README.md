# dab_orders_demo

A Databricks Asset Bundle (DAB) demo: **one** notebook and **one** job, deployed to
**three targets** across **two** Azure Databricks workspaces that share one Unity Catalog
metastore. The job runs `src/hello_world.ipynb`, which writes demo orders into
`<catalog>.<schema>.orders`.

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

| Target | Workspace | Folder | Mode | `var.catalog` | Deployed by |
|---|---|---|---|---|---|
| `dev` | dev | `/Users/<you>/.bundle/...` | development | `dev` | **Developer, by hand** (`bundle deploy -t dev`) |
| `dev_shared` | dev | `/Workspace/Shared/.bundle/...` | production | `dev_shared` | **Actions as `sp-dev`** on merge to `dev` |
| `prod` | prod | `/Workspace/Shared/.bundle/...` | production | `prod` | **Actions as `sp-prod`** on merge to `main` (after approval) |

**Why `mode: development` matters** (the `dev` target only):
- Job and schema names are **prefixed per user** → `dev_<user>_orders`,
  `[dev <user>] ingest_orders_job`. Two developers never collide.
- The schedule is **paused** automatically, so personal copies never fire on their own.

In `production` mode (`dev_shared`, `prod`) there is **no prefix** and the schedule is live.

---

## What the bundle manages

Everything under `resources:` is created and owned by the bundle. Catalogs are **not**.

| Object | In the bundle? | File | Notes |
|---|---|---|---|
| Catalog | ❌ No | — | Created once by an admin. A catalog name is fixed per metastore and is **not** prefixed in dev mode, so if the bundle created it every developer's `-t dev` deploy would collide (`CATALOG_ALREADY_EXISTS`). |
| Schema `orders` | ✅ Yes | `resources/schema.yml` | `catalog_name: ${var.catalog}`, so the same definition lands in a different catalog per target. `prevent_destroy: true` added for **prod only** (target override in `databricks.yml`). |
| Job `ingest_orders_job` | ✅ Yes | `resources/ingest_orders_job.yml` | Passes `catalog` and `schema` into the notebook as `base_parameters`, so the notebook is identical everywhere. |

The notebook reads the parameters:

```python
dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
catalog = dbutils.widgets.get("catalog")
schema  = dbutils.widgets.get("schema")
```

---

## Branching and promotion

```
feature/<dev>  →  PR  →  dev  →  PR (+ approval)  →  main
   personal           dev_shared                      prod
```

- `feature/<dev>` → each developer's personal copy (`bundle deploy -t dev`, by hand).
- `dev` → the shared copy in the dev workspace (`dev_shared`), deployed by `sp-dev` on merge.
- `main` → prod, deployed by `sp-prod` on merge, **behind a GitHub Environments approval gate**.

Promotion is **always dev first, then prod**. Nothing reaches prod without passing through
`dev_shared` and the approval gate. Developers run `bundle validate` themselves before pushing;
Actions handles every deploy after a merge.

---

## Developer workflow (the personal loop)

One developer initializes the repo; the other clones it and works from there.

```bash
git clone <repo-url> && cd dab-orders-demo
git checkout dev && git pull
git checkout -b feature/<name>

databricks auth login --host <dev-workspace-host> --profile devA   # once, as yourself
databricks bundle validate -t dev --profile devA
databricks bundle deploy   -t dev --profile devA                   # your own prefixed copy
databricks bundle run      -t dev --profile devA ingest_orders_job

git add . && git commit -m "..." && git push -u origin feature/<name>
# open PR: feature/<name> -> dev
```

- Developers **never** deploy `dev_shared` or `prod` by hand — Actions owns those states.
  If you deploy `dev_shared` manually once, run `bundle destroy -t dev_shared` before the
  first CI run, or `sp-dev` will hit ownership errors.
- `bundle destroy` is for **`dev` only**. Never run it against `prod`
  (`prevent_destroy` on the prod schema is the backstop).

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
2. Storage credential + external location covering each catalog's storage root.
3. Catalogs created with storage roots:
   ```sql
   CREATE CATALOG dev        MANAGED LOCATION 'abfss://.../dev';
   CREATE CATALOG dev_shared MANAGED LOCATION 'abfss://.../dev_shared';
   CREATE CATALOG prod       MANAGED LOCATION 'abfss://.../prod';
   ```
4. Service principals `sp-dev` (dev) and `sp-prod` (prod), each with workspace access,
   serverless jobs compute, and an OAuth secret.
5. Grants (no human group gets `CREATE SCHEMA` on `prod`):
   ```sql
   GRANT USE CATALOG, CREATE SCHEMA ON CATALOG dev        TO `<dev-group>`;
   GRANT USE CATALOG, CREATE SCHEMA ON CATALOG dev_shared TO `sp-dev`;
   GRANT USE CATALOG, CREATE SCHEMA ON CATALOG prod       TO `sp-prod`;
   ```
6. GitHub repo secrets for `sp-dev` and `sp-prod`, plus a `prod` Environment with a required reviewer.
