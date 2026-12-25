import json
import os
import tempfile
from typing import Tuple


class NoteStorage:
    def __init__(self, notes_dir: str):
        self.notes_dir = notes_dir
        self.state_file = os.path.join(self.notes_dir, "state.json")
        os.makedirs(self.notes_dir, exist_ok=True)

    def _note_path(self, tab_id: int) -> str:
        return os.path.join(self.notes_dir, f"note_{tab_id}.txt")

    def _write_atomic(self, target_path: str, content: str) -> None:
        os.makedirs(self.notes_dir, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=self.notes_dir, prefix=".tmp_umbra_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(temp_path, target_path)
        except Exception:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    def load_state(self) -> Tuple[list[int], int]:
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                tabs = [int(x) for x in data.get("tabs", []) if int(x) > 0]
                active_tab = int(data.get("active_tab", 1))
                if tabs:
                    if active_tab not in tabs:
                        active_tab = tabs[0]
                    return tabs, active_tab
            except Exception:
                pass

        # Fallback: detecta note_*.txt existentes se state.json não existir
        existing_tabs: list[int] = []
        for fname in os.listdir(self.notes_dir):
            if fname.startswith("note_") and fname.endswith(".txt"):
                middle = fname[len("note_") : -len(".txt")]
                if middle.isdigit():
                    existing_tabs.append(int(middle))

        if existing_tabs:
            existing_tabs.sort()
            return existing_tabs, existing_tabs[0]

        return [1], 1

    def save_state(self, tabs: list[int], active_tab: int) -> None:
        payload = json.dumps({"tabs": tabs, "active_tab": active_tab}, indent=2)
        self._write_atomic(self.state_file, payload)

    def load_tab(self, tab_id: int) -> str:
        path = self._note_path(tab_id)
        if not os.path.exists(path):
            return ""
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    def save_tab(self, tab_id: int, content: str) -> None:
        self._write_atomic(self._note_path(tab_id), content)

    def delete_tab(self, tab_id: int) -> None:
        path = self._note_path(tab_id)
        if os.path.exists(path):
            os.remove(path)