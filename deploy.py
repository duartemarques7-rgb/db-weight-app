#!/usr/bin/env python3
"""Deploy the J&J Packaging Tracker app from a config.yaml.

The chosen backend (lakebase or uc_delta) is encoded in the config; this script
generates the right `app.yaml` (env vars only differ between backends) and
deploys via the Databricks CLI.

Usage:
    python3 deploy.py config/config.lakebase.yaml [--profile DEFAULT]
    python3 deploy.py config/config.uc_delta.yaml --profile DEFAULT --no-deploy

What it does:
    1. Loads config.yaml
    2. Renders backend/../app.yaml from config (in-place in this repo)
    3. Imports the source tree to the configured workspace path
    4. Calls `databricks apps deploy <name> --source-code-path <path>`

Pass --no-deploy to render app.yaml + import source only.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent
APP_YAML = ROOT / "app.yaml"


def render_app_yaml(cfg: dict) -> str:
    backend = cfg["backend"].lower()
    env: list[dict[str, str]] = [{"name": "STORE_BACKEND", "value": backend}]

    if backend == "lakebase":
        lb = cfg["lakebase"]
        env += [
            {"name": "PG_HOST",           "value": str(lb["pg_host"])},
            {"name": "PG_DATABASE",       "value": str(lb.get("pg_database", "databricks_postgres"))},
            {"name": "PG_SCHEMA",         "value": str(lb.get("pg_schema", "jnj_packaging"))},
            {"name": "PG_USER",           "value": str(lb["pg_user"])},
            {"name": "LAKEBASE_ENDPOINT", "value": str(lb["lakebase_endpoint"])},
        ]
    elif backend == "uc_delta":
        uc = cfg["uc_delta"]
        env += [
            {"name": "UC_CATALOG",        "value": str(uc["uc_catalog"])},
            {"name": "UC_SCHEMA",         "value": str(uc["uc_schema"])},
            {"name": "SQL_WAREHOUSE_ID",  "value": str(uc["sql_warehouse_id"])},
        ]
    else:
        raise SystemExit(f"Unknown backend {backend!r}; expected 'lakebase' or 'uc_delta'")

    env.append({"name": "LLM_ENDPOINT",
                "value": str(cfg.get("llm_endpoint", "databricks-claude-sonnet-4-6"))})

    doc: dict[str, Any] = {
        "command": ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"],
        "env": env,
    }
    return yaml.safe_dump(doc, sort_keys=False)


def run(cmd: list[str]) -> None:
    print(f"$ {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("config", help="Path to config.lakebase.yaml or config.uc_delta.yaml")
    p.add_argument("--profile", default="DEFAULT", help="Databricks CLI profile")
    p.add_argument("--no-deploy", action="store_true",
                   help="Render app.yaml + import source, skip apps deploy")
    p.add_argument("--render-only", action="store_true",
                   help="Only render app.yaml locally; don't touch the workspace")
    args = p.parse_args()

    cfg_path = pathlib.Path(args.config).resolve()
    if not cfg_path.exists():
        raise SystemExit(f"Config not found: {cfg_path}")
    cfg = yaml.safe_load(cfg_path.read_text())

    app_cfg = cfg.get("app") or {}
    app_name = app_cfg.get("name", "jnj-packaging-tracker")
    source_path = app_cfg.get("source_code_path", f"/Workspace/Apps/{app_name}")

    rendered = render_app_yaml(cfg)
    APP_YAML.write_text(rendered)
    print(f"Rendered {APP_YAML}\n--\n{rendered}--")

    if args.render_only:
        print("--render-only: skipping workspace import + deploy")
        return 0

    print(f"\nImporting source -> {source_path}")
    run([
        "databricks", "--profile", args.profile, "workspace", "import-dir",
        str(ROOT), source_path, "--overwrite",
    ])

    if args.no_deploy:
        print("--no-deploy: skipping apps deploy")
        return 0

    print(f"\nDeploying app {app_name!r}")
    run([
        "databricks", "--profile", args.profile, "apps", "deploy", app_name,
        "--source-code-path", source_path,
    ])

    out = subprocess.run(
        ["databricks", "--profile", args.profile, "apps", "get", app_name],
        check=True, capture_output=True, text=True,
    )
    info = json.loads(out.stdout)
    print(f"\nApp URL:    {info.get('url')}")
    print(f"App status: {info.get('app_status', {}).get('state')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
