# Databricks notebook source
# MAGIC %md
# MAGIC # J&J Packaging Tracker — Lakebase setup
# MAGIC
# MAGIC Provisions a fresh Lakebase Postgres backend for the demo. Runs on **serverless**
# MAGIC compute. Steps:
# MAGIC
# MAGIC 1. Create (or reuse) a Lakebase database project
# MAGIC 2. Create the `jnj_packaging` schema + 3 tables
# MAGIC 3. Insert synthetic data
# MAGIC 4. Grant the app's service principal a role with read/write access
# MAGIC
# MAGIC ### Required widgets
# MAGIC | name | example | notes |
# MAGIC |---|---|---|
# MAGIC | `lakebase_project` | `lakebase-jnj-pkg` | Lakebase project name |
# MAGIC | `app_sp_client_id` | `09cab887-f6c4-4c9d-8c58-58e64990a3f6` | Apps SP client_id |
# MAGIC | `pg_schema`       | `jnj_packaging` | Postgres schema |

# COMMAND ----------

# MAGIC %pip install -q psycopg2-binary databricks-sdk>=0.81.0
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

dbutils.widgets.text("lakebase_project", "lakebase-jnj-pkg")
dbutils.widgets.text("app_sp_client_id", "")
dbutils.widgets.text("pg_schema", "jnj_packaging")

LAKEBASE_PROJECT = dbutils.widgets.get("lakebase_project").strip()
APP_SP = dbutils.widgets.get("app_sp_client_id").strip()
PG_SCHEMA = dbutils.widgets.get("pg_schema").strip()
assert LAKEBASE_PROJECT and APP_SP and PG_SCHEMA, "All widgets are required"

# COMMAND ----------

# MAGIC %md ## 1. Find or create the Lakebase project

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

projects = list(w.postgres.list_database_projects())
proj = next((p for p in projects if p.name == LAKEBASE_PROJECT), None)
if proj is None:
    print(f"Creating Lakebase project {LAKEBASE_PROJECT!r}…")
    proj = w.postgres.create_database_project(name=LAKEBASE_PROJECT)
    print(f"  -> {proj.id}")
else:
    print(f"Using existing project {proj.name} ({proj.id})")

PROJECT_ID = proj.id
BRANCH = next(iter(w.postgres.list_database_branches(project_id=PROJECT_ID)), None)
assert BRANCH, "Lakebase project has no branch"
ENDPOINT = next(iter(w.postgres.list_database_endpoints(
    project_id=PROJECT_ID, branch_id=BRANCH.id)), None)
assert ENDPOINT, "Lakebase branch has no endpoint"

LAKEBASE_ENDPOINT = f"projects/{PROJECT_ID}/branches/{BRANCH.id}/endpoints/{ENDPOINT.id}"
PG_HOST = ENDPOINT.host
print(f"Endpoint:  {LAKEBASE_ENDPOINT}")
print(f"PG host:   {PG_HOST}")

# COMMAND ----------

# MAGIC %md ## 2. Connect as the calling user, create schema + tables

# COMMAND ----------

import os, time, psycopg2
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
me = w.current_user.me().user_name

cred = w.postgres.generate_database_credential(endpoint=LAKEBASE_ENDPOINT)

conn = psycopg2.connect(
    host=PG_HOST, dbname="databricks_postgres",
    user=me, password=cred.token,
    sslmode="require", connect_timeout=20,
)
conn.autocommit = True

