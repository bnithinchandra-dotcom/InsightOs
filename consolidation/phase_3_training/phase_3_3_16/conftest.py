from pathlib import Path
from package_io import ensure_packages
from workspace_temp import tmp_path
def pytest_sessionstart(session):ensure_packages(Path(__file__).resolve().parent)
