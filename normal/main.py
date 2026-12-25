import os
import sys
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from pynput import keyboard
from config import BoardConfig
from overlay_window import UmbraBoardWindow
from storage import BoardStorage


class HotkeyBridge(QObject):
    toggle_signal = Signal()


def resource_path(relative: str) -> str:
    # No .exe os arquivos embutidos ficam na pasta temporária do PyInstaller
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(QIcon(resource_path(os.path.join("assets", "umbra.ico"))))

    config = BoardConfig()
    storage = BoardStorage(config.boards_dir, config.active_board)
    window = UmbraBoardWindow(config, storage)

    bridge = HotkeyBridge()
    bridge.toggle_signal.connect(window.toggle_overlay)

    def shutdown() -> None:
        window.save_now()
        listener.stop()
        app.quit()

    window.quit_requested.connect(shutdown)

    listener = keyboard.GlobalHotKeys({config.hotkey: bridge.toggle_signal.emit})
    listener.start()

    window.show_overlay()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()