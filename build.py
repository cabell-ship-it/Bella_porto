import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "static"
DESTINATION = ROOT / "public" / "static"

DESTINATION.mkdir(parents=True, exist_ok=True)
shutil.copytree(
    SOURCE,
    DESTINATION,
    dirs_exist_ok=True,
    ignore=shutil.ignore_patterns("uploads"),
)
