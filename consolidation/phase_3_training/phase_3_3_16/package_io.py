"""Read-only extraction of the unchanged 8B input package."""
from pathlib import Path
import zipfile

def ensure_packages(root):
 root=Path(root);dest=root/'kaggle_inputs'/'8b'
 if (dest/'manifest.json').is_file():return
 if dest.exists() and any(dest.iterdir()):raise RuntimeError('Partial package; refusing overwrite')
 dest.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(root/'Kaggle_Input_8b.zip') as z:
  if z.testzip():raise RuntimeError('Corrupt input ZIP')
  for name in z.namelist():
   if not (dest/name).resolve().is_relative_to(dest.resolve()):raise RuntimeError('Unsafe ZIP path')
  z.extractall(dest)
