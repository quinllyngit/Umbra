import json
import os
import tempfile
import time
from typing import Any

class BoardStorage:
    def __init__(self, boards_dir: str, board_name: str = "caso_01"):
        self.boards_dir = boards_dir
        self.board_name = board_name
        self.board_dir = os.path.join(self.boards_dir, self.board_name)
        self.board_file = os.path.join(self.board_dir, "board.json")
        os.makedirs(self.board_dir, exist_ok=True)

    def _write_atomic(self, target_path: str, content: str) -> None:
        target_dir = os.path.dirname(target_path)
        os.makedirs(target_dir, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(dir=target_dir, prefix=".tmp_umbra_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())

            last_err: Exception | None = None
            for attempt in range(6):
                try:
                    os.replace(temp_path, target_path)
                    return
                except PermissionError as err:
                    last_err = err
                    time.sleep(0.04 * (attempt + 1))

            # Fallback se o Windows continuar segurando o arquivo alvo
            if last_err is not None:
                with open(target_path, "w", encoding="utf-8") as f:
                    f.write(content)
        finally:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    def default_data(self) -> dict[str, Any]:
        return {
            "camera": {"zoom": 1.0, "pan_x": 0.0, "pan_y": 0.0},
            "window": {"width": None, "height": None, "custom_pos": None},
            "next_id": 2,
            "notes": [
                {
                    "id": 1,
                    "x": -170,
                    "y": -180,
                    "w": 340,
                    "h": 420,
                    "color": "cream",
                    "title": "COMO USAR",
                    "body": (
                        "Duplo clique: editar\n"
                        "Ctrl+Alt+\\: mostrar/esconder\n"
                        "A: mover\n"
                        "N: novo post-it\n"
                        "I: adicionar imagem (arrastar/Ctrl+V)\n"
                        "Del/Backspace: apagar selecionado\n"
                        "C: conectar com fio\n"
                        "D: riscar (1 a 4 muda a cor)\n"
                        "B: borracha (Shift+scroll: tamanho)\n"
                        "Shift+arrastar: cortar fios\n"
                        "Botão direito no vazio: mover a tela\n"
                        "Scroll: zoom\n"
                        "Canto inferior direito: tamanho\n"
                        "Segurar sobre outro: grudar/sobrepor\n"
                        "Tab: abrir o painel\n"
                        "H: ajuda"
                    ),
                }
            ],
            "links": [],
            "strokes": [],
        }

    def load(self) -> dict[str, Any]:
        if not os.path.exists(self.board_file):
            data = self.default_data()
            self.save(data)
            return data
        try:
            with open(self.board_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            base = self.default_data()
            base.update({k: v for k, v in data.items() if k in base})
            if not isinstance(base["notes"], list):
                base["notes"] = []
            if not isinstance(base["links"], list):
                base["links"] = []
            if not isinstance(base["strokes"], list):
                base["strokes"] = []
            return base
        except Exception:
            # Guarda o arquivo ilegível antes que um novo salvamento o substitua
            backup = f"{self.board_file}.corrompido-{time.strftime('%Y%m%d-%H%M%S')}"
            os.replace(self.board_file, backup)
            return self.default_data()

    def save(self, data: dict[str, Any]) -> None:
        payload = json.dumps(data, indent=2, ensure_ascii=False)
        self._write_atomic(self.board_file, payload)