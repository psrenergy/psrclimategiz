from pathlib import Path
from .exceptions import PSRClimateError

_BASE_PATH = None

def set_basecasepath(path: str | Path):
    global _BASE_PATH
    _BASE_PATH = Path(path).resolve()

def get_casebasepath() -> Path:
    if _BASE_PATH is None:
        raise PSRClimateError(
            "Base path not set. Call psrclimate.set_basecasepath() first."
        )
    return _BASE_PATH