"""Snowflake session helper. Reads a TOML file kept outside git (BRC_SNOWFLAKE_TOML)."""

from __future__ import annotations

import os
from pathlib import Path

import tomllib
from snowflake.snowpark import Session

DEFAULT_CFG = Path(os.environ.get("BRC_SNOWFLAKE_TOML", ".secrets/snowflake.toml"))


def session(role: str | None = None, **overrides) -> Session:
    cfg = tomllib.loads(Path(DEFAULT_CFG).read_text())
    params = {
        "account": cfg["account"],
        "user": cfg["user"],
        "private_key_file": cfg["private_key_file"],
        "authenticator": "SNOWFLAKE_JWT",
        "warehouse": cfg.get("warehouse", "COMPUTE_WH"),
        "role": role or cfg.get("role", "ACCOUNTADMIN"),
    }
    params.update(overrides)
    return Session.builder.configs(params).create()
