#!/usr/bin/env python3
"""Plastic Player — музыкальный плеер с темами, GIF-фоном и GIF-обложками плейлистов"""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gst', '1.0')
gi.require_version('GdkPixbuf', '2.0')

from gi.repository import Gtk, Gst, GLib, GdkPixbuf, Gdk
import os
import json
from datetime import datetime

Gst.init(None)

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "plastic-player")
PLAYLISTS_DIR = os.path.join(CONFIG_DIR, "playlists")
LIBRARY_FILE = os.path.join(CONFIG_DIR, "library.json")
PROFILE_FILE = os.path.join(CONFIG_DIR, "profile.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")

ANIM_EXT = ('.gif', '.webp', '.apng')


def now_timeval():
    """Текущее время как GLib.TimeVal (совместимо со всеми версиями PyGObject)"""
    us = GLib.get_real_time()  # микросекунды, int, без deprecated-warning
    tv = GLib.TimeVal()
    tv.tv_sec = us // 1_000_000
    tv.tv_usec = us % 1_000_000
    return tv


def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def rgb_to_hex(r, g, b):
    return '#{:02x}{:02x}{:02x}'.format(int(r * 255), int(g * 255), int(b * 255))


def generate_theme_css(base_color, theme_type="dark"):
    r, g, b = hex_to_rgb(base_color)
    dark_hex = rgb_to_hex(max(0, r - 0.3), max(0, g - 0.3), max(0, b - 0.3))
    light_hex = rgb_to_hex(min(1, r + 0.2), min(1, g + 0.2), min(1, b + 0.2))
    highlight_hex = rgb_to_hex(min(1, r + 0.4), min(1, g + 0.4), min(1, b + 0.4))
    base_hex = base_color

    transparent_base = """
    window, notebook, notebook > header, notebook > stack, scrolledwindow,
    viewport, frame, box, listbox, separator, popover {
        background-color: transparent;
    }
    """

    if theme_type == "neon":
        text = light_hex
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(18, 18, 20, 0.8);
            color: {text}; border: none; border-radius: 8px 8px 0 0;
            margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {base_hex}30; color: {highlight_hex};
            border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {base_hex}15; }}
        .glass-panel {{
            background-color: rgba(18, 18, 20, 0.85);
            border-radius: 16px; padding: 10px;
            border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {base_hex}10; border: 1px solid {base_hex}50;
            border-radius: 6px; color: {text};
        }}
        button:hover {{ background-color: {base_hex}25; border-color: {base_hex}; }}
        button:active {{ background-color: {base_hex}40; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; }}
        listbox row {{ padding: 8px; border-radius: 6px; margin-bottom: 2px; }}
        listbox row:selected {{ background-color: {base_hex}20; color: {text}; border-left: 3px solid {base_hex}; }}
        label {{ color: {text}; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid {base_hex}30; border-radius: 6px; color: {text}; }}
        """
    elif theme_type == "retro":
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: #5d4037; font-family: 'Courier New', monospace; }}
        notebook > header > tabs > tab {{
            background-color: rgba(244, 236, 216, 0.9);
            color: #5d4037; border: 2px solid #5d4037; border-radius: 0;
            margin: 0 2px; padding: 8px 16px; font-family: 'Courier New', monospace;
        }}
        notebook > header > tabs > tab:checked {{ background-color: #5d4037; color: #f4ecd8; }}
        notebook > header > tabs > tab:hover {{ background-color: rgba(93, 64, 55, 0.3); }}
        .glass-panel {{ background-color: rgba(244, 236, 216, 0.95); border-radius: 0; border: 2px solid #5d4037; }}
        button {{ background-color: rgba(93, 64, 55, 0.2); border: 2px solid #5d4037; border-radius: 0; font-family: 'Courier New', monospace; color: #5d4037; }}
        button:hover {{ background-color: rgba(93, 64, 55, 0.4); }}
        scale trough {{ background-color: rgba(93, 64, 55, 0.3); border: 1px solid #5d4037; }}
        scale highlight {{ background-color: {base_hex}; }}
        listbox row:selected {{ background-color: #5d4037; color: #f4ecd8; }}
        label {{ color: #5d4037; }}
        entry {{ background-color: rgba(93, 64, 55, 0.1); border: 2px solid #5d4037; border-radius: 0; color: #5d4037; font-family: 'Courier New', monospace; }}
        """
    else:  # dark
        text = "#cdd6f4"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(30, 30, 46, 0.9);
            color: {text}; border: none; border-radius: 8px 8px 0 0;
            margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {base_hex}30; color: {highlight_hex};
            border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {base_hex}15; }}
        .glass-panel {{
            background-color: rgba(30, 30, 46, 0.95);
            border-radius: 16px; padding: 10px;
            border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {dark_hex}30; border: none; border-radius: 8px;
            padding: 8px 16px; font-weight: bold; color: {text};
        }}
        button:hover {{ background-color: {light_hex}30; }}
        button:active {{ background-color: {base_hex}40; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; }}
        listbox row {{ padding: 8px; border-radius: 6px; }}
        listbox row:selected {{ background-color: {base_hex}40; color: {text}; }}
        label.title {{ font-size: 18px; font-weight: bold; color: {highlight_hex}; }}
        label {{ color: {text}; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 6px; color: {text}; }}
        """
    return css


class GifAnimator:
    """Универсальная GIF-анимация для Gtk.Picture через итератор GdkPixbuf.
    Итератор сам листает кадры методом advance() — ничего собирать не нужно."""

    def __init__(self, picture, size=None):
        self.picture = picture
        self.size = size          # (w, h) для масштабирования, None = оригинал
        self.source_id = None
        self.anim = None
        self.it = None

    def stop(self):
        if self.source_id:
            GLib.source_remove(self.source_id)
        self.source_id = None
        self.anim = None
        self.it = None

    def show_file(self, path):
        """Показывает картинку или запускает GIF. True при успехе."""
        self.stop()
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext in ANIM_EXT:
                anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
                if anim and not anim.is_static_image():
                    self.anim = anim
                    self.it = anim.get_iter(now_timeval())
                    self._render()
                    self.source_id = GLib.timeout_add(40, self._tick)
                    return True
                if anim:
                    self._set_pixbuf(anim.get_static_image())
                    return True
            if self.size:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    path, self.size[0], self.size[1], True)
                self._set_pixbuf(pb)
            else:
                self.picture.set_paintable(Gdk.Texture.new_from_filename(path))
            return True
        except Exception as e:
            print(f"Не удалось загрузить изображение {path}: {e}")
            return False

    def _tick(self):
        if not self.it:
            self.source_id = None
            return False
        try:
            self.it.advance(now_timeval())
            self._render()
            return True
        except Exception as e:
            print(f"Ошибка анимации GIF: {e}")
            self.source_id = None
            return False

    def _render(self):
        if self.it:
            self._set_pixbuf(self.it.get_pixbuf())

    def _set_pixbuf(self, pb):
        if not pb:
            return
        if self.size:
            scaled = pb.scale_simple(self.size[0], self.size[1],
                                     GdkPixbuf.InterpType.BILINEAR)
            pb = scaled or pb
        self.picture.set_paintable(Gdk.Texture.new_for_pixbuf(pb))


class PlasticPlayer(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.plastic.player")
        self._updating = False
        self._volume_changing = False
        self.volume_element = None
        self.playlist = []
        self.current_index = -1

        self.css_provider = Gtk.CssProvider()
        self.accent_provider = Gtk.CssProvider()
        self.current_theme = "dark"
        self.accent_color = "#89b4fa"
        self.bg_image = None
        self.active_playlist = ""

        self.library = {}
        self.profile = {
            "username": "User",
            "total_plays": 0,
            "listening_time": 0,
            "created_at": datetime.now().isoformat()
        }

        self.playlists = {}
        self.playlist_names = []

        # Аниматоры создаются в build_ui, когда виджеты готовы
        self.bg_animator = None
        self.cover_animator = None

        os.makedirs(PLAYLISTS_DIR, exist_ok=True)
        self.load_settings()
        self.load_library()
        self.load_profile()

    # ==================== ЗАПУСК ====================

    def do_activate(self):
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_title("Plastic Player")
        self.window.set_default_size(1000, 700)
        self.window.set_resizable(True)

        self.player = Gst.ElementFactory.make("playbin", "player")
        audio_sink = Gst.ElementFactory.make("autoaudiosink", "audio_sink")
        volume_elem = Gst.ElementFactory.make("volume", "volume_elem")
        volume_elem.set_property("volume", 1.0)
        audio_bin = Gst.Bin.new("audio_bin")
        audio_bin.add(volume_elem)
        audio_bin.add(audio_sink)
        volume_elem.link(audio_sink)
        ghost_pad = Gst.GhostPad.new("sink", volume_elem.get_static_pad("sink"))
        audio_bin.add_pad(ghost_pad)
        self.player.set_property("audio-sink", audio_bin)
        self.volume_element = volume_elem

        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", self.on_eos)
        bus.connect("message::error", self.on_error)

        self.build_ui()
        self.setup_hotkeys()
        self.setup_drag_drop()
        self.load_all_playlists()

        self.apply_dynamic_theme()
        self.apply_background()

        if self.active_playlist and self.active_playlist in self.playlists:
            idx = self.playlist_names.index(self.active_playlist)
            self.playlist_dropdown.set_selected(idx)
            self.switch_playlist(self.active_playlist)

        self.window.present()
        GLib.timeout_add(500, self.update_progress)

    # ==================== ИНТЕРФЕЙС ====================

    def build_ui(self):
        self.bg_picture = Gtk.Picture()
        self.bg_picture.set_content_fit(Gtk.ContentFit.COVER)
        self.bg_picture.set_hexpand(True)
        self.bg_picture.set_vexpand(True)
        self.bg_animator = GifAnimator(self.bg_picture)

        notebook = Gtk.Notebook()
        notebook.set_vexpand(True)
        notebook.set_hexpand(True)
        notebook.append_page(self.build_player_page(), Gtk.Label(label="🎵 Плеер"))
        notebook.append_page(self.build_library_page(), Gtk.Label(label="📚 Библиотека"))
        notebook.append_page(self.build_profile_page(), Gtk.Label(label="👤 Профиль"))
        notebook.append_page(self.build_settings_page(), Gtk.Label(label="⚙️ Настройки"))

        overlay = Gtk.Overlay()
        overlay.set_child(self.bg_picture)
        overlay.add_overlay(notebook)
        self.window.set_child(overlay)

    def build_player_page(self):
        main_scroll = Gtk.ScrolledWindow()
        main_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        for m in ("top", "bottom", "start", "end"):
            getattr(main_box, f"set_margin_{m}")(20)
        main_box.set_vexpand(True)
        main_box.set_hexpand(True)

        # --- Левая панель ---
        playlist_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        playlist_box.set_size_request(280, -1)
        playlist_box.add_css_class("glass-panel")

        self.playlist_dropdown = Gtk.DropDown.new(Gtk.StringList.new([]), None)
        self.playlist_dropdown.connect("notify::selected-item", self.on_playlist_changed)
        playlist_box.append(self.playlist_dropdown)

        btn_new_pl = Gtk.Button(label="➕ Новый плейлист")
        btn_new_pl.connect("clicked", self.on_new_playlist)
        playlist_box.append(btn_new_pl)

        pl_cover_btn = Gtk.Button(label="🖼️ Обложка плейлиста")
        pl_cover_btn.connect("clicked", self.on_set_playlist_cover)
        playlist_box.append(pl_cover_btn)

        pl_cover_clear = Gtk.Button(label="✖ Убрать обложку")
        pl_cover_clear.connect("clicked", self.on_clear_playlist_cover)
        playlist_box.append(pl_cover_clear)

        header = Gtk.Label(label="📋 Треки")
        header.set_halign(Gtk.Align.START)
        playlist_box.append(header)

        self.playlist_list = Gtk.ListBox()
        self.playlist_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.playlist_list.connect("row-activated", self.on_track_activated)
        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self.playlist_list)
        scroll.set_vexpand(True)
        playlist_box.append(scroll)

        row1 = Gtk.Box(spacing=5)
        add_btn = Gtk.Button(label="➕ Треки")
        add_btn.connect("clicked", self.on_add_files)
        row1.append(add_btn)
        m3u_btn = Gtk.Button(label="📂 M3U")
        m3u_btn.connect("clicked", self.on_open_m3u)
        row1.append(m3u_btn)
        playlist_box.append(row1)

        row2 = Gtk.Box(spacing=5)
        remove_btn = Gtk.Button(label="🗑 Удалить")
        remove_btn.connect("clicked", self.on_remove_track)
        row2.append(remove_btn)
        save_btn = Gtk.Button(label="💾 Сохранить")
        save_btn.connect("clicked", self.on_save_current_playlist)
        row2.append(save_btn)
        playlist_box.append(row2)

        main_box.append(playlist_box)

        # --- Правая панель ---
        control_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        control_box.set_hexpand(True)
        control_box.set_vexpand(True)
        control_box.add_css_class("glass-panel")

        self.cover_image = Gtk.Picture()
        self.cover_image.set_size_request(200, 200)
        self.cover_image.set_halign(Gtk.Align.CENTER)
        self.cover_image.set_valign(Gtk.Align.CENTER)
        self.cover_image.set_content_fit(Gtk.ContentFit.COVER)
        self.cover_animator = GifAnimator(self.cover_image, size=(200, 200))
        self.show_cover_placeholder()
        control_box.append(self.cover_image)

        self.title_label = Gtk.Label(label="Нет выбранного трека")
        self.title_label.set_halign(Gtk.Align.CENTER)
        self.title_label.set_wrap(True)
        control_box.append(self.title_label)

        self.progress = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.progress.set_value(0)
        self.progress.set_hexpand(True)
        self.progress.connect("value-changed", self.on_progress_changed)
        control_box.append(self.progress)

        self.time_label = Gtk.Label(label="0:00 / 0:00")
        self.time_label.set_halign(Gtk.Align.CENTER)
        control_box.append(self.time_label)

        controls = Gtk.Box(spacing=10)
        controls.set_halign(Gtk.Align.CENTER)
        for label, cb in (("⏮", self.on_prev), ("▶", self.on_play),
                          ("⏸", self.on_pause), ("⏹", self.on_stop),
                          ("⏭", self.on_next)):
            b = Gtk.Button(label=label)
            b.connect("clicked", cb)
            controls.append(b)
        control_box.append(controls)

        vol_box = Gtk.Box(spacing=10)
        vol_box.set_halign(Gtk.Align.CENTER)
        vol_box.append(Gtk.Label(label="Громкость:"))
        self.volume_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 2.0, 0.05)
        self.volume_scale.set_value(1.0)
        self.volume_scale.set_size_request(150, -1)
        self.volume_scale.set_can_focus(False)
        self.volume_scale.connect("value-changed", self.on_volume_changed)
        vol_box.append(self.volume_scale)
        control_box.append(vol_box)

        self.playlist_info = Gtk.Label(label="Треков: 0")
        self.playlist_info.set_halign(Gtk.Align.CENTER)
        control_box.append(self.playlist_info)

        main_box.append(control_box)
        main_scroll.set_child(main_box)
        return main_scroll

    def build_library_page(self):
        lib_scroll = Gtk.ScrolledWindow()
        lib_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        lib_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(lib_box, f"set_margin_{m}")(20)
        lib_box.add_css_class("glass-panel")

        header = Gtk.Label(label="📚 Моя библиотека")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        lib_box.append(header)

        search_box = Gtk.Box(spacing=5)
        self.lib_search = Gtk.Entry()
        self.lib_search.set_placeholder_text("Поиск треков...")
        self.lib_search.set_hexpand(True)
        self.lib_search.connect("changed", self.on_library_search)
        search_box.append(self.lib_search)
        add_btn = Gtk.Button(label="➕ Добавить файлы")
        add_btn.connect("clicked", self.on_add_to_library)
        search_box.append(add_btn)
        lib_box.append(search_box)

        self.library_list = Gtk.ListBox()
        self.library_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.library_list.connect("row-activated", self.on_library_track_activated)
        inner = Gtk.ScrolledWindow()
        inner.set_child(self.library_list)
        inner.set_vexpand(True)
        lib_box.append(inner)

        self.library_info = Gtk.Label(label="Треков в библиотеке: 0")
        self.library_info.set_halign(Gtk.Align.CENTER)
        lib_box.append(self.library_info)

        self.refresh_library_view()
        lib_scroll.set_child(lib_box)
        return lib_scroll

    def build_profile_page(self):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(20)
        box.add_css_class("glass-panel")

        header = Gtk.Label(label="👤 Мой профиль")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        box.append(header)

        name_box = Gtk.Box(spacing=10)
        name_box.append(Gtk.Label(label="Имя:"))
        self.username_entry = Gtk.Entry()
        self.username_entry.set_text(self.profile.get("username", "User"))
        self.username_entry.set_hexpand(True)
        self.username_entry.connect("changed", self.on_username_changed)
        name_box.append(self.username_entry)
        box.append(name_box)

        self.stats_labels = []
        for _ in range(4):
            lbl = Gtk.Label()
            lbl.set_halign(Gtk.Align.START)
            box.append(lbl)
            self.stats_labels.append(lbl)
        self.refresh_stats_view()

        reset_btn = Gtk.Button(label="🔄 Сбросить статистику")
        reset_btn.connect("clicked", self.on_reset_stats)
        box.append(reset_btn)

        scroll.set_child(box)
        return scroll

    def build_settings_page(self):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(20)
        box.add_css_class("glass-panel")

        header = Gtk.Label(label="⚙️ Настройки интерфейса")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        box.append(header)

        accent_box = Gtk.Box(spacing=10)
        accent_box.append(Gtk.Label(label="✨ Акцентный цвет:"))
        self.accent_btn = Gtk.Button()
        self.accent_btn.add_css_class("accent-button")
        self.update_accent_button_color()
        self.accent_btn.connect("clicked", self.on_choose_accent_color)
        accent_box.append(self.accent_btn)
        box.append(accent_box)

        theme_box = Gtk.Box(spacing=10)
        theme_box.append(Gtk.Label(label="🎨 Тема оформления:"))
        themes = ["dark", "neon", "retro"]
        self.theme_dropdown = Gtk.DropDown.new(Gtk.StringList.new(themes), None)
        self.theme_dropdown.set_selected(
            themes.index(self.current_theme) if self.current_theme in themes else 0)
        self.theme_dropdown.connect("notify::selected-item", self.on_theme_dropdown_changed)
        theme_box.append(self.theme_dropdown)
        box.append(theme_box)

        bg_box = Gtk.Box(spacing=10)
        bg_box.append(Gtk.Label(label="🖼️ Фон (GIF/IMG):"))
        bg_btn = Gtk.Button(label="Выбрать файл")
        bg_btn.connect("clicked", self.on_choose_bg)
        bg_box.append(bg_btn)
        box.append(bg_box)

        self.bg_info_label = Gtk.Label(label="Фон не установлен")
        self.bg_info_label.set_halign(Gtk.Align.START)
        box.append(self.bg_info_label)

        reset_bg = Gtk.Button(label="🗑️ Убрать фон")
        reset_bg.connect("clicked", self.on_reset_bg)
        box.append(reset_bg)

        scroll.set_child(box)
        return scroll

    # ==================== БИБЛИОТЕКА ====================

    def load_library(self):
        try:
            if os.path.exists(LIBRARY_FILE):
                with open(LIBRARY_FILE, 'r') as f:
                    self.library = json.load(f)
        except Exception as e:
            print(f"Ошибка загрузки библиотеки: {e}")
            self.library = {}

    def save_library(self):
        try:
            with open(LIBRARY_FILE, 'w') as f:
                json.dump(self.library, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения библиотеки: {e}")

    def add_to_library(self, track_path):
        if track_path not in self.library:
            self.library[track_path] = {
                "plays": 0,
                "last_played": None,
                "added_at": datetime.now().isoformat()
            }
            self.save_library()
            if hasattr(self, 'library_list'):
                self.refresh_library_view()

    def refresh_library_view(self):
        while self.library_list.get_first_child():
            self.library_list.remove(self.library_list.get_first_child())
        query = self.lib_search.get_text().lower() if hasattr(self, 'lib_search') else ""
        shown = 0
        for path, info in sorted(self.library.items()):
            if not os.path.isfile(path):
                continue
            name = os.path.basename(path)
            if query and query not in name.lower():
                continue
            label = Gtk.Label(label=f"{name} ({info.get('plays', 0)} просл.)",
                              halign=Gtk.Align.START,
                              margin_top=5, margin_bottom=5, margin_start=5)
            row = Gtk.ListBoxRow()
            row.set_child(label)
            row.file_path = path
            self.library_list.append(row)
            shown += 1
        self.library_info.set_label(f"Треков в библиотеке: {shown}")

    def on_library_search(self, entry):
        self.refresh_library_view()

    def on_library_track_activated(self, listbox, row):
        path = row.file_path
        if os.path.isfile(path):
            if path not in self.playlist:
                self.add_track_row(path)
            self.play_index(self.playlist.index(path))

    def on_add_to_library(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить в библиотеку")
        flt = Gtk.FileFilter()
        flt.set_name("Аудио файлы")
        flt.add_mime_type("audio/*")
        dialog.set_default_filter(flt)
        dialog.open_multiple(self.window, None, self.on_library_files_selected)

    def on_library_files_selected(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
            added = 0
            for file in files or []:
                path = file.get_path()
                if path and os.path.isfile(path):
                    self.add_to_library(path)
                    added += 1
            self.refresh_library_view()
            print(f"✅ Добавлено {added} треков в библиотеку")
        except Exception:
            pass  # диалог закрыт пользователем

    # ==================== ПРОФИЛЬ ====================

    def load_profile(self):
        try:
            if os.path.exists(PROFILE_FILE):
                with open(PROFILE_FILE, 'r') as f:
                    self.profile.update(json.load(f))
        except Exception as e:
            print(f"Ошибка загрузки профиля: {e}")

    def save_profile(self):
        try:
            with open(PROFILE_FILE, 'w') as f:
                json.dump(self.profile, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения профиля: {e}")

    def refresh_stats_view(self):
        t = self.profile.get("listening_time", 0)
        stats = [
            f"🎵 Всего прослушиваний: {self.profile.get('total_plays', 0)}",
            f"⏱️ Время прослушивания: {t // 3600}ч {(t % 3600) // 60}мин",
            f"📅 Дата регистрации: {self.profile.get('created_at', 'N/A')[:10]}",
            f"🎶 Треков в библиотеке: {len(self.library)}"
        ]
        for lbl, text in zip(self.stats_labels, stats):
            lbl.set_label(text)

    def update_play_stats(self, track_path):
        self.add_to_library(track_path)
        if track_path in self.library:
            self.library[track_path]["plays"] = self.library[track_path].get("plays", 0) + 1
            self.library[track_path]["last_played"] = datetime.now().isoformat()
            self.save_library()
        self.profile["total_plays"] = self.profile.get("total_plays", 0) + 1
        self.save_profile()
        if hasattr(self, 'library_list'):
            self.refresh_library_view()
        if hasattr(self, 'stats_labels'):
            self.refresh_stats_view()

    def on_username_changed(self, entry):
        self.profile["username"] = entry.get_text()
        self.save_profile()

    def on_reset_stats(self, button):
        self.profile["total_plays"] = 0
        self.profile["listening_time"] = 0
        self.save_profile()
        for path in self.library:
            self.library[path]["plays"] = 0
            self.library[path]["last_played"] = None
        self.save_library()
        self.refresh_library_view()
        self.refresh_stats_view()
        print("✅ Статистика сброшена")

    # ==================== ФОН И ТЕМЫ ====================

    def image_dialog(self, title, callback):
        dialog = Gtk.FileDialog()
        dialog.set_title(title)
        flt = Gtk.FileFilter()
        flt.set_name("Изображения и GIF")
        flt.add_mime_type("image/*")
        for pat in ("*.gif", "*.webp", "*.apng", "*.png", "*.jpg", "*.jpeg"):
            flt.add_pattern(pat)
        dialog.set_default_filter(flt)
        dialog.open(self.window, None, callback)

    def on_choose_bg(self, button):
        self.image_dialog("Выберите фон (GIF/IMG)", self.on_bg_selected)

    def on_bg_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                self.bg_image = file.get_path()
                self.apply_background()
                self.save_settings()
                print(f"✅ Фон установлен: {os.path.basename(self.bg_image)}")
        except Exception:
            pass  # диалог закрыт

    def on_reset_bg(self, button):
        self.bg_image = None
        self.apply_background()
        self.save_settings()
        print("✅ Фон сброшен")

    def set_solid_background(self):
        colors = {"dark": "#1e1e2e", "neon": "#121214", "retro": "#f4ecd8"}
        color_hex = colors.get(self.current_theme, "#1e1e2e").lstrip('#')
        pixel = (int(color_hex, 16) << 8) | 0xFF
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 8, 8)
        pixbuf.fill(pixel)
        self.bg_picture.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

    def apply_background(self):
        self.bg_animator.stop()
        if not self.bg_image or not os.path.exists(self.bg_image):
            self.set_solid_background()
            if hasattr(self, 'bg_info_label'):
                self.bg_info_label.set_label("Фон не установлен (заливка цветом темы)")
            return
        if self.bg_animator.show_file(self.bg_image):
            if hasattr(self, 'bg_info_label'):
                self.bg_info_label.set_label(f"Текущий фон: {os.path.basename(self.bg_image)}")
        else:
            self.set_solid_background()

    def update_accent_button_color(self):
        css = (f".accent-button {{ background-color: {self.accent_color}; "
               f"border-radius: 50%; min-width: 24px; min-height: 24px; }}")
        self.accent_provider.load_from_data(css.encode())
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display, self.accent_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

    def apply_dynamic_theme(self):
        css = generate_theme_css(self.accent_color, self.current_theme)
        self.css_provider.load_from_data(css.encode())
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display, self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def on_theme_dropdown_changed(self, dropdown, pspec):
        themes = ["dark", "neon", "retro"]
        selected = dropdown.get_selected()
        if 0 <= selected < len(themes):
            self.current_theme = themes[selected]
            self.apply_dynamic_theme()
            self.apply_background()
            self.save_settings()

    def on_choose_accent_color(self, button):
        dialog = Gtk.ColorDialog()
        dialog.set_title("Выберите акцентный цвет")
        rgba = Gdk.RGBA()
        rgba.parse(self.accent_color)
        dialog.choose_rgba(self.window, rgba, None, self.on_color_selected)

    def on_color_selected(self, dialog, result):
        try:
            rgba = dialog.choose_rgba_finish(result)
            if rgba:
                self.accent_color = "#{:02x}{:02x}{:02x}".format(
                    int(rgba.red * 255), int(rgba.green * 255), int(rgba.blue * 255))
                self.update_accent_button_color()
                self.apply_dynamic_theme()
                self.save_settings()
        except Exception:
            pass  # диалог закрыт

    # ==================== ОБЛОЖКИ ====================

    def show_cover_placeholder(self):
        self.cover_animator.stop()
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 200, 200)
        pixbuf.fill(0x404040FF)
        self.cover_image.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

    def update_cover(self, track_path=None):
        self.cover_animator.stop()
        cover = None
        if self.active_playlist:
            pl_cover = self.get_playlist_cover(self.active_playlist)
            if pl_cover and os.path.exists(pl_cover):
                cover = pl_cover
        if not cover and track_path:
            cover = self.find_cover_for_track(track_path)
        if cover and self.cover_animator.show_file(cover):
            return
        self.show_cover_placeholder()

    def get_playlist_cover(self, playlist_name):
        try:
            path = os.path.join(PLAYLISTS_DIR, f"{playlist_name}_cover.txt")
            if os.path.exists(path):
                with open(path, 'r') as f:
                    return f.read().strip()
        except Exception:
            pass
        return None

    def on_set_playlist_cover(self, button):
        if not self.active_playlist:
            print("Сначала выберите или создайте плейлист")
            return
        self.image_dialog("Обложка плейлиста (GIF/IMG)", self.on_playlist_cover_selected)

    def on_playlist_cover_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file and self.active_playlist:
                path = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}_cover.txt")
                with open(path, 'w') as f:
                    f.write(file.get_path())
                self.update_cover()
                print(f"✅ Обложка плейлиста '{self.active_playlist}' установлена")
        except Exception:
            pass  # диалог закрыт

    def on_clear_playlist_cover(self, button):
        if not self.active_playlist:
            return
        path = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}_cover.txt")
        if os.path.exists(path):
            os.remove(path)
        self.update_cover()
        print("✅ Обложка плейлиста удалена")

    def find_cover_for_track(self, track_path):
        folder = os.path.dirname(track_path)
        if not folder:
            return None
        for name in ("cover.jpg", "cover.png", "folder.jpg", "folder.png",
                     "front.jpg", "front.png", "Cover.jpg", "Cover.png",
                     "Folder.jpg", "Folder.png", "Front.jpg", "Front.png",
                     "COVER.jpg", "COVER.png", "cover.gif", "folder.gif"):
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                return path
        return None

    # ==================== НАСТРОЙКИ / ПЛЕЙЛИСТЫ ====================

    def load_settings(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r') as f:
                    s = json.load(f)
                    self.active_playlist = s.get("active_playlist", "")
                    self.current_theme = s.get("theme", "dark")
                    self.accent_color = s.get("accent_color", "#89b4fa")
                    self.bg_image = s.get("bg_image", None)
        except Exception as e:
            print(f"Ошибка загрузки настроек: {e}")

    def save_settings(self):
        try:
            with open(SETTINGS_FILE, 'w') as f:
                json.dump({
                    "active_playlist": self.active_playlist,
                    "theme": self.current_theme,
                    "accent_color": self.accent_color,
                    "bg_image": self.bg_image
                }, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения настроек: {e}")

    def load_all_playlists(self):
        self.playlists = {}
        self.playlist_names = []
        for filename in sorted(os.listdir(PLAYLISTS_DIR)):
            if filename.endswith(".json"):
                name = filename[:-5]
                try:
                    with open(os.path.join(PLAYLISTS_DIR, filename), 'r') as f:
                        data = json.load(f)
                        # поддержка старого формата-словаря {"tracks": [...]}
                        tracks = data.get("tracks", []) if isinstance(data, dict) else data
                        self.playlists[name] = tracks
                        self.playlist_names.append(name)
                except Exception as e:
                    print(f"Ошибка загрузки плейлиста {name}: {e}")
        self.playlist_dropdown.set_model(Gtk.StringList.new(self.playlist_names))

    def on_playlist_changed(self, dropdown, pspec):
        selected = dropdown.get_selected()
        if 0 <= selected < len(self.playlist_names):
            self.switch_playlist(self.playlist_names[selected])

    def add_track_row(self, path):
        self.playlist.append(path)
        label = Gtk.Label(label=os.path.basename(path), halign=Gtk.Align.START,
                          margin_top=5, margin_bottom=5, margin_start=5)
        label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        row = Gtk.ListBoxRow()
        row.set_child(label)
        row.file_path = path
        self.playlist_list.append(row)
        self.update_playlist_info()

    def switch_playlist(self, name):
        if name not in self.playlists:
            return
        self.player.set_state(Gst.State.NULL)
        self.current_index = -1
        self.title_label.set_label("Нет выбранного трека")
        self.playlist.clear()
        while self.playlist_list.get_first_child():
            self.playlist_list.remove(self.playlist_list.get_first_child())
        for path in self.playlists[name]:
            if os.path.isfile(path):
                self.add_track_row(path)
        self.active_playlist = name
        self.update_cover()
        self.save_settings()

    def on_new_playlist(self, button):
        win = Gtk.Window(transient_for=self.window, modal=True)
        win.set_title("Новый плейлист")
        win.set_default_size(300, 100)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(10)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Название плейлиста...")
        box.append(entry)
        btns = Gtk.Box(spacing=5)
        btn_ok = Gtk.Button(label="Создать")
        btn_cancel = Gtk.Button(label="Отмена")
        btns.append(btn_ok)
        btns.append(btn_cancel)
        box.append(btns)
        win.set_child(box)

        def create_pl(*_):
            name = entry.get_text().strip()
            if name and name not in self.playlists:
                self.playlists[name] = []
                self.playlist_names.append(name)
                self.playlist_dropdown.set_model(Gtk.StringList.new(self.playlist_names))
                self.playlist_dropdown.set_selected(len(self.playlist_names) - 1)
                self.switch_playlist(name)
                self.on_save_current_playlist(None)
            win.destroy()

        btn_ok.connect("clicked", create_pl)
        btn_cancel.connect("clicked", lambda *_: win.destroy())
        entry.connect("activate", create_pl)
        win.present()

    def on_save_current_playlist(self, button):
        if not self.active_playlist:
            print("Сначала создайте или выберите плейлист")
            return
        filepath = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}.json")
        try:
            with open(filepath, 'w') as f:
                json.dump(self.playlist, f, ensure_ascii=False, indent=2)
            self.playlists[self.active_playlist] = list(self.playlist)
            print(f"Плейлист '{self.active_playlist}' сохранён ({len(self.playlist)} треков)")
        except Exception as e:
            print(f"Ошибка сохранения: {e}")

    # ==================== ГОРЯЧИЕ КЛАВИШИ ====================

    def setup_hotkeys(self):
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.LOCAL)
        self.window.add_controller(controller)
        shortcuts = [
            ("space", lambda *_: self.toggle_play()),
            ("<Control>o", lambda *_: self.on_add_files(None)),
            ("<Control>m", lambda *_: self.on_open_m3u(None)),
            ("<Control>s", lambda *_: self.on_save_current_playlist(None)),
            ("Right", lambda *_: self.seek_forward()),
            ("Left", lambda *_: self.seek_backward()),
            ("Up", lambda *_: self.change_volume(0.05)),
            ("Down", lambda *_: self.change_volume(-0.05)),
            ("Delete", lambda *_: self.on_remove_track(None)),
            ("n", lambda *_: self.on_next(None)),
            ("p", lambda *_: self.on_prev(None)),
        ]
        for key, cb in shortcuts:
            controller.add_shortcut(Gtk.Shortcut.new(
                trigger=Gtk.ShortcutTrigger.parse_string(key),
                action=Gtk.CallbackAction.new(cb)))

    def toggle_play(self):
        state = self.player.get_state(0)[1]
        if state == Gst.State.PLAYING:
            self.player.set_state(Gst.State.PAUSED)
        elif self.playlist and self.current_index == -1:
            self.play_index(0)
        else:
            self.player.set_state(Gst.State.PLAYING)

    def seek_forward(self):
        try:
            duration = self.player.query_duration(Gst.Format.TIME)[1]
            position = self.player.query_position(Gst.Format.TIME)[1]
            new_pos = min(position + 10 * Gst.SECOND, duration)
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception:
            pass

    def seek_backward(self):
        try:
            position = self.player.query_position(Gst.Format.TIME)[1]
            new_pos = max(position - 10 * Gst.SECOND, 0)
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception:
            pass

    def change_volume(self, delta):
        if self.volume_element:
            current = self.volume_element.get_property("volume")
            new_vol = max(0.0, min(2.0, current + delta))
            self.volume_element.set_property("volume", new_vol)
            self._volume_changing = True
            self.volume_scale.set_value(new_vol)
            self._volume_changing = False

    # ==================== DRAG & DROP ====================

    def setup_drag_drop(self):
        drop_target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_target.connect("drop", self.on_file_drop)
        self.window.add_controller(drop_target)

    def on_file_drop(self, target, value, x, y):
        try:
            added = 0
            for gfile in value:
                path = gfile.get_path()
                if path and os.path.isfile(path) and path not in self.playlist:
                    ext = os.path.splitext(path)[1].lower()
                    if ext in ('.mp3', '.flac', '.ogg', '.wav', '.m4a', '.opus'):
                        self.add_track_row(path)
                        self.add_to_library(path)
                        added += 1
            if added and self.current_index == -1:
                self.play_index(len(self.playlist) - added)
        except Exception as e:
            print(f"Ошибка при перетаскивании: {e}")

    # ==================== ФАЙЛЫ И M3U ====================

    def on_add_files(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить аудиофайлы")
        flt = Gtk.FileFilter()
        flt.set_name("Аудио файлы")
        flt.add_mime_type("audio/*")
        dialog.set_default_filter(flt)
        dialog.open_multiple(self.window, None, self.on_files_selected)

    def on_files_selected(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
            for file in files or []:
                path = file.get_path()
                if path and path not in self.playlist:
                    self.add_track_row(path)
                    self.add_to_library(path)
            if self.current_index == -1 and self.playlist:
                self.play_index(0)
        except Exception:
            pass  # диалог закрыт

    def on_open_m3u(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Открыть плейлист M3U")
        flt = Gtk.FileFilter()
        flt.set_name("Плейлисты M3U (*.m3u, *.m3u8)")
        flt.add_pattern("*.m3u")
        flt.add_pattern("*.m3u8")
        dialog.set_default_filter(flt)
        dialog.open(self.window, None, self.on_m3u_selected)

    def on_m3u_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                added = self.parse_m3u(file.get_path())
                if added and self.current_index == -1 and self.playlist:
                    self.play_index(len(self.playlist) - added)
                elif not added:
                    print("В плейлисте не найдено доступных локальных треков.")
        except Exception:
            pass  # диалог закрыт

    def parse_m3u(self, m3u_path):
        m3u_dir = os.path.dirname(m3u_path)
        added = 0
        try:
            with open(m3u_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    path = line if os.path.isabs(line) else os.path.join(m3u_dir, line)
                    if os.path.isfile(path) and path not in self.playlist:
                        self.add_track_row(path)
                        self.add_to_library(path)
                        added += 1
        except Exception as e:
            print(f"Ошибка чтения файла {m3u_path}: {e}")
        return added

    def on_remove_track(self, button):
        row = self.playlist_list.get_selected_row()
        if row is None:
            return
        index = row.get_index()
        if 0 <= index < len(self.playlist):
            if index == self.current_index:
                self.player.set_state(Gst.State.NULL)
                self.title_label.set_label("Нет выбранного трека")
                self.current_index = -1
                self.update_cover()
            self.playlist.pop(index)
            self.playlist_list.remove(row)
            self.update_playlist_info()
            if index < self.current_index:
                self.current_index -= 1

    # ==================== ВОСПРОИЗВЕДЕНИЕ ====================

    def on_track_activated(self, listbox, row):
        index = row.get_index()
        if 0 <= index < len(self.playlist):
            self.play_index(index)

    def play_index(self, index):
        if index < 0 or index >= len(self.playlist):
            return
        path = self.playlist[index]
        if not os.path.exists(path):
            print(f"Файл не найден: {path}")
            return
        self.current_index = index
        self.player.set_state(Gst.State.NULL)
        self.player.set_property("uri", GLib.filename_to_uri(path, None))
        self.player.set_state(Gst.State.PLAYING)
        self.title_label.set_label(os.path.basename(path))
        self.update_cover(path)
        self.highlight_current_track()
        self.update_play_stats(path)

    def highlight_current_track(self):
        row = self.playlist_list.get_row_at_index(self.current_index)
        if row:
            self.playlist_list.select_row(row)

    def update_playlist_info(self):
        self.playlist_info.set_label(f"Треков: {len(self.playlist)}")

    def on_play(self, button):
        if self.playlist and self.current_index == -1:
            self.play_index(0)
        else:
            self.player.set_state(Gst.State.PLAYING)

    def on_pause(self, button):
        self.player.set_state(Gst.State.PAUSED)

    def on_stop(self, button):
        self.player.set_state(Gst.State.NULL)
        self.progress.set_value(0)
        self.time_label.set_label("0:00 / 0:00")

    def on_prev(self, button):
        if not self.playlist:
            return
        new_index = self.current_index - 1
        if new_index < 0:
            new_index = len(self.playlist) - 1
        self.play_index(new_index)

    def on_next(self, button):
        if not self.playlist:
            return
        new_index = self.current_index + 1
        if new_index >= len(self.playlist):
            new_index = 0
        self.play_index(new_index)

    def on_volume_changed(self, scale):
        if self._volume_changing:
            return
        if self.volume_element:
            self.volume_element.set_property("volume", scale.get_value())

    def update_progress(self):
        state = self.player.get_state(0)[1]
        if state == Gst.State.PLAYING:
            try:
                ok_p, position = self.player.query_position(Gst.Format.TIME)
                ok_d, duration = self.player.query_duration(Gst.Format.TIME)
                if ok_p and ok_d and duration > 0:
                    self._updating = True
                    self.progress.set_value((position / duration) * 100)
                    self._updating = False
                    self.time_label.set_label(
                        f"{self.format_time(position // Gst.SECOND)} / "
                        f"{self.format_time(duration // Gst.SECOND)}")
                    self.profile["listening_time"] = self.profile.get("listening_time", 0) + 1
                    if self.profile["listening_time"] % 60 == 0:
                        self.save_profile()
                        if hasattr(self, 'stats_labels'):
                            self.refresh_stats_view()
            except Exception:
                pass
        return True

    def format_time(self, seconds):
        return f"{seconds // 60}:{seconds % 60:02d}"

    def on_progress_changed(self, scale):
        if self._updating:
            return
        try:
            ok, duration = self.player.query_duration(Gst.Format.TIME)
            if ok and duration > 0:
                new_pos = int((scale.get_value() / 100) * duration)
                self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception:
            pass

    def on_eos(self, bus, message):
        if self.playlist and 0 <= self.current_index < len(self.playlist) - 1:
            self.play_index(self.current_index + 1)
        else:
            self.player.set_state(Gst.State.NULL)
            self.progress.set_value(0)
            self.title_label.set_label("Плейлист завершён")

    def on_error(self, bus, message):
        err, debug = message.parse_error()
        print(f"Ошибка GStreamer: {err.message}")


if __name__ == "__main__":
    app = PlasticPlayer()
    app.run(None)