import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dmdw.hospital.data_generator import generate_hospital_data  # noqa: E402
from dmdw.warehouse.etl import build_all  # noqa: E402


@pytest.fixture(scope="session")
def hospital_df():
    return generate_hospital_data(num_records=2000, seed=7)


@pytest.fixture(scope="session")
def warehouse(tmp_path_factory):
    """A small OLTP + warehouse pair in a temp folder (never touches data/)."""
    folder = tmp_path_factory.mktemp("wh")
    oltp, wh = folder / "oltp.db", folder / "warehouse.db"
    counts, report = build_all(oltp_db=oltp, warehouse_db=wh, n_sales=5000, seed=1)
    return {"oltp": oltp, "warehouse": wh, "counts": counts, "report": report}
