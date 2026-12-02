#!/usr/bin/env python3
"""Plastic Player — музыкальный плеер с Bandcamp, предпрослушиванием и прокси"""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gst', '1.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gst, GLib, GdkPixbuf, Gdk, Gio
import os
import json
import time
import threading
import urllib.request
import urllib.parse
import re
from datetime import datetime

Gst.init(None)

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "plastic-player")
PLAYLISTS_DIR = os.path.join(CONFIG_DIR, "playlists")
LIBRARY_FILE = os.path.join(CONFIG_DIR, "library.json")
PROFILE_FILE = os.path.join(CONFIG_DIR, "profile.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
DOWNLOADS_DIR = os.path.join(os.path.expanduser("~"), "Music", "PlasticPlayer")

def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i+2], 16) / 255.0 for i in (0, 2, 4))

def rgb_to_hex(r, g, b):
    return '#{:02x}{:02x}{:02x}'.format(int(r*255), int(g*255), int(b*255))

def get_timeval():
    us = GLib.get_real_time()
    tv = GLib.TimeVal()
    tv.tv_sec = us // 1_000_000
    tv.tv_usec = us % 1_000_000
    return tv

def generate_theme_css(base_color, theme_type="dark", panel_opacity=0.85):
    r, g, b = hex_to_rgb(base_color)
    dark_r, dark_g, dark_b = max(0, r-0.3), max(0, g-0.3), max(0, b-0.3)
    light_r, light_g, light_b = min(1, r+0.2), min(1, g+0.2), min(1, b+0.2)
    highlight_r, highlight_g, highlight_b = min(1, r+0.4), min(1, g+0.4), min(1, b+0.4)
    
    base_hex = base_color
    dark_hex = rgb_to_hex(dark_r, dark_g, dark_b)
    light_hex = rgb_to_hex(light_r, light_g, light_b)
    highlight_hex = rgb_to_hex(highlight_r, highlight_g, highlight_b)

    transparent_base = """
    window, notebook, notebook > header, notebook > stack, scrolledwindow,
    viewport, frame, box, listbox, separator, popover {
        background-color: transparent;
    }
    """

    if theme_type == "neon":
        text = light_hex
        glow = f"0 0 8px {base_hex}40"
        btn_bg = f"{base_hex}10"
        btn_hover = f"{base_hex}25"
        selected_bg = f"{base_hex}20"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(18, 18, 20, {panel_opacity});
            color: {text}; border: none; border-radius: 8px 8px 0 0; margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {base_hex}30; color: {highlight_hex}; border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {base_hex}15; }}
        .glass-panel {{
            background-color: rgba(18, 18, 20, {panel_opacity});
            border-radius: 16px; padding: 10px; border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {btn_bg}; border: 1px solid {base_hex}50; border-radius: 6px;
            color: {text}; transition: all 0.3s ease;
        }}
        button:hover {{ background-color: {btn_hover}; border-color: {base_hex}; box-shadow: {glow}; }}
        button:active {{ background-color: {base_hex}40; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; box-shadow: 0 0 6px {base_hex}50; }}
        listbox row {{ padding: 8px; border-radius: 6px; margin-bottom: 2px; transition: background-color 0.2s; }}
        listbox row:selected {{ background-color: {selected_bg}; color: {text}; border-left: 3px solid {base_hex}; }}
        label {{ text-shadow: 0 1px 3px rgba(0,0,0,0.9); color: {text}; font-weight: 500; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid {base_hex}30; border-radius: 6px; color: {text}; }}
        """
    elif theme_type == "retro":
        text = "#f4ecd8"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: #5d4037; font-family: 'Courier New', monospace; }}
        notebook > header > tabs > tab {{
            background-color: rgba(244, 236, 216, {panel_opacity});
            color: #5d4037; border: 2px solid #5d4037; border-radius: 0; margin: 0 2px; padding: 8px 16px;
            font-family: 'Courier New', monospace;
        }}
        notebook > header > tabs > tab:checked {{ background-color: #5d4037; color: #f4ecd8; }}
        notebook > header > tabs > tab:hover {{ background-color: rgba(93, 64, 55, 0.3); }}
        .glass-panel {{ background-color: rgba(244, 236, 216, {panel_opacity}); border-radius: 0; border: 2px solid #5d4037; }}
        button {{ background-color: rgba(93, 64, 55, 0.2); border: 2px solid #5d4037; border-radius: 0; font-family: 'Courier New', monospace; color: #5d4037; }}
        button:hover {{ background-color: rgba(93, 64, 55, 0.4); }}
        scale trough {{ background-color: rgba(93, 64, 55, 0.3); border: 1px solid #5d4037; }}
        scale highlight {{ background-color: {base_hex}; }}
        listbox row:selected {{ background-color: #5d4037; color: #f4ecd8; }}
        label {{ text-shadow: 0 1px 1px rgba(255,255,255,0.5); color: #5d4037; font-weight: bold; }}
        entry {{ background-color: rgba(93, 64, 55, 0.1); border: 2px solid #5d4037; border-radius: 0; color: #5d4037; font-family: 'Courier New', monospace; }}
        """
    else:  # dark
        text = "#cdd6f4"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(30, 30, 46, {panel_opacity});
            color: {text}; border: none; border-radius: 8px 8px 0 0; margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {base_hex}30; color: {highlight_hex}; border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {base_hex}15; }}
        .glass-panel {{
            background-color: rgba(30, 30, 46, {panel_opacity});
            border-radius: 16px; padding: 10px; border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {dark_hex}30; border: none; border-radius: 8px;
            padding: 8px 16px; font-weight: bold; transition: all 0.2s ease; color: {text};
        }}
        button:hover {{ background-color: {light_hex}30; transform: scale(1.05); }}
        button:active {{ background-color: {base_hex}40; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; }}
        listbox row {{ padding: 8px; border-radius: 6px; transition: background-color 0.2s; }}
        listbox row:selected {{ background-color: {base_hex}40; color: {text}; }}
        label.title {{ font-size: 18px; font-weight: bold; color: {highlight_hex}; text-shadow: 0 1px 3px rgba(0,0,0,0.9); }}
        label {{ text-shadow: 0 1px 3px rgba(0,0,0,0.9); color: {text}; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); border-radius: 6px; color: {text}; }}
        """
    return css

class PlasticPlayer(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.plastic.player")
        self._updating = False
        self._volume_changing = False
        self.volume_element = None
        self.playlist = []
        self.current_index = -1
        self.css_provider = Gtk.CssProvider()
        self.current_theme = "dark"
        self.accent_color = "#89b4fa"
        self.bg_image = None
        self.panel_opacity = 0.85
        self.cover_size = 200
        self.proxy_url = ""
        
        # Для предпрослушивания
        self.preview_player = Gst.ElementFactory.make("playbin", "preview_player")
        self.preview_uri = None
        
        self.library = {}
        self.profile = {
            "username": "User",
            "total_plays": 0,
            "listening_time": 0,
            "created_at": datetime.now().isoformat()
        }

        self.gif_animation_source = None
        self.current_gif_pixbuf = None
        self.bg_gif_iter = None
        self.cover_gif_source = None
        self.current_cover_gif = None
        self.cover_gif_iter = None

        os.makedirs(PLAYLISTS_DIR, exist_ok=True)
        os.makedirs(DOWNLOADS_DIR, exist_ok=True)
        self.load_settings()
        self.load_library()
        self.load_profile()

    def get_urllib_opener(self):
        if self.proxy_url:
            proxy_handler = urllib.request.ProxyHandler({
                'http': self.proxy_url,
                'https': self.proxy_url
            })
            return urllib.request.build_opener(proxy_handler)
        return urllib.request.build_opener()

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
        
        sink_pad = volume_elem.get_static_pad("sink")
        ghost_pad = Gst.GhostPad.new("sink", sink_pad)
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
        
        if hasattr(self, 'active_playlist') and self.active_playlist and self.active_playlist in self.playlists:
            self.switch_playlist(self.active_playlist)
            
        self.window.present()
        GLib.timeout_add(500, self.update_progress)

    def build_ui(self):
        self.bg_picture = Gtk.Picture()
        self.bg_picture.set_content_fit(Gtk.ContentFit.COVER)
        self.bg_picture.set_hexpand(True)
        self.bg_picture.set_vexpand(True)

        notebook = Gtk.Notebook()
        notebook.set_vexpand(True)
        notebook.set_hexpand(True)

        player_page = self.build_player_page()
        notebook.append_page(player_page, Gtk.Label(label="🎵 Плеер"))

        library_page = self.build_library_page()
        notebook.append_page(library_page, Gtk.Label(label="📚 Библиотека"))

        profile_page = self.build_profile_page()
        notebook.append_page(profile_page, Gtk.Label(label="👤 Профиль"))

        search_page = self.build_search_page()
        notebook.append_page(search_page, Gtk.Label(label="🌐 Поиск"))

        settings_page = self.build_settings_page()
        notebook.append_page(settings_page, Gtk.Label(label="⚙️ Настройки"))

        overlay = Gtk.Overlay()
        overlay.set_child(self.bg_picture)
        overlay.add_overlay(notebook)
        self.window.set_child(overlay)

    def build_player_page(self):
        main_scroll = Gtk.ScrolledWindow()
        main_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        for m in ("top", "bottom", "start", "end"): getattr(main_box, f"set_margin_{m}")(20)
        main_box.set_vexpand(True)
        main_box.set_hexpand(True)

        playlist_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        playlist_box.set_size_request(280, -1)
        playlist_box.add_css_class("glass-panel")

        self.playlist_names = []
        self.playlist_dropdown = Gtk.DropDown.new(Gtk.StringList.new([]), None)
        self.playlist_dropdown.connect("notify::selected-item", self.on_playlist_changed)
        playlist_box.append(self.playlist_dropdown)

        btn_new_pl = Gtk.Button(label="➕ Новый плейлист")
        btn_new_pl.connect("clicked", self.on_new_playlist)
        playlist_box.append(btn_new_pl)

        pl_cover_btn = Gtk.Button(label="🖼️ Обложка плейлиста")
        pl_cover_btn.connect("clicked", self.on_set_playlist_cover)
        playlist_box.append(pl_cover_btn)

        playlist_header = Gtk.Label(label="📋 Треки")
        playlist_header.set_halign(Gtk.Align.START)
        playlist_box.append(playlist_header)

        self.playlist_list = Gtk.ListBox()
        self.playlist_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.playlist_list.connect("row-activated", self.on_track_activated)
        
        gesture = Gtk.GestureClick()
        gesture.set_button(Gdk.BUTTON_SECONDARY)
        gesture.connect("pressed", self.on_playlist_right_click)
        self.playlist_list.add_controller(gesture)

        scroll = Gtk.ScrolledWindow()
        scroll.set_child(self.playlist_list)
        scroll.set_vexpand(True)
        playlist_box.append(scroll)

        btn_box1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        add_btn = Gtk.Button(label="➕ Треки")
        add_btn.connect("clicked", self.on_add_files)
        btn_box1.append(add_btn)
        
        m3u_btn = Gtk.Button(label="📂 M3U")
        m3u_btn.connect("clicked", self.on_open_m3u)
        btn_box1.append(m3u_btn)
        playlist_box.append(btn_box1)

        btn_box2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        remove_btn = Gtk.Button(label="🗑 Удалить из списка")
        remove_btn.connect("clicked", self.on_remove_track)
        btn_box2.append(remove_btn)
        
        save_btn = Gtk.Button(label="💾 Сохранить")
        save_btn.connect("clicked", self.on_save_current_playlist)
        btn_box2.append(save_btn)
        playlist_box.append(btn_box2)

        main_box.append(playlist_box)

        control_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        control_box.set_hexpand(True)
        control_box.set_vexpand(True)
        control_box.add_css_class("glass-panel")

        self.cover_image = Gtk.Picture()
        self.cover_image.set_size_request(self.cover_size, self.cover_size)
        self.cover_image.set_halign(Gtk.Align.CENTER)
        self.cover_image.set_valign(Gtk.Align.CENTER)
        self.cover_image.set_content_fit(Gtk.ContentFit.COVER)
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

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        controls.set_halign(Gtk.Align.CENTER)
        controls.set_margin_top(5)
        for label, cb in (("⏮", self.on_prev), ("▶", self.on_play), ("⏸", self.on_pause), ("⏹", self.on_stop), ("⏭", self.on_next)):
            b = Gtk.Button(label=label)
            b.connect("clicked", cb)
            controls.append(b)
        control_box.append(controls)

        vol_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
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
        for m in ("top", "bottom", "start", "end"): getattr(lib_box, f"set_margin_{m}")(20)
        lib_box.add_css_class("glass-panel")

        header = Gtk.Label(label="📚 Моя библиотека")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        lib_box.append(header)

        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.lib_search = Gtk.Entry()
        self.lib_search.set_placeholder_text("Поиск треков...")
        self.lib_search.set_hexpand(True)
        self.lib_search.connect("changed", self.on_library_search)
        search_box.append(self.lib_search)

        add_to_lib_btn = Gtk.Button(label="➕ Добавить файлы")
        add_to_lib_btn.connect("clicked", self.on_add_to_library)
        search_box.append(add_to_lib_btn)
        
        del_from_lib_btn = Gtk.Button(label="🗑 Удалить из библ.")
        del_from_lib_btn.connect("clicked", self.on_remove_from_library)
        search_box.append(del_from_lib_btn)
        
        lib_box.append(search_box)

        self.library_list = Gtk.ListBox()
        self.library_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.library_list.connect("row-activated", self.on_library_track_activated)
        
        gesture = Gtk.GestureClick()
        gesture.set_button(Gdk.BUTTON_SECONDARY)
        gesture.connect("pressed", self.on_library_right_click)
        self.library_list.add_controller(gesture)

        lib_inner_scroll = Gtk.ScrolledWindow()
        lib_inner_scroll.set_child(self.library_list)
        lib_inner_scroll.set_vexpand(True)
        lib_box.append(lib_inner_scroll)

        self.library_info = Gtk.Label(label="Треков в библиотеке: 0")
        self.library_info.set_halign(Gtk.Align.CENTER)
        lib_box.append(self.library_info)

        self.refresh_library_view()
        lib_scroll.set_child(lib_box)
        return lib_scroll

    def build_profile_page(self):
        profile_scroll = Gtk.ScrolledWindow()
        profile_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        profile_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        for m in ("top", "bottom", "start", "end"): getattr(profile_box, f"set_margin_{m}")(20)
        profile_box.add_css_class("glass-panel")

        header = Gtk.Label(label="👤 Мой профиль")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        profile_box.append(header)

        name_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        name_box.append(Gtk.Label(label="Имя:"))
        self.username_entry = Gtk.Entry()
        self.username_entry.set_text(self.profile.get("username", "User"))
        self.username_entry.set_hexpand(True)
        self.username_entry.connect("changed", self.on_username_changed)
        name_box.append(self.username_entry)
        profile_box.append(name_box)

        stats_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        total_plays = self.profile.get("total_plays", 0)
        listening_time = self.profile.get("listening_time", 0)
        hours = listening_time // 3600
        minutes = (listening_time % 3600) // 60
        
        stats = [
            f"🎵 Всего прослушиваний: {total_plays}",
            f"⏱️ Время прослушивания: {hours}ч {minutes}мин",
            f"📅 Дата регистрации: {self.profile.get('created_at', 'N/A')[:10]}",
            f"🎶 Треков в библиотеке: {len(self.library)}"
        ]
        for stat in stats:
            label = Gtk.Label(label=stat)
            label.set_halign(Gtk.Align.START)
            stats_box.append(label)
        profile_box.append(stats_box)

        reset_btn = Gtk.Button(label="🔄 Сбросить статистику")
        reset_btn.connect("clicked", self.on_reset_stats)
        profile_box.append(reset_btn)

        profile_scroll.set_child(profile_box)
        return profile_scroll  # ИСПРАВЛЕНО: было return profile_page

    def build_search_page(self):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"): getattr(box, f"set_margin_{m}")(20)
        box.add_css_class("glass-panel")

        header = Gtk.Label(label="🌐 Поиск треков в интернете")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        box.append(header)

        src_row = Gtk.Box(spacing=10)
        src_row.append(Gtk.Label(label="Источник:"))
        self.source_names = ["Bandcamp", "Hitmos (бесплатно)", "Archive.org", "Deezer (превью)", "SoundCloud", "YouTube (VPN)"]
        self.source_dropdown = Gtk.DropDown.new(Gtk.StringList.new(self.source_names), None)
        self.source_dropdown.set_selected(0)
        src_row.append(self.source_dropdown)
        box.append(src_row)

        row = Gtk.Box(spacing=5)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Название трека или исполнитель...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("activate", self.on_search_tracks)
        row.append(self.search_entry)
        
        self.search_btn = Gtk.Button(label="🔍 Найти")
        self.search_btn.connect("clicked", self.on_search_tracks)
        row.append(self.search_btn)
        box.append(row)

        self.search_status = Gtk.Label(label="Введи запрос и нажми «Найти»")
        self.search_status.set_halign(Gtk.Align.START)
        box.append(self.search_status)

        self.search_results_list = Gtk.ListBox()
        self.search_results_list.set_selection_mode(Gtk.SelectionMode.NONE)
        inner = Gtk.ScrolledWindow()
        inner.set_child(self.search_results_list)
        inner.set_vexpand(True)
        box.append(inner)

        scroll.set_child(box)
        return scroll

    def build_settings_page(self):
        settings_scroll = Gtk.ScrolledWindow()
        settings_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        settings_box.set_margin_top(20)
        settings_box.set_margin_bottom(20)
        settings_box.set_margin_start(20)
        settings_box.set_margin_end(20)
        settings_box.add_css_class("glass-panel")

        header = Gtk.Label(label="⚙️ Настройки интерфейса")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        settings_box.append(header)

        accent_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        accent_box.append(Gtk.Label(label="✨ Акцентный цвет:"))
        self.accent_btn = Gtk.Button()
        self.update_accent_button_color()
        self.accent_btn.connect("clicked", self.on_choose_accent_color)
        accent_box.append(self.accent_btn)
        settings_box.append(accent_box)

        theme_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        theme_box.append(Gtk.Label(label="🎨 Тема оформления:"))
        themes_list = ["dark", "neon", "retro"]
        string_list = Gtk.StringList.new(themes_list)
        self.theme_dropdown = Gtk.DropDown.new(string_list, None)
        idx = themes_list.index(self.current_theme) if self.current_theme in themes_list else 0
        self.theme_dropdown.set_selected(idx)
        self.theme_dropdown.connect("notify::selected-item", self.on_theme_dropdown_changed)
        theme_box.append(self.theme_dropdown)
        settings_box.append(theme_box)

        opacity_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        opacity_box.append(Gtk.Label(label="🌫️ Прозрачность панелей:"))
        self.opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 1.0, 0.05)
        self.opacity_scale.set_value(self.panel_opacity)
        self.opacity_scale.set_hexpand(True)
        self.opacity_scale.connect("value-changed", self.on_opacity_changed)
        opacity_box.append(self.opacity_scale)
        settings_box.append(opacity_box)
        
        cover_size_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cover_size_box.append(Gtk.Label(label="📏 Размер обложки:"))
        self.cover_size_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 100, 400, 10)
        self.cover_size_scale.set_value(self.cover_size)
        self.cover_size_scale.set_hexpand(True)
        self.cover_size_scale.connect("value-changed", self.on_cover_size_changed)
        cover_size_box.append(self.cover_size_scale)
        settings_box.append(cover_size_box)

        proxy_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        proxy_box.append(Gtk.Label(label="🌐 Прокси (HTTP/SOCKS5):"))
        self.proxy_entry = Gtk.Entry()
        self.proxy_entry.set_placeholder_text("socks5://ip:port")
        self.proxy_entry.set_text(self.proxy_url)
        self.proxy_entry.set_hexpand(True)
        self.proxy_entry.connect("changed", self.on_proxy_changed)
        proxy_box.append(self.proxy_entry)
        settings_box.append(proxy_box)

        bg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        bg_box.append(Gtk.Label(label="🖼️ Фоновое изображение (GIF/IMG):"))
        bg_btn = Gtk.Button(label="Выбрать файл")
        bg_btn.connect("clicked", self.on_choose_bg)
        bg_box.append(bg_btn)
        settings_box.append(bg_box)

        self.bg_info_label = Gtk.Label(label="Фон не установлен")
        self.bg_info_label.set_halign(Gtk.Align.START)
        settings_box.append(self.bg_info_label)

        reset_bg_btn = Gtk.Button(label="🗑️ Убрать фон")
        reset_bg_btn.connect("clicked", self.on_reset_bg)
        settings_box.append(reset_bg_btn)

        settings_scroll.set_child(settings_box)
        return settings_scroll

    # ========== ПОИСК ТРЕКОВ ==========
    def on_proxy_changed(self, entry):
        self.proxy_url = entry.get_text().strip()
        self.save_settings()

    def on_search_tracks(self, widget):
        query = self.search_entry.get_text().strip()
        if not query:
            return
        
        source = self.source_dropdown.get_selected()
        
        if source >= 4:
            try:
                import yt_dlp
            except ImportError:
                self.search_status.set_label("❌ Не установлен yt-dlp! pip install yt-dlp --break-system-packages")
                return

        self.search_btn.set_sensitive(False)
        self.search_status.set_label(f"⏳ Ищу «{query}»...")
        threading.Thread(target=self._search_worker, args=(query, source), daemon=True).start()

    def _search_worker(self, query, source):
        results, error = [], None
        if source == 0:
            results, error = self._search_bandcamp(query)
        elif source == 1:
            results, error = self._search_hitmos(query)
        elif source == 2:
            results, error = self._search_archive(query)
        elif source == 3:
            results, error = self._search_deezer(query)
        else:
            prefix = "scsearch" if source == 4 else "ytsearch"
            results, error = self._search_ytdlp(f"{prefix}8:{query}")
        
        GLib.idle_add(self._show_search_results, results, error)

    def _search_bandcamp(self, query):
        try:
            url = f"https://bandcamp.com/search?q={urllib.parse.quote(query)}&item_type=t"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            
            with opener.open(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
            
            results = []
            tracks = re.findall(r'<div class="result-info">.*?<a href="([^"]+)".*?class="heading"[^>]*>([^<]+)</a>.*?<span class="subhead"[^>]*>([^<]+)</span>', html, re.DOTALL)
            
            for link, title, artist in tracks[:10]:
                clean_title = title.strip()
                clean_artist = artist.strip()
                full_title = f"{clean_artist} — {clean_title}" if clean_artist else clean_title
                
                results.append({
                    "title": full_title,
                    "uploader": "Bandcamp",
                    "duration": "---",
                    "url": link if link.startswith("http") else f"https://bandcamp.com{link}",
                    "kind": "bandcamp_page"
                })
            
            if not results:
                return [], "Ничего не найдено на Bandcamp"
            return results, None
        except Exception as ex:
            return [], f"Ошибка Bandcamp: {ex}"

    def _search_hitmos(self, query):
        try:
            url = f"https://hitmos.online/?s={urllib.parse.quote(query)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            
            with opener.open(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
                
            results = []
            post_links = re.findall(r'<h2 class="entry-title"><a href="([^"]+)">([^<]+)</a></h2>', html)
            if not post_links:
                post_links = re.findall(r'<a href="(https://hitmos\.online/[^"]+)" title="([^"]+)"', html)

            for link, title in post_links[:10]:
                clean_title = title.replace("&amp;", "&").replace("&quot;", '"')
                results.append({
                    "title": clean_title,
                    "uploader": "Hitmos",
                    "duration": "---",
                    "url": link,
                    "kind": "hitmos_page"
                })
            
            if not results:
                return [], "Ничего не найдено на Hitmos"
            return results, None
        except Exception as ex:
            return [], f"Ошибка Hitmos: {ex}"

    def _search_archive(self, query):
        q = f'({query}) AND mediatype:(audio) AND format:(VBR MP3)'
        params = {"q": q, "fl[]": "identifier,title,creator", "rows": "8", "output": "json"}
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            with opener.open(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
                docs = data.get("response", {}).get("docs", [])
                results = []
                for d in docs:
                    ident = d.get("identifier")
                    if not ident: continue
                    creator = d.get("creator", "")
                    if isinstance(creator, list): creator = ", ".join(creator)
                    title = d.get("title", ident)
                    results.append({
                        "title": f"{creator} — {title}" if creator else title,
                        "uploader": "archive.org",
                        "duration": "альбом",
                        "url": ident,
                        "kind": "archive",
                    })
                return results, None
        except Exception as ex:
            return [], f"Archive.org ошибка: {ex}"

    def _search_deezer(self, query):
        url = "https://api.deezer.com/search?q=" + urllib.parse.quote(query) + "&limit=10"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode())
                results = []
                for t in data.get("data", []):
                    dur = t.get("duration", 0)
                    results.append({
                        "title": f"{t['artist']['name']} — {t['title']}",
                        "uploader": t.get("album", {}).get("title", ""),
                        "duration": f"{dur // 60}:{dur % 60:02d}",
                        "url": t.get("preview", ""),
                        "kind": "deezer",
                    })
                return results, None
        except Exception as ex:
            return [], f"Deezer недоступен: {ex}"

    def _search_ytdlp(self, search_query):
        import yt_dlp
        opts = {
            "quiet": True, 
            "no_warnings": True, 
            "skip_download": True, 
            "noplaylist": True, 
            "socket_timeout": 15,
            "proxy": self.proxy_url if self.proxy_url else None,
            "compat_opts": ["no-http2"],
        }
        results = []
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_query, download=False)
                for e in (info.get("entries") or []):
                    if not e: continue
                    dur = e.get("duration") or 0
                    results.append({
                        "title": e.get("title", "???"),
                        "uploader": e.get("uploader", ""),
                        "duration": f"{int(dur) // 60}:{int(dur) % 60:02d}",
                        "url": e.get("webpage_url") or f"https://youtu.be/{e.get('id')}",
                        "kind": "ytdlp",
                    })
                return results, None
        except Exception as ex:
            return [], str(ex)

    def _show_search_results(self, results, error):
        self.search_btn.set_sensitive(True)
        children = []
        child = self.search_results_list.get_first_child()
        while child:
            children.append(child)
            child = child.get_next_sibling()
        for child in children:
            self.search_results_list.remove(child)
        
        if error:
            self.search_status.set_label(f"❌ Ошибка: {error[:120]}")
            return
        if not results:
            self.search_status.set_label("Ничего не найдено 😕")
            return

        self.search_status.set_label(f"✅ Найдено: {len(results)}")
        for item in results:
            row_box = Gtk.Box(spacing=10)
            row_box.set_margin_top(6); row_box.set_margin_bottom(6)
            row_box.set_margin_start(6); row_box.set_margin_end(6)
            
            lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lbl_box.set_hexpand(True)
            title_lbl = Gtk.Label(label=item['title'], halign=Gtk.Align.START, wrap=True)
            sub_lbl = Gtk.Label(label=f"{item['uploader']} · {item['duration']}", halign=Gtk.Align.START)
            sub_lbl.set_opacity(0.6)
            lbl_box.append(title_lbl); lbl_box.append(sub_lbl)
            row_box.append(lbl_box)
            
            preview_btn = Gtk.Button(label="▶ Послушать")
            preview_btn.connect("clicked", self.on_preview_track, item, preview_btn)
            row_box.append(preview_btn)
            
            dl_btn = Gtk.Button(label="⬇️ Скачать")
            dl_btn.connect("clicked", self.on_download_track, item, dl_btn)
            row_box.append(dl_btn)
            
            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            self.search_results_list.append(row)

    def on_preview_track(self, button, item, btn_widget):
        if self.preview_uri == item['url'] and self.preview_player.get_state(0)[1] == Gst.State.PLAYING:
            self.preview_player.set_state(Gst.State.NULL)
            self.preview_uri = None
            btn_widget.set_label("▶ Послушать")
            return
        
        self.preview_player.set_state(Gst.State.NULL)
        
        child = self.search_results_list.get_first_child()
        while child:
            row_box = child.get_child()
            if row_box:
                preview_b = row_box.get_first_child().get_next_sibling().get_next_sibling()
                if isinstance(preview_b, Gtk.Button) and preview_b.get_label() == "⏹ Стоп":
                    preview_b.set_label("▶ Послушать")
            child = child.get_next_sibling()
        
        self.search_status.set_label(f"🎧 Слушаем: {item['title'][:50]}...")
        btn_widget.set_label("⏳ Загрузка...")
        btn_widget.set_sensitive(False)
        
        threading.Thread(target=self._preview_worker, args=(item, btn_widget), daemon=True).start()

    def _preview_worker(self, item, btn_widget):
        stream_url = None
        try:
            if item.get("kind") == "bandcamp_page":
                req = urllib.request.Request(item['url'], headers={"User-Agent": "Mozilla/5.0"})
                opener = self.get_urllib_opener()
                with opener.open(req, timeout=15) as resp:
                    html = resp.read().decode('utf-8', errors='ignore')
                
                match = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
                if match:
                    stream_url = match.group(1)
                else:
                    match = re.search(r'trackinfo\s*=\s*(\[.*?\]);', html, re.DOTALL)
                    if match:
                        import json as json_mod
                        try:
                            data = json_mod.loads(match.group(1))
                            if data and len(data) > 0:
                                stream_url = data[0].get('file', {}).get('mp3-128')
                        except: pass
            
            elif item.get("kind") == "deezer":
                stream_url = item['url']
                
            elif item.get("kind") in ["ytdlp", "hitmos_page"]:
                import yt_dlp
                opts = {
                    "quiet": True, "no_warnings": True, "skip_download": True,
                    "format": "bestaudio/best",
                    "proxy": self.proxy_url if self.proxy_url else None,
                    "compat_opts": ["no-http2"],
                }
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(item['url'], download=False)
                    stream_url = info.get('url')
            
            elif item.get("kind") == "archive":
                req = urllib.request.Request(f"https://archive.org/metadata/{item['url']}", headers={"User-Agent": "Mozilla/5.0"})
                opener = self.get_urllib_opener()
                with opener.open(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode())
                    for f in data.get("files", []):
                        if f.get("name", "").lower().endswith(".mp3"):
                            stream_url = f"https://archive.org/download/{item['url']}/{urllib.request.quote(f['name'])}"
                            break
            
            GLib.idle_add(self._start_preview, stream_url, item, btn_widget)
            
        except Exception as e:
            GLib.idle_add(self._preview_error, str(e), btn_widget)

    def _start_preview(self, stream_url, item, btn_widget):
        if not stream_url:
            btn_widget.set_label("❌ Нет потока")
            btn_widget.set_sensitive(True)
            self.search_status.set_label("❌ Не удалось получить поток")
            return
        
        self.preview_uri = item['url']
        self.preview_player.set_property("uri", stream_url)
        self.preview_player.set_state(Gst.State.PLAYING)
        btn_widget.set_label("⏹ Стоп")
        btn_widget.set_sensitive(True)
        self.search_status.set_label(f"🎧 Играет: {item['title'][:60]}")

    def _preview_error(self, error, btn_widget):
        btn_widget.set_label("❌ Ошибка")
        btn_widget.set_sensitive(True)
        self.search_status.set_label(f"❌ Ошибка превью: {error[:80]}")

    def on_download_track(self, button, item, dl_btn):
        if item.get("kind") == "bandcamp_page":
            dl_btn.set_sensitive(False)
            dl_btn.set_label("⏳ Анализ...")
            threading.Thread(target=self._bandcamp_extract_worker, args=(item, dl_btn), daemon=True).start()
            return
            
        if item.get("kind") == "hitmos_page":
            dl_btn.set_sensitive(False)
            dl_btn.set_label("⏳ Анализ...")
            threading.Thread(target=self._hitmos_extract_worker, args=(item, dl_btn), daemon=True).start()
            return

        if item.get("kind") == "archive":
            dl_btn.set_sensitive(False)
            dl_btn.set_label("⏳ Список...")
            threading.Thread(target=self._archive_list_worker, args=(item, dl_btn), daemon=True).start()
            return

        dl_btn.set_sensitive(False)
        dl_btn.set_label("⏳ Качаю...")
        self.search_status.set_label(f"⬇️ Скачиваю: {item['title'][:60]}")
        threading.Thread(target=self._download_worker, args=(item, dl_btn), daemon=True).start()

    def _bandcamp_extract_worker(self, item, dl_btn):
        try:
            req = urllib.request.Request(item['url'], headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            with opener.open(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
            
            match = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
            if not match:
                match = re.search(r'"mp3-v0":\s*"([^"]+)"', html)
            
            if match:
                direct_url = match.group(1)
                download_item = {"title": item['title'], "url": direct_url, "kind": "direct_mp3"}
                GLib.idle_add(self._start_direct_download, download_item, dl_btn)
            else:
                GLib.idle_add(self._download_done, None, "Не найдена ссылка на MP3 (трек может быть платным)", dl_btn, item)
        except Exception as e:
            GLib.idle_add(self._download_done, None, str(e), dl_btn, item)

    def _hitmos_extract_worker(self, item, dl_btn):
        try:
            req = urllib.request.Request(item['url'], headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            with opener.open(req, timeout=15) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
            
            mp3_match = re.search(r'(https://hitmos\.online/wp-content/uploads/[^"\']+\.mp3)', html)
            if mp3_match:
                direct_url = mp3_match.group(1)
                download_item = {"title": item['title'], "url": direct_url, "kind": "direct_mp3"}
                GLib.idle_add(self._start_direct_download, download_item, dl_btn)
            else:
                alt_match = re.search(r'data-href="([^"]+\.mp3)"', html)
                if alt_match:
                    download_item = {"title": item['title'], "url": alt_match.group(1), "kind": "direct_mp3"}
                    GLib.idle_add(self._start_direct_download, download_item, dl_btn)
                else:
                    GLib.idle_add(self._download_done, None, "Не найдена ссылка на MP3", dl_btn, item)
        except Exception as e:
            GLib.idle_add(self._download_done, None, str(e), dl_btn, item)

    def _start_direct_download(self, item, dl_btn):
        dl_btn.set_label("⏳ Качаю...")
        self.search_status.set_label(f"⬇️ Скачиваю: {item['title'][:40]}")
        threading.Thread(target=self._download_worker, args=(item, dl_btn), daemon=True).start()

    def _archive_list_worker(self, item, dl_btn):
        tracks, error = [], None
        try:
            url = f"https://archive.org/metadata/{item['url']}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            opener = self.get_urllib_opener()
            with opener.open(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
                for f in data.get("files", []):
                    name = f.get("name", "")
                    fmt = f.get("format", "")
                    if name.lower().endswith(".mp3") and "MP3" in fmt:
                        tracks.append({
                            "name": name,
                            "url": f"https://archive.org/download/{item['url']}/{urllib.request.quote(name)}",
                            "kind": "direct_mp3",
                            "title": os.path.splitext(name)[0]
                        })
        except Exception as ex:
            error = str(ex)
        GLib.idle_add(self._archive_show_tracks, item, tracks, error, dl_btn)

    def _archive_show_tracks(self, item, tracks, error, dl_btn):
        if error or not tracks:
            dl_btn.set_label("❌ Нет mp3")
            dl_btn.set_sensitive(True)
            self.search_status.set_label(f"❌ {error or 'Нет mp3'}")
            return
        
        dl_btn.set_label(f"📂 {len(tracks)} треков")
        self.search_status.set_label(f"📂 {item['title'][:50]} — выбери трек ниже")
        
        for t in tracks[:30]:
            row_box = Gtk.Box(spacing=10)
            for m in ("top", "bottom", "start", "end"): getattr(row_box, f"set_margin_{m}")(4)
            row_box.set_margin_start(30)
            
            lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lbl_box.set_hexpand(True)
            lbl_box.append(Gtk.Label(label="↳ " + t["name"], halign=Gtk.Align.START, wrap=True))
            row_box.append(lbl_box)
            
            sub_btn = Gtk.Button(label="⬇️")
            sub_btn.connect("clicked", self.on_download_track, t, sub_btn)
            row_box.append(sub_btn)
            
            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            self.search_results_list.append(row)

    def _download_worker(self, item, dl_btn):
        path, error = None, None
        try:
            safe = "".join(c for c in item["title"] if c not in '\\/:*?"<>|').strip()
            if item.get("kind") == "direct_mp3":
                path = os.path.join(DOWNLOADS_DIR, safe + ".mp3")
                req = urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0"})
                opener = self.get_urllib_opener()
                with opener.open(req, timeout=60) as resp, open(path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk: break
                        f.write(chunk)
            elif item.get("kind") == "deezer":
                path = os.path.join(DOWNLOADS_DIR, safe + " (preview).mp3")
                req = urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0"})
                opener = self.get_urllib_opener()
                with opener.open(req, timeout=30) as resp, open(path, "wb") as f:
                    f.write(resp.read())
            else:
                import yt_dlp
                opts = {
                    "quiet": True, 
                    "no_warnings": True, 
                    "noplaylist": True, 
                    "socket_timeout": 20,
                    "format": "bestaudio/best",
                    "outtmpl": os.path.join(DOWNLOADS_DIR, "%(title)s.%(ext)s"),
                    "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
                    "proxy": self.proxy_url if self.proxy_url else None,
                    "compat_opts": ["no-http2"],
                }
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(item["url"], download=True)
                    base = ydl.prepare_filename(info)
                    path = os.path.splitext(base)[0] + ".mp3"
                    if not os.path.exists(path): path = base
        except Exception as ex:
            error = str(ex)
        GLib.idle_add(self._download_done, path, error, dl_btn, item)

    def _download_done(self, path, error, dl_btn, item):
        if error or not path or not os.path.exists(path):
            dl_btn.set_label("❌ Ошибка")
            dl_btn.set_sensitive(True)
            self.search_status.set_label(f"❌ Не скачалось: {(error or '')[:120]}")
            return
        
        dl_btn.set_label("✅ В библиотеке")
        self.add_to_library(path)
        if path not in self.playlist:
            self.add_track_row(path)
        self.refresh_library_view()
        self.search_status.set_label(f"✅ Скачано: {os.path.basename(path)}")

    # ========== БИБЛИОТЕКА ==========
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
            self.refresh_library_view()

    def refresh_library_view(self):
        children = []
        child = self.library_list.get_first_child()
        while child:
            children.append(child)
            child = child.get_next_sibling()
        for child in children:
            self.library_list.remove(child)
        
        query = self.lib_search.get_text().lower() if hasattr(self, 'lib_search') else ""
        shown = 0
        for path, info in sorted(self.library.items()):
            if not os.path.isfile(path): continue
            name = os.path.basename(path)
            if query and query not in name.lower(): continue
            
            label = Gtk.Label(
                label=f"{name} ({info.get('plays', 0)} просл.)",
                halign=Gtk.Align.START,
                margin_top=5, margin_bottom=5, margin_start=5
            )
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
        audio_filter = Gtk.FileFilter()
        audio_filter.set_name("Аудио файлы")
        audio_filter.add_mime_type("audio/*")
        dialog.set_default_filter(audio_filter)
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
            if added > 0: print(f"✅ Добавлено {added} треков в библиотеку")
        except Exception: pass

    def on_remove_from_library(self, button):
        row = self.library_list.get_selected_row()
        if row is None: return
        
        path = row.file_path
        if path in self.library:
            del self.library[path]
            self.save_library()
            self.library_list.remove(row)
            count = sum(1 for p in self.library if os.path.isfile(p))
            self.library_info.set_label(f"Треков в библиотеке: {count}")
            
            if self.playlist and self.current_index != -1:
                if self.playlist[self.current_index] == path:
                    self.player.set_state(Gst.State.NULL)
                    self.title_label.set_label("Трек удален")
                    self.current_index = -1
                    self.update_cover()

    def on_library_right_click(self, gesture, n_press, x, y):
        row = self.library_list.get_row_at_y(y)
        if row:
            self.library_list.select_row(row)
            menu_model = self.create_library_menu()
            popover = Gtk.PopoverMenu.new_from_model(menu_model)
            popover.set_parent(self.window) 
            rect = Gdk.Rectangle()
            rect.x = int(x)
            rect.y = int(y)
            rect.width = 1
            rect.height = 1
            popover.set_pointing_to(rect)
            popover.popup()

    def create_library_menu(self):
        action_group = Gio.SimpleActionGroup()
        action = Gio.SimpleAction.new("delete-lib-track", None)
        action.connect("activate", lambda *args: self.on_remove_from_library(None))
        action_group.add_action(action)
        self.window.insert_action_group("lib", action_group)
        menu = Gio.Menu()
        item = Gio.MenuItem.new("Удалить из библиотеки", "lib.delete-lib-track")
        menu.append_item(item)
        return menu

    # ========== ПРОФИЛЬ ==========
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
        print("✅ Статистика сброшена")

    # ========== НАСТРОЙКИ И ТЕМЫ ==========
    def on_opacity_changed(self, scale):
        self.panel_opacity = scale.get_value()
        self.apply_dynamic_theme()
        self.save_settings()
        
    def on_cover_size_changed(self, scale):
        self.cover_size = int(scale.get_value())
        self.cover_image.set_size_request(self.cover_size, self.cover_size)
        if self.current_cover_gif:
            self.start_gif_animation_for_cover(self.current_cover_gif)
        else:
            self.update_cover()
        self.save_settings()

    def on_choose_bg(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Выберите фоновое изображение или GIF")
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Изображения и GIF")
        img_filter.add_mime_type("image/*")
        img_filter.add_pattern("*.gif")
        img_filter.add_pattern("*.webp")
        img_filter.add_pattern("*.apng")
        dialog.set_default_filter(img_filter)
        dialog.open(self.window, None, self.on_bg_selected)

    def on_bg_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                self.bg_image = file.get_path()
                self.apply_background()
                self.apply_dynamic_theme()
                self.save_settings()
                self.bg_info_label.set_label(f"Текущий фон: {os.path.basename(self.bg_image)}")
                print(f"✅ Фон установлен: {os.path.basename(self.bg_image)}")
        except Exception: pass

    def on_reset_bg(self, button):
        self.bg_image = None
        self.apply_background()
        self.apply_dynamic_theme()
        self.save_settings()
        print("✅ Фон сброшен")

    def get_theme_bg_color(self):
        colors = {"dark": "#1e1e2e", "neon": "#121214", "retro": "#f4ecd8"}
        return colors.get(self.current_theme, "#1e1e2e")

    def set_solid_background(self):
        color_hex = self.get_theme_bg_color().lstrip('#')
        pixel = (int(color_hex, 16) << 8) | 0xFF
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 8, 8)
        pixbuf.fill(pixel)
        self.bg_picture.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

    def apply_background(self):
        if self.gif_animation_source:
            GLib.source_remove(self.gif_animation_source)
            self.gif_animation_source = None
            self.current_gif_pixbuf = None
            self.bg_gif_iter = None

        if not self.bg_image or not os.path.exists(self.bg_image):
            self.set_solid_background()
            if hasattr(self, 'bg_info_label'):
                self.bg_info_label.set_label("Фон не установлен (заливка цветом темы)")
            return

        if hasattr(self, 'bg_info_label'):
            self.bg_info_label.set_label(f"Текущий фон: {os.path.basename(self.bg_image)}")

        try:
            ext = os.path.splitext(self.bg_image)[1].lower()
            if ext in ['.gif', '.webp', '.apng']:
                self.current_gif_pixbuf = GdkPixbuf.PixbufAnimation.new_from_file(self.bg_image)
                if self.current_gif_pixbuf and self.current_gif_pixbuf.is_static_image():
                    static_pixbuf = self.current_gif_pixbuf.get_static_image()
                    texture = Gdk.Texture.new_for_pixbuf(static_pixbuf)
                    self.bg_picture.set_paintable(texture)
                    return
                self.bg_gif_iter = self.current_gif_pixbuf.get_iter(get_timeval())
                self._render_bg_frame()
                self.gif_animation_source = GLib.timeout_add(40, self._tick_bg_gif)
            else:
                texture = Gdk.Texture.new_from_filename(self.bg_image)
                self.bg_picture.set_paintable(texture)
        except Exception as e:
            print(f"Ошибка установки фона: {e}")
            self.set_solid_background()

    def _tick_bg_gif(self):
        if not self.bg_gif_iter:
            self.gif_animation_source = None
            return False
        try:
            self.bg_gif_iter.advance(get_timeval())
            self._render_bg_frame()
            return True
        except Exception:
            self.gif_animation_source = None
            return False

    def _render_bg_frame(self):
        if self.bg_gif_iter:
            frame = self.bg_gif_iter.get_pixbuf()
            if frame:
                texture = Gdk.Texture.new_for_pixbuf(frame)
                self.bg_picture.set_paintable(texture)

    def update_accent_button_color(self):
        provider = Gtk.CssProvider()
        css = f".accent-button {{ background-color: {self.accent_color}; border-radius: 50%; min-width: 24px; min-height: 24px; }}"
        provider.load_from_data(css.encode())
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

    def apply_dynamic_theme(self):
        css_string = generate_theme_css(self.accent_color, self.current_theme, self.panel_opacity)
        self.css_provider.load_from_data(css_string.encode())
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display,
            self.css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def on_theme_dropdown_changed(self, dropdown, pspec):
        selected = dropdown.get_selected()
        themes = ["dark", "neon", "retro"]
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
                new_color = "#{:02x}{:02x}{:02x}".format(
                    int(rgba.red * 255),
                    int(rgba.green * 255),
                    int(rgba.blue * 255)
                )
                self.accent_color = new_color
                self.update_accent_button_color()
                self.apply_dynamic_theme()
                self.save_settings()
        except Exception: pass

    # ========== ОБЛОЖКИ ПЛЕЙЛИСТОВ И ТРЕКОВ ==========
    def show_cover_placeholder(self):
        if self.cover_gif_source:
            GLib.source_remove(self.cover_gif_source)
            self.cover_gif_source = None
            self.current_cover_gif = None
            self.cover_gif_iter = None
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, self.cover_size, self.cover_size)
        pixbuf.fill(0x404040FF)
        texture = Gdk.Texture.new_for_pixbuf(pixbuf)
        self.cover_image.set_paintable(texture)

    def update_cover(self, track_path=None):
        if self.cover_gif_source:
            GLib.source_remove(self.cover_gif_source)
            self.cover_gif_source = None
            self.current_cover_gif = None
            self.cover_gif_iter = None

        cover_to_show = None
        if hasattr(self, 'active_playlist') and self.active_playlist:
            pl_cover = self.get_playlist_cover(self.active_playlist)
            if pl_cover and os.path.exists(pl_cover):
                cover_to_show = pl_cover
        
        if not cover_to_show and track_path:
            cover_to_show = self.find_cover_for_track(track_path)

        if cover_to_show:
            try:
                ext = os.path.splitext(cover_to_show)[1].lower()
                if ext in ['.gif', '.webp', '.apng']:
                    anim = GdkPixbuf.PixbufAnimation.new_from_file(cover_to_show)
                    if anim and not anim.is_static_image():
                        self.start_gif_animation_for_cover(anim)
                        return
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(cover_to_show, self.cover_size, self.cover_size, True)
                texture = Gdk.Texture.new_for_pixbuf(pixbuf)
                self.cover_image.set_paintable(texture)
            except Exception as e:
                print(f"Ошибка загрузки обложки {cover_to_show}: {e}")
                self.show_cover_placeholder()
        else:
            self.show_cover_placeholder()

    def start_gif_animation_for_cover(self, animation):
        self.current_cover_gif = animation
        self.cover_gif_iter = animation.get_iter(get_timeval())
        self._render_cover_frame()
        self.cover_gif_source = GLib.timeout_add(40, self._tick_cover_gif)

    def _tick_cover_gif(self):
        if not self.cover_gif_iter:
            self.cover_gif_source = None
            return False
        try:
            self.cover_gif_iter.advance(get_timeval())
            self._render_cover_frame()
            return True
        except Exception as e:
            print(f"Ошибка анимации обложки: {e}")
            self.cover_gif_source = None
            return False

    def _render_cover_frame(self):
        try:
            frame = self.cover_gif_iter.get_pixbuf()
            if frame:
                scaled = frame.scale_simple(self.cover_size, self.cover_size, GdkPixbuf.InterpType.BILINEAR)
                texture = Gdk.Texture.new_for_pixbuf(scaled or frame)
                self.cover_image.set_paintable(texture)
        except Exception as e:
            print(f"Ошибка отрисовки кадра: {e}")

    def get_playlist_cover(self, playlist_name):
        try:
            settings_file = os.path.join(PLAYLISTS_DIR, f"{playlist_name}_cover.txt")
            if os.path.exists(settings_file):
                with open(settings_file, 'r') as f:
                    return f.read().strip()
        except Exception: pass
        return None

    def on_set_playlist_cover(self, button):
        if not hasattr(self, 'active_playlist') or not self.active_playlist:
            print("Сначала выберите или создайте плейлист")
            return
        dialog = Gtk.FileDialog()
        dialog.set_title("Выберите обложку для плейлиста (GIF/IMG)")
        img_filter = Gtk.FileFilter()
        img_filter.set_name("Изображения и GIF")
        img_filter.add_mime_type("image/*")
        img_filter.add_pattern("*.gif")
        img_filter.add_pattern("*.webp")
        img_filter.add_pattern("*.apng")
        dialog.set_default_filter(img_filter)
        dialog.open(self.window, None, self.on_playlist_cover_selected)

    def on_playlist_cover_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file and hasattr(self, 'active_playlist'):
                cover_path = file.get_path()
                settings_file = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}_cover.txt")
                with open(settings_file, 'w') as f:
                    f.write(cover_path)
                self.update_cover()
                print(f"✅ Обложка плейлиста '{self.active_playlist}' установлена")
        except Exception: pass

    def find_cover_for_track(self, track_path):
        folder = os.path.dirname(track_path)
        if not folder: return None
        cover_names = ["cover.jpg", "cover.png", "folder.jpg", "folder.png", 
                       "front.jpg", "front.png", "Cover.jpg", "Cover.png",
                       "Folder.jpg", "Folder.png", "Front.jpg", "Front.png",
                       "COVER.jpg", "COVER.png", "cover.gif", "folder.gif"]
        for name in cover_names:
            path = os.path.join(folder, name)
            if os.path.isfile(path): return path
        return None

    # ========== УПРАВЛЕНИЕ ПЛЕЙЛИСТАМИ ==========
    def load_settings(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r') as f:
                    settings = json.load(f)
                    self.active_playlist = settings.get("active_playlist", "")
                    self.current_theme = settings.get("theme", "dark")
                    self.accent_color = settings.get("accent_color", "#89b4fa")
                    self.bg_image = settings.get("bg_image", None)
                    self.panel_opacity = settings.get("panel_opacity", 0.85)
                    self.cover_size = settings.get("cover_size", 200)
                    self.proxy_url = settings.get("proxy_url", "")
        except Exception as e:
            print(f"Ошибка загрузки настроек: {e}")

    def save_settings(self):
        try:
            settings = {
                "active_playlist": self.active_playlist,
                "theme": self.current_theme,
                "accent_color": self.accent_color,
                "bg_image": self.bg_image,
                "panel_opacity": self.panel_opacity,
                "cover_size": self.cover_size,
                "proxy_url": self.proxy_url
            }
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(settings, f)
        except Exception as e:
            print(f"Ошибка сохранения настроек: {e}")

    def load_all_playlists(self):
        self.playlists = {}
        self.playlist_names = []
        if not os.path.exists(PLAYLISTS_DIR): return
        for filename in sorted(os.listdir(PLAYLISTS_DIR)):
            if filename.endswith(".json"):
                name = filename[:-5]
                filepath = os.path.join(PLAYLISTS_DIR, filename)
                try:
                    with open(filepath, 'r') as f:
                        data = json.load(f)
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
        label.set_ellipsize(3)
        row = Gtk.ListBoxRow()
        row.set_child(label)
        row.file_path = path
        self.playlist_list.append(row)
        self.update_playlist_info()

    def switch_playlist(self, name):
        if name not in self.playlists: return
        self.player.set_state(Gst.State.NULL)
        self.current_index = -1
        self.title_label.set_label("Нет выбранного трека")
        self.playlist.clear()
        children = []
        child = self.playlist_list.get_first_child()
        while child:
            children.append(child)
            child = child.get_next_sibling()
        for child in children:
            self.playlist_list.remove(child)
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
        for m in ("top", "bottom", "start", "end"): getattr(box, f"set_margin_{m}")(10)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Название плейлиста...")
        box.append(entry)
        btns = Gtk.Box(spacing=5)
        btn_ok = Gtk.Button(label="Создать")
        btn_cancel = Gtk.Button(label="Отмена")
        btns.append(btn_ok); btns.append(btn_cancel)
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

    # ========== ГОРЯЧИЕ КЛАВИШИ ==========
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
        except Exception: pass

    def seek_backward(self):
        try:
            position = self.player.query_position(Gst.Format.TIME)[1]
            new_pos = max(position - 10 * Gst.SECOND, 0)
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception: pass

    def change_volume(self, delta):
        if self.volume_element:
            current = self.volume_element.get_property("volume")
            new_vol = max(0.0, min(2.0, current + delta))
            self.volume_element.set_property("volume", new_vol)
            self._volume_changing = True
            self.volume_scale.set_value(new_vol)
            self._volume_changing = False

    # ========== DRAG & DROP ==========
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

    # ========== ПЛЕЙЛИСТ И M3U ==========
    def on_add_files(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить аудиофайлы")
        audio_filter = Gtk.FileFilter()
        audio_filter.set_name("Аудио файлы")
        audio_filter.add_mime_type("audio/*")
        dialog.set_default_filter(audio_filter)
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
        except Exception: pass

    def on_open_m3u(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Открыть плейлист M3U")
        m3u_filter = Gtk.FileFilter()
        m3u_filter.set_name("Плейлисты M3U (*.m3u, *.m3u8)")
        m3u_filter.add_pattern("*.m3u")
        m3u_filter.add_pattern("*.m3u8")
        dialog.set_default_filter(m3u_filter)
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
        except Exception: pass

    def parse_m3u(self, m3u_path):
        m3u_dir = os.path.dirname(m3u_path)
        added = 0
        try:
            with open(m3u_path, 'r', encoding='utf-8', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'): continue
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
        if row is None: return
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

    def on_playlist_right_click(self, gesture, n_press, x, y):
        row = self.playlist_list.get_row_at_y(y)
        if row:
            self.playlist_list.select_row(row)
            menu_model = self.create_playlist_menu()
            popover = Gtk.PopoverMenu.new_from_model(menu_model)
            popover.set_parent(self.window)
            rect = Gdk.Rectangle()
            rect.x = int(x)
            rect.y = int(y)
            rect.width = 1
            rect.height = 1
            popover.set_pointing_to(rect)
            popover.popup()

    def create_playlist_menu(self):
        action_group = Gio.SimpleActionGroup()
        action = Gio.SimpleAction.new("delete-pl-track", None)
        action.connect("activate", lambda *args: self.on_remove_track(None))
        action_group.add_action(action)
        self.window.insert_action_group("pl", action_group)
        menu = Gio.Menu()
        item = Gio.MenuItem.new("Удалить из плейлиста", "pl.delete-pl-track")
        menu.append_item(item)
        return menu

    def on_track_activated(self, listbox, row):
        index = row.get_index()
        if 0 <= index < len(self.playlist):
            self.play_index(index)

    def play_index(self, index):
        if index < 0 or index >= len(self.playlist): return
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
        if row: self.playlist_list.select_row(row)

    def update_playlist_info(self):
        self.playlist_info.set_label(f"Треков: {len(self.playlist)}")

    # ========== УПРАВЛЕНИЕ ВОСПРОИЗВЕДЕНИЕМ ==========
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
        if not self.playlist: return
        new_index = self.current_index - 1
        if new_index < 0: new_index = len(self.playlist) - 1
        self.play_index(new_index)

    def on_next(self, button):
        if not self.playlist: return
        new_index = self.current_index + 1
        if new_index >= len(self.playlist): new_index = 0
        self.play_index(new_index)

    def on_volume_changed(self, scale):
        if self._volume_changing: return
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
            except Exception: pass
        return True

    def format_time(self, seconds):
        return f"{seconds // 60}:{seconds % 60:02d}"

    def on_progress_changed(self, scale):
        if self._updating: return
        try:
            ok, duration = self.player.query_duration(Gst.Format.TIME)
            if ok and duration > 0:
                new_pos = int((scale.get_value() / 100) * duration)
                self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception: pass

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