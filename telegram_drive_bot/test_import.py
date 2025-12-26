import importlib.util
import sys
from pathlib import Path

path = Path(__file__).parent / "drive.py"
try:
    spec = importlib.util.spec_from_file_location("drive_mod", str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    print("IMPORT_OK")
except Exception as e:
    print("IMPORT_FAIL", repr(e))
    raise
