"""Fail-loud data loaders.

Policy: never fabricate or substitute data. If a required real input is absent,
raise with the exact expected path and (for contracts) the required header.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from projetro.common.config import DataConfig
from projetro.common.schemas import CONTRACT_HEADERS


class MissingDataError(FileNotFoundError):
    """A required real dataset is missing."""


def raw_path(cfg: DataConfig, *parts: str) -> Path:
    return Path(cfg.data_root).joinpath(*parts)


def require_raw(cfg: DataConfig, *parts: str, hint: str = "") -> Path:
    p = raw_path(cfg, *parts)
    if not p.exists():
        msg = f"Missing real raw data: {p}"
        if hint:
            msg += f"  ({hint})"
        raise MissingDataError(msg)
    return p


def load_contract_csv(cfg: DataConfig, filename: str) -> pd.DataFrame:
    """Load a team-supplied contract CSV; fail loud with expected header."""
    p = Path(cfg.contracts_dir) / filename
    if not p.exists():
        expected = CONTRACT_HEADERS.get(filename)
        hint = f"expected columns: {list(expected)}" if expected else "no schema registered"
        raise MissingDataError(f"Missing contract file: {p}  ({hint})")
    return pd.read_csv(p)
