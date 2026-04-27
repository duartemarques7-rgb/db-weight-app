# Setup notebooks

Two parallel notebooks, pick one based on which backend the app should use.

| File | Backend | Compute |
|---|---|---|
| `setup_lakebase.py`  | Lakebase Postgres | Serverless |
| `setup_uc_delta.py`  | Unity Catalog Delta | Serverless (Spark) |

Both notebooks:

1. Create / reuse the database location
2. Define the same logical schema (`products`, `materials`, `packaging_entries`)
3. Load synthetic data from `synthetic_data.py`
4. Grant CRUD to the app's service principal
5. Print the snippet to paste into `config/config.<backend>.yaml`

`synthetic_data.py` is shared. It produces a **deterministic** fixture (seed `20260427`)
so re-runs yield the same row IDs.
