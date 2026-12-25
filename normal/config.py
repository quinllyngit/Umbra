import os
import sys
from dataclasses import dataclass


def get_base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BASE_DIR = get_base_dir()


@dataclass
class BoardConfig:
    hotkey: str = "<ctrl>+<alt>+\\"
    default_width: int = 1120
    default_height: int = 720
    min_width: int = 640
    min_height: int = 420
    debounce_ms: int = 350
    boards_dir: str = os.path.join(BASE_DIR, "boards")
    active_board: str = "caso_01"