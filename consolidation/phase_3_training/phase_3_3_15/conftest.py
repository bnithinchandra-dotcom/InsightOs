from pathlib import Path
from package_io import ensure_packages
def pytest_sessionstart(session):ensure_packages(Path(__file__).resolve().parent)

from workspace_temp import tmp_path
