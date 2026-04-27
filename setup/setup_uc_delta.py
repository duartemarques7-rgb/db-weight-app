# Databricks notebook source
# MAGIC %md
# MAGIC # J&J Packaging Tracker — Unity Catalog Delta setup
# MAGIC
# MAGIC Provisions a fresh UC + Delta backend for the demo. Runs on **serverless**
# MAGIC compute. Steps:
# MAGIC
# MAGIC 1. Create the `<catalog>.<schema>` location in Unity Catalog
# MAGIC 2. Create the 3 Delta tables
# MAGIC 3. Insert synthetic data via Spark
# MAGIC 4. Grant the app's service principal `USE CATALOG`/`USE SCHEMA`/`MODIFY`/`SELECT`
# MAGIC
# MAGIC ### Required widgets
# MAGIC | name | example |
# MAGIC |---|---|
# MAGIC | `uc_catalog`     | `main` |
# MAGIC | `uc_schema`      | `jnj_packaging` |
# MAGIC | `app_sp_app_id`  | `09cab887-f6c4-4c9d-8c58-58e64990a3f6` |

# COMMAND ----------

dbutils.widgets.text("uc_catalog", "main")
dbutils.widgets.text("uc_schema", "jnj_packaging")
dbutils.widgets.text("app_sp_app_id", "")

UC_CATALOG = dbutils.widgets.get("uc_catalog").strip()
UC_SCHEMA = dbutils.widgets.get("uc_schema").strip()
APP_SP = dbutils.widgets.get("app_sp_app_id").strip()
assert UC_CATALOG and UC_SCHEMA and APP_SP, "All widgets are required"

FQ = f"{UC_CATALOG}.{UC_SCHEMA}"
print(f"Target schema: {FQ}")
print(f"App SP:        {APP_SP}")

# COMMAND ----------

# MAGIC %md ## 1. Create schema + Delta tables

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {FQ}")

spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {FQ}.products (
      product_id    STRING NOT NULL,
      product_name  STRING NOT NULL,
      brand         STRING,
      category      STRING,
      sub_category  STRING,
      sku           STRING,
      unit_size     STRING,
      created_at    TIMESTAMP
    ) USING DELTA
    TBLPROPERTIES (delta.enableChangeDataFeed = true)
""")

spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {FQ}.materials (
      material_id    STRING NOT NULL,
      material_name  STRING NOT NULL,
      material_type  STRING NOT NULL,
      recyclable     BOOLEAN,
      co2_per_gram   DECIMAL(10,6)
    ) USING DELTA
""")

spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {FQ}.packaging_entries (
      entry_id        STRING NOT NULL,
      product_id      STRING,
      packaging_tier  STRING NOT NULL,
      material_id     STRING,
      weight_grams    DECIMAL(10,2),
      units_per_pack  INT,
      region          STRING,
      captured_by     STRING,
      captured_at     TIMESTAMP,
      notes           STRING,
      ai_suggested    BOOLEAN,
      ai_confidence   INT
    ) USING DELTA
    TBLPROPERTIES (delta.enableChangeDataFeed = true)
""")

print(f"3 Delta tables ready under {FQ}")

# COMMAND ----------

# MAGIC %md ## 2. Insert synthetic data
# MAGIC
# MAGIC `setup/synthetic_data.py` lives next to this notebook.

# COMMAND ----------

import sys, pathlib
NB_DIR = pathlib.Path("/Workspace") / pathlib.Path(
    dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
).parent.relative_to("/")
sys.path.insert(0, str(NB_DIR))

from synthetic_data import products, materials, packaging_entries

PRODUCTS = products()
MATERIALS = materials()
ENTRIES = packaging_entries()
print(f"Will load: {len(PRODUCTS)} products, {len(MATERIALS)} materials, {len(ENTRIES)} entries")

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, BooleanType, IntegerType,
    TimestampType, DecimalType,
)

products_schema = StructType([
    StructField("product_id",   StringType(),    False),
    StructField("product_name", StringType(),    False),
    StructField("brand",        StringType(),    True),
    StructField("category",     StringType(),    True),
    StructField("sub_category", StringType(),    True),
    StructField("sku",          StringType(),    True),
    StructField("unit_size",    StringType(),    True),
    StructField("created_at",   TimestampType(), True),
])

materials_schema = StructType([
    StructField("material_id",   StringType(),         False),
    StructField("material_name", StringType(),         False),
    StructField("material_type", StringType(),         False),
    StructField("recyclable",    BooleanType(),        True),
    StructField("co2_per_gram",  DecimalType(10, 6),   True),
])

entries_schema = StructType([
    StructField("entry_id",       StringType(),       False),
    StructField("product_id",     StringType(),       True),
    StructField("packaging_tier", StringType(),       False),
    StructField("material_id",    StringType(),       True),
    StructField("weight_grams",   DecimalType(10, 2), True),
    StructField("units_per_pack", IntegerType(),      True),
    StructField("region",         StringType(),       True),
    StructField("captured_by",    StringType(),       True),
    StructField("captured_at",    TimestampType(),    True),
    StructField("notes",          StringType(),       True),
    StructField("ai_suggested",   BooleanType(),      True),
    StructField("ai_confidence",  IntegerType(),      True),
])

# Idempotent reload — overwrite is safe since we own the schema
spark.createDataFrame(PRODUCTS, schema=products_schema)\
     .write.mode("overwrite").saveAsTable(f"{FQ}.products")
spark.createDataFrame(MATERIALS, schema=materials_schema)\
     .write.mode("overwrite").saveAsTable(f"{FQ}.materials")
spark.createDataFrame(ENTRIES, schema=entries_schema)\
     .write.mode("overwrite").saveAsTable(f"{FQ}.packaging_entries")

print("Synthetic data loaded")

# COMMAND ----------

# MAGIC %md ## 3. Verify

# COMMAND ----------

display(spark.sql(f"""
    SELECT 'products'           AS t, COUNT(*) AS n FROM {FQ}.products
    UNION ALL SELECT 'materials',          COUNT(*) FROM {FQ}.materials
    UNION ALL SELECT 'packaging_entries',  COUNT(*) FROM {FQ}.packaging_entries
"""))

# COMMAND ----------

# MAGIC %md ## 4. Grants for the app's service principal

# COMMAND ----------

# `app_sp_app_id` is the application ID (UUID) shown in Apps -> Service Principal.
# UC GRANT references the SP by its application ID directly.
spark.sql(f"GRANT USE CATALOG ON CATALOG {UC_CATALOG} TO `{APP_SP}`")
spark.sql(f"GRANT USE SCHEMA  ON SCHEMA  {FQ}         TO `{APP_SP}`")
spark.sql(f"GRANT SELECT, MODIFY ON SCHEMA {FQ}       TO `{APP_SP}`")
print(f"Granted USE CATALOG/SCHEMA + SELECT/MODIFY on {FQ} to {APP_SP}")

# COMMAND ----------

# MAGIC %md ## 5. Print values for config.uc_delta.yaml
# MAGIC
# MAGIC Pick a serverless SQL warehouse the app SP has CAN_USE on.

# COMMAND ----------

print(f"""
Paste into config/config.uc_delta.yaml:

backend: uc_delta
uc_delta:
  uc_catalog:        {UC_CATALOG}
  uc_schema:         {UC_SCHEMA}
  sql_warehouse_id:  <PASTE-SERVERLESS-WAREHOUSE-ID>
""")
