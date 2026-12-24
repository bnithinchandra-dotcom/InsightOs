"""Extract verified input ZIP contents on demand; datasets occur only once in distribution."""
import zipfile
from pathlib import Path
def ensure_packages(root):
    root=Path(root)
    for key in ('8b','4b','0_6b'):
        folder=root/'kaggle_inputs'/key
        if (folder/'manifest.json').is_file():continue
        if folder.exists() and any(folder.iterdir()):raise RuntimeError('Incomplete existing package; refusing to conceal corruption')
        folder.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(root/f'Kaggle_Input_{key}.zip') as z:
            if z.testzip():raise RuntimeError('Corrupt input ZIP')
            for name in z.namelist():
                path=(folder/name).resolve()
                if not path.is_relative_to(folder.resolve()):raise RuntimeError('Unsafe ZIP path')
            z.extractall(folder)