with conn.cursor() as cur:
    cur.execute(f"CREATE SCHEMA IF NOT EXISTS {PG_SCHEMA}")
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.products (
            product_id    TEXT PRIMARY KEY,
            product_name  TEXT NOT NULL,
            brand         TEXT,
            category      TEXT,
            sub_category  TEXT,
            sku           TEXT,
            unit_size     TEXT,
            created_at    TIMESTAMPTZ DEFAULT now()
        )
    """)
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.materials (
            material_id    TEXT PRIMARY KEY,
            material_name  TEXT NOT NULL,
            material_type  TEXT NOT NULL,
            recyclable     BOOLEAN DEFAULT FALSE,
            co2_per_gram   NUMERIC(10,6)
        )
    """)
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {PG_SCHEMA}.packaging_entries (
            entry_id        TEXT PRIMARY KEY,
            product_id      TEXT REFERENCES {PG_SCHEMA}.products(product_id),
            packaging_tier  TEXT NOT NULL,
            material_id     TEXT REFERENCES {PG_SCHEMA}.materials(material_id),
            weight_grams    NUMERIC(10,2),
            units_per_pack  INTEGER DEFAULT 1,
            region          TEXT,
            captured_by     TEXT,
            captured_at     TIMESTAMPTZ DEFAULT now(),
            notes           TEXT,
            ai_suggested    BOOLEAN DEFAULT FALSE,
            ai_confidence   INTEGER
        )
    """)
print("Schema + tables ready")

# COMMAND ----------

# MAGIC %md ## 3. Insert synthetic data
# MAGIC
# MAGIC The generator is in `setup/synthetic_data.py` next to this notebook.

# COMMAND ----------

import sys, pathlib
NB_DIR = pathlib.Path("/Workspace") / pathlib.Path(
    dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
).parent.relative_to("/")
SETUP_DIR = NB_DIR  # synthetic_data.py is in the same folder
sys.path.insert(0, str(SETUP_DIR))

from synthetic_data import products, materials, packaging_entries

PRODUCTS = products()
MATERIALS = materials()
ENTRIES = packaging_entries()
print(f"Will load: {len(PRODUCTS)} products, {len(MATERIALS)} materials, {len(ENTRIES)} entries")

# COMMAND ----------

with conn.cursor() as cur:
    # idempotent loads — wipe and reload
    cur.execute(f"DELETE FROM {PG_SCHEMA}.packaging_entries")
    cur.execute(f"DELETE FROM {PG_SCHEMA}.materials")
    cur.execute(f"DELETE FROM {PG_SCHEMA}.products")

    cur.executemany(
        f"""INSERT INTO {PG_SCHEMA}.products
            (product_id, product_name, brand, category, sub_category, sku, unit_size, created_at)
            VALUES (%(product_id)s, %(product_name)s, %(brand)s, %(category)s, %(sub_category)s,
                    %(sku)s, %(unit_size)s, %(created_at)s)""",
        PRODUCTS,
    )
    cur.executemany(
        f"""INSERT INTO {PG_SCHEMA}.materials
            (material_id, material_name, material_type, recyclable, co2_per_gram)
            VALUES (%(material_id)s, %(material_name)s, %(material_type)s,
                    %(recyclable)s, %(co2_per_gram)s)""",
        MATERIALS,
    )
    cur.executemany(
        f"""INSERT INTO {PG_SCHEMA}.packaging_entries
            (entry_id, product_id, packaging_tier, material_id, weight_grams, units_per_pack,
             region, captured_by, captured_at, notes, ai_suggested, ai_confidence)
            VALUES (%(entry_id)s, %(product_id)s, %(packaging_tier)s, %(material_id)s,
                    %(weight_grams)s, %(units_per_pack)s, %(region)s, %(captured_by)s,
                    %(captured_at)s, %(notes)s, %(ai_suggested)s, %(ai_confidence)s)""",
        ENTRIES,
    )
print("Synthetic data inserted")

# COMMAND ----------

# MAGIC %md ## 4. Create the role for the app SP and grant read/write
# MAGIC
# MAGIC Lakebase OAuth requires the SP role to be created with `auth_method=LAKEBASE_OAUTH_V1`
# MAGIC (a plain `CAN_USE` grant alone produces a NO_LOGIN role).

# COMMAND ----------

from databricks.sdk.service.database import DatabaseRole, DatabaseRoleAuthMethod

try:
    w.postgres.create_role(
        endpoint=LAKEBASE_ENDPOINT,
        role=DatabaseRole(
            name=APP_SP,
            auth_method=DatabaseRoleAuthMethod.LAKEBASE_OAUTH_V1,
        ),
    )
    print(f"Created OAuth role for SP {APP_SP}")
except Exception as e:
    if "already exists" in str(e).lower():
        print(f"Role for {APP_SP} already exists")
    else:
        raise

# COMMAND ----------

with conn.cursor() as cur:
    cur.execute(f'GRANT USAGE ON SCHEMA {PG_SCHEMA} TO "{APP_SP}"')
    cur.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {PG_SCHEMA} TO "{APP_SP}"')
    cur.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {PG_SCHEMA} '
                f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO "{APP_SP}"')
print(f"Granted CRUD on {PG_SCHEMA}.* to SP {APP_SP}")

# COMMAND ----------

# MAGIC %md ## 5. Print the values to paste into config.lakebase.yaml

# COMMAND ----------

print(f"""
Paste into config/config.lakebase.yaml:

backend: lakebase
lakebase:
  pg_host:           {PG_HOST}
  pg_database:       databricks_postgres
  pg_schema:         {PG_SCHEMA}
  pg_user:           {APP_SP}
  lakebase_endpoint: {LAKEBASE_ENDPOINT}
""")

conn.close()
