import uuid
from pathlib import Path
import pytest
@pytest.fixture
def tmp_path():
 p=Path(__file__).resolve().parent/'.test_evidence'/uuid.uuid4().hex;p.mkdir(parents=True);return p
