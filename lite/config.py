import os
import sys
from dataclasses import dataclass

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))


@dataclass(frozen=True)
class UmbraConfig:
    hotkey: str = "<ctrl>+<alt>+\\"
    width: int = 410
    height: int = 250
    min_width: int = 260
    min_height: int = 150
    margin_x: int = 18
    margin_y: int = 54
    debounce_ms: int = 250
    notes_dir: str = os.path.join(BASE_DIR, "notes")


CONFIG = UmbraConfig()