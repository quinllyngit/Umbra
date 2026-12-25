import os
import sys
import tkinter as tk
from typing import Callable, Optional
from config import BASE_DIR, UmbraConfig
from storage import NoteStorage


class OverlayWindow:
    def __init__(
        self,
        root: tk.Tk,
        config: UmbraConfig,
        storage: NoteStorage,
        on_visibility_change: Optional[Callable[[bool], None]] = None,
        on_quit: Optional[Callable[[], None]] = None,
    ):
        self.root = root
        self.config = config
        self.storage = storage
        self.on_visibility_change = on_visibility_change
        self.on_quit = on_quit

        self._save_timer: Optional[str] = None
        self._is_visible = False
        self._is_pinned = False
        self._ignore_focus_out = False
        self._switching_tab = False

        self._drag_start_x = 0
        self._drag_start_y = 0
        self._resize_start_x = 0
        self._resize_start_y = 0
        self._resize_start_w = config.width
        self._resize_start_h = config.height
        self._custom_pos: Optional[tuple[int, int]] = None

        raw_tabs, raw_active = self.storage.load_state()
        self._tabs: list[int] = sorted({int(t) for t in raw_tabs if int(t) > 0}) or [1]
        self._active_tab: int = int(raw_active) if int(raw_active) in self._tabs else self._tabs[0]
        self._tab_buttons: dict[int, tk.Button] = {}

        self._setup_window()
        self._build_widgets()
        self._bind_events()
        self._rebuild_tabs_ui()
        self._load_tab_content(self._active_tab)

    def _setup_window(self) -> None:
        self.root.title("Umbra")
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.geometry(f"{self.config.width}x{self.config.height}")
        self.root.pack_propagate(False)
        self._apply_icon()

    def _resolve_icon_path(self) -> str:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            bundled = os.path.join(sys._MEIPASS, "assets", "umbra.ico")
            if os.path.exists(bundled):
                return bundled
        return os.path.join(BASE_DIR, "assets", "umbra.ico")

    def _apply_icon(self) -> None:
        icon_path = self._resolve_icon_path()
        if not os.path.exists(icon_path):
            return
        try:
            self.root.iconbitmap(default=icon_path)
            self.root.iconbitmap(icon_path)
        except Exception:
            pass

    def _build_widgets(self) -> None:
        bg_dark = "#141416"
        bg_header = "#1C1C21"
        bg_editor = "#111114"
        fg_text = "#EAEAEA"
        fg_muted = "#9CA3AF"

        self.root.configure(bg=bg_dark)

        self.main_frame = tk.Frame(
            self.root,
            bg=bg_dark,
            highlightthickness=1,
            highlightbackground="#2C2C35",
        )
        self.main_frame.pack(fill="both", expand=True)

        self.header = tk.Frame(self.main_frame, bg=bg_header, height=30)
        self.header.pack(side="top", fill="x")
        self.header.pack_propagate(False)

        self.quit_btn = tk.Button(
            self.header,
            text="Sair",
            command=self._handle_quit,
            bg=bg_header,
            fg=fg_muted,
            activebackground="#2A181B",
            activeforeground="#FCA5A5",
            relief="flat",
            bd=0,
            padx=6,
            pady=1,
            font=("Consolas", 8),
            cursor="hand2",
        )
        self.quit_btn.pack(side="right", padx=(4, 6), pady=4)

        self.pin_btn = tk.Button(
            self.header,
            text="Fixar",
            command=self._toggle_pin,
            bg=bg_header,
            fg=fg_muted,
            activebackground="#2A2A32",
            activeforeground="#FBBF24",
            relief="flat",
            bd=0,
            padx=6,
            pady=1,
            font=("Consolas", 8),
            cursor="hand2",
        )
        self.pin_btn.pack(side="right", padx=(4, 0), pady=4)

        self.status_var = tk.StringVar(value="Salvo")
        self.status_label = tk.Label(
            self.header,
            textvariable=self.status_var,
            bg=bg_header,
            fg="#6EE7B7",
            font=("Consolas", 8),
        )
        self.status_label.pack(side="right", padx=(0, 6))

        footer = tk.Frame(self.main_frame, bg=bg_dark, height=14)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        self.resize_grip = tk.Label(
            footer,
            text="◢",
            bg=bg_dark,
            fg="#71717A",
            font=("Consolas", 9),
            cursor="size_nw_se",
        )
        self.resize_grip.pack(side="right", padx=(0, 5), pady=(0, 1))

        body = tk.Frame(self.main_frame, bg=bg_dark)
        body.pack(side="top", fill="both", expand=True, padx=6, pady=(4, 2))

        self.tabs_frame = tk.Frame(body, bg=bg_header, width=30)
        self.tabs_frame.pack(side="left", fill="y")
        self.tabs_frame.pack_propagate(False)

        self.add_tab_btn = tk.Button(
            self.tabs_frame,
            text="+",
            command=self._add_tab,
            bg="#25252C",
            fg=fg_text,
            activebackground="#34343E",
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            width=2,
            pady=2,
            font=("Consolas", 9, "bold"),
            cursor="hand2",
        )
        self.add_tab_btn.pack(side="top", pady=(4, 5), padx=3)

        editor_container = tk.Frame(body, bg=bg_editor)
        editor_container.pack(side="left", fill="both", expand=True, padx=(5, 0))

        self.text_area = tk.Text(
            editor_container,
            bg=bg_editor,
            fg=fg_text,
            insertbackground="#FBBF24",
            selectbackground="#2B3A55",
            relief="flat",
            bd=0,
            wrap="word",
            undo=True,
            font=("Consolas", 10),
            padx=6,
            pady=6,
        )
        self.text_area.pack(fill="both", expand=True)

    def _bind_events(self) -> None:
        self.header.bind("<ButtonPress-1>", self._start_drag)
        self.header.bind("<B1-Motion>", self._on_drag)

        self.resize_grip.bind("<ButtonPress-1>", self._start_resize)
        self.resize_grip.bind("<B1-Motion>", self._on_resize)

        self.text_area.bind("<KeyRelease>", self._on_text_modified)
        self.root.bind("<Escape>", lambda _e: self.hide())
        self.text_area.bind("<Escape>", lambda _e: self.hide())
        self.root.bind("<FocusOut>", self._on_focus_out)

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_start_x = event.x_root - self.root.winfo_x()
        self._drag_start_y = event.y_root - self.root.winfo_y()

    def _on_drag(self, event: tk.Event) -> None:
        x = event.x_root - self._drag_start_x
        y = event.y_root - self._drag_start_y
        self._custom_pos = (x, y)
        self.root.geometry(f"+{x}+{y}")

    def _start_resize(self, event: tk.Event) -> None:
        self._resize_start_x = event.x_root
        self._resize_start_y = event.y_root
        self._resize_start_w = self.root.winfo_width()
        self._resize_start_h = self.root.winfo_height()

    def _on_resize(self, event: tk.Event) -> None:
        new_w = max(self.config.min_width, self._resize_start_w + (event.x_root - self._resize_start_x))
        new_h = max(self.config.min_height, self._resize_start_h + (event.y_root - self._resize_start_y))
        self.root.geometry(f"{new_w}x{new_h}")

    def _toggle_pin(self) -> None:
        self._is_pinned = not self._is_pinned
        if self._is_pinned:
            self.pin_btn.configure(fg="#FBBF24", text="Fixado")
        else:
            self.pin_btn.configure(fg="#9CA3AF", text="Fixar")

    def _on_focus_out(self, _event: tk.Event) -> None:
        if self._is_pinned or self._ignore_focus_out or not self._is_visible:
            return
        self.root.after(120, self._check_focus_hide)

    def _check_focus_hide(self) -> None:
        if self._is_pinned or self._ignore_focus_out or not self._is_visible:
            return
        focused = self.root.focus_get()
        if focused is None:
            self.hide()

    def _rebuild_tabs_ui(self) -> None:
        for child in list(self.tabs_frame.winfo_children()):
            if child is not self.add_tab_btn:
                child.destroy()
        self._tab_buttons.clear()

        for tab_id in self._tabs:
            is_active = tab_id == self._active_tab
            btn = tk.Button(
                self.tabs_frame,
                text=str(tab_id),
                command=lambda tid=tab_id: self._select_tab(tid),
                bg="#32323D" if is_active else "#222229",
                fg="#FFFFFF" if is_active else "#A1A1AA",
                activebackground="#3C3C4A",
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                width=2,
                pady=2,
                font=("Consolas", 8, "bold" if is_active else "normal"),
                cursor="hand2",
            )
            btn.bind("<Button-3>", lambda _e, tid=tab_id: self._close_tab(tid))
            btn.pack(side="top", pady=(0, 3), padx=3)
            self._tab_buttons[tab_id] = btn

    def _close_tab(self, tab_id: int) -> None:
        if tab_id not in self._tabs:
            return

        if self._save_timer is not None:
            try:
                self.root.after_cancel(self._save_timer)
            except tk.TclError:
                pass
            self._save_timer = None

        self._tabs.remove(tab_id)
        try:
            self.storage.delete_tab(tab_id)
        except Exception:
            pass

        if not self._tabs:
            self._tabs = [1]
            self._active_tab = 1
            self.storage.save_tab(1, "")
            self._rebuild_tabs_ui()
            self._load_tab_content(1)
            self.storage.save_state(self._tabs, self._active_tab)
            self.text_area.focus_set()
            return

        if self._active_tab == tab_id:
            self._active_tab = self._tabs[-1]
            self._rebuild_tabs_ui()
            self._load_tab_content(self._active_tab)
        else:
            self._rebuild_tabs_ui()

        self.storage.save_state(self._tabs, self._active_tab)

    def _load_tab_content(self, tab_id: int) -> None:
        self._switching_tab = True
        try:
            content = self.storage.load_tab(tab_id)
            self.text_area.delete("1.0", "end")
            if content:
                self.text_area.insert("1.0", content)
        finally:
            self._switching_tab = False

    def _select_tab(self, tab_id: int) -> None:
        if tab_id == self._active_tab:
            return
        self.flush_save()
        self._active_tab = tab_id
        self._rebuild_tabs_ui()
        self._load_tab_content(tab_id)
        self.storage.save_state(self._tabs, self._active_tab)

    def _add_tab(self) -> None:
        self.flush_save()
        next_id = max(self._tabs, default=0) + 1
        self._tabs.append(next_id)
        self._active_tab = next_id
        self._rebuild_tabs_ui()
        self._load_tab_content(next_id)
        self.storage.save_tab(next_id, "")
        self.storage.save_state(self._tabs, self._active_tab)
        self.text_area.focus_set()

    def _on_text_modified(self, _event: Optional[tk.Event] = None) -> None:
        if self._switching_tab:
            return
        self.status_var.set("Salvando...")
        self.status_label.configure(fg="#FBBF24")
        if self._save_timer is not None:
            try:
                self.root.after_cancel(self._save_timer)
            except tk.TclError:
                pass
        self._save_timer = self.root.after(self.config.debounce_ms, self._perform_save)

    def _perform_save(self) -> None:
        self._save_timer = None
        if self._active_tab is None:
            return
        try:
            if not self.text_area.winfo_exists():
                return
            content = self.text_area.get("1.0", "end-1c")
        except tk.TclError:
            return
        self.storage.save_tab(self._active_tab, content)
        self.storage.save_state(self._tabs, self._active_tab)
        self.status_var.set("Salvo")
        self.status_label.configure(fg="#6EE7B7")

    def flush_save(self) -> None:
        if self._save_timer is not None:
            try:
                self.root.after_cancel(self._save_timer)
            except tk.TclError:
                pass
            self._save_timer = None
        self._perform_save()

    def _position_window(self) -> None:
        self.root.update_idletasks()
        if self._custom_pos is not None:
            x, y = self._custom_pos
        else:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            w = self.root.winfo_width() or self.config.width
            h = self.root.winfo_height() or self.config.height
            x = max(0, sw - w - self.config.margin_x)
            y = max(0, sh - h - self.config.margin_y)
        self.root.geometry(f"+{x}+{y}")

    def show(self) -> None:
        self._ignore_focus_out = True
        self._position_window()
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self._is_visible = True
        self.text_area.focus_set()
        self.root.after(150, self._clear_ignore_focus)
        if self.on_visibility_change:
            self.on_visibility_change(True)

    def _clear_ignore_focus(self) -> None:
        self._ignore_focus_out = False

    def hide(self) -> None:
        self.flush_save()
        self._is_visible = False
        self.root.withdraw()
        if self.on_visibility_change:
            self.on_visibility_change(False)

    def toggle(self) -> None:
        if self._is_visible:
            self.hide()
        else:
            self.show()

    def _handle_quit(self) -> None:
        self.flush_save()
        if self.on_quit:
            self.on_quit()