import tkinter as tk
from pynput import keyboard
from config import CONFIG
from overlay_ui import OverlayWindow
from storage import NoteStorage


def start_hotkey_listener(root: tk.Tk, overlay: OverlayWindow, hotkey: str) -> keyboard.GlobalHotKeys:
    def on_activate() -> None:
        root.after(0, overlay.toggle)

    listener = keyboard.GlobalHotKeys({hotkey: on_activate})
    listener.daemon = True
    listener.start()
    return listener


def main() -> None:
    root = tk.Tk()
    storage = NoteStorage(CONFIG.notes_dir)
    listener_holder: list[keyboard.GlobalHotKeys] = []

    def _finish_quit() -> None:
        if listener_holder:
            try:
                listener_holder[0].stop()
            except Exception:
                pass
        try:
            root.quit()
        except tk.TclError:
            pass
        try:
            root.destroy()
        except tk.TclError:
            pass

    def request_quit() -> None:
        root.after(0, _finish_quit)

    overlay = OverlayWindow(
        root=root,
        config=CONFIG,
        storage=storage,
        on_quit=request_quit,
    )
    listener = start_hotkey_listener(root=root, overlay=overlay, hotkey=CONFIG.hotkey)
    listener_holder.append(listener)

    try:
        root.mainloop()
    finally:
        try:
            listener.stop()
        except Exception:
            pass


if __name__ == "__main__":
    main()