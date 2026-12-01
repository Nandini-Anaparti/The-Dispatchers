import os
from pathlib import Path

from app.core.config import PROJECT_ROOT


def get_deliveries_data_path() -> Path:
    default = PROJECT_ROOT / "data" / "deliveries.json"
    return Path(os.getenv("DELIVERIES_DATA_PATH", str(default)))
