"""Workspace-local temp fixture; avoids restricted host pytest temp ACLs."""
import uuid
from pathlib import Path
import pytest
@pytest.fixture
def tmp_path():
    path=Path(__file__).resolve().parent/'.test_evidence'/('tmp_'+uuid.uuid4().hex)
    path.mkdir(parents=True)
    return path
