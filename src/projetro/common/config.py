"""Runtime configuration. Real-data root is resolved from the environment."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_DATA_ROOT = Path(
    r"C:\Users\HP\orange final\Smart-Capex-Web-AI\data\SmartCapex_COMPLETE_DATA_PACK\03_Matrices_et_Donnees_Spatiales"
)


@dataclass(frozen=True)
class DataConfig:
    data_root: Path
    contracts_dir: Path
    processed_dir: Path
    scenarios_dir: Path

    @classmethod
    def from_env(cls, project_root: str | Path | None = None) -> "DataConfig":
        project_root = Path(project_root) if project_root else Path.cwd()
        root = Path(os.environ.get("PROJETRO_DATA_ROOT", DEFAULT_DATA_ROOT))
        data = project_root / "data"
        return cls(
            data_root=root,
            contracts_dir=data / "contracts",
            processed_dir=data / "processed",
            scenarios_dir=data / "scenarios",
        )
