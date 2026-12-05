#!/usr/bin/env python3
"""Plastic Player — музыкальный плеер для Linux (GTK4 + GStreamer)

Возможности:
  • Воспроизведение аудио (MP3, FLAC, OGG, WAV ...) через GStreamer playbin
  • Плейлист: добавление файлов/папок, выбор строки, удаление, автостарт следующего трека
  • Метаданные и обложки через mutagen (MP3/ID3 APIC, FLAC picture, M4A covr, OGG METADATA_BLOCK_PICTURE)
  • Сохранение плейлиста между запусками (~/.config/plastic-player/playlist.json)
"""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gst', '1.0')

from gi.repository import Gtk, Gdk, GdkPixbuf, Gst, GLib, Pango
import os
import json

try:
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None
    print("mutagen не установлен — метаданные и обложки будут недоступны")

Gst.init(None)

AUDIO_EXTS = {'.mp3', '.flac', '.ogg', '.oga', '.opus', '.wav', '.m4a', '.aac', '.wma'}
CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), 'plastic-player')
PLAYLIST_FILE = os.path.join(CONFIG_DIR, 'playlist.json')
THEME_FILE = os.path.join(CONFIG_DIR, 'theme.json')

DEFAULT_THEME = {
    "window_bg": "#1e1e2e",            # фон всего окна (hex)
    "track_title_color": "#ffffff",   # цвет текста названий треков в списке
    "row_bg_enabled": False,          # менять ли фон строк списка
    "row_bg": "#313244",              # фон строк плейлиста (hex или путь к картинке)
}


def _is_hex_color(s):
    s = (s or '').strip()
    if not s.startswith('#'):
        return False
    body = s[1:]
    return len(body) in (3, 6, 8) and all(c in '0123456789abcdefABCDEF' for c in body)


def _css_color(value, fallback):
    """Приводит значение к CSS-цвету; если это файл картинки — возвращает None."""
    v = (value or '').strip()
    if _is_hex_color(v):
        return v
    if v.lower().startswith('rgb'):
        return v
    if v and os.path.isfile(os.path.expanduser(v)):
        return None  # фон-картинка обрабатывается отдельно
    return fallback


# ---------------------------------------------------------------- metadata ---

def _cover_bytes_from_tags(tags):
    """Пытаемся вытащить байты картинки из тегов разных форматов."""
    if tags is None:
        return None
    # FLAC / Ogg (mutagen отдаёт список Picture напрямую)
    try:
        pics = tags.get('pictures')
        if pics:
            data = getattr(pics[0], 'data', None)
            if data:
                return bytes(data)
    except Exception:
        pass
    # MP3 (ID3v2): кадр APIC
    try:
        for key in tags.keys():
            if str(key).startswith('APIC'):
                data = getattr(tags[key], 'data', None)
                if data:
                    return bytes(data)
    except Exception:
        pass
    # M4A: covr
    try:
        pic = tags.get('covr')
        if pic is not None:
            item = pic[0] if hasattr(pic, '__getitem__') else pic
            raw = getattr(item, 'data', None)
            if raw is None:
                raw = bytes(item)
            return bytes(raw)
    except Exception:
        pass
    # OGG: base64 в теге METADATA_BLOCK_PICTURE
    try:
        mbp = tags.get('METADATA_BLOCK_PICTURE')
        if mbp:
            import base64, struct
            raw = base64.b64decode(str(mbp[0]))
            off = 4                      # picture type
            dlen = struct.unpack('>I', raw[off:off + 4])[0]; off += 4
            off += dlen                  # mime
            slen = struct.unpack('>I', raw[off:off + 4])[0]; off += 4 + slen
            off += 16                    # width/height/depth/colors
            dlen = struct.unpack('>I', raw[off:off + 4])[0]; off += 4
            return raw[off:off + dlen]   # данные изображения
    except Exception:
        pass
    return None


def _cover_bytes_from_file(path):
    """Возвращает байты обложки, перебирая все контейнеры mutagen."""
    if MutagenFile is None:
        return None
    try:
        audio = MutagenFile(path)
    except Exception:
        return None
    if audio is None:
        return None
    # у FLAC pictures доступны как атрибут файла (не в tags)
    pics = getattr(audio, 'pictures', None)
    if pics:
        data = getattr(pics[0], 'data', None)
        if data:
            return bytes(data)
    seen = []
    containers = [getattr(audio, 'tags', None)]
    for c in getattr(audio, 'containers', []) or []:
        containers.append(getattr(c, 'tags', None))
    for tags in containers:
        if tags is None or any(tags is s for s in seen):
            continue
        seen.append(tags)
        data = _cover_bytes_from_tags(tags)
        if data:
            return data
    return None


def load_cover_pixbuf(path, size=220):
    """Возвращает GdkPixbuf с обложкой из тегов файла или None."""
    data = _cover_bytes_from_file(path)
    if not data:
        return None
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        pb = loader.get_pixbuf()
        return scale_pixbuf(pb, size) if pb else None
    except Exception:
        return None


def scale_pixbuf(pixbuf, size):
    if pixbuf is None:
        return None
    w, h = pixbuf.get_width(), pixbuf.get_height()
    if max(w, h) > size:
        factor = size / max(w, h)
        return pixbuf.scale_simple(
            max(1, int(w * factor)), max(1, int(h * factor)),
            GdkPixbuf.InterpType.BILINEAR)
    return pixbuf


def read_metadata(path):
    """Возвращает dict(title, artist, album)."""
    meta = {'title': os.path.basename(path), 'artist': '', 'album': ''}
    if MutagenFile is None:
        return meta
    try:
        audio = MutagenFile(path)
    except Exception:
        return meta
    if audio is None or audio.tags is None:
        return meta
    tags = audio.tags

    def pick(*keys):
        for k in keys:
            try:
                v = tags.get(k)
            except Exception:
                v = None
            if v:
                s = str(v[0] if isinstance(v, list) else v).strip()
                if s:
                    return s
        return ''

    meta['title'] = pick('TIT2', 'TITLE', '\xa9nam') or meta['title']
    meta['artist'] = pick('TPE1', 'ARTIST', '\xa9ART')
    meta['album'] = pick('TALB', 'ALBUM', '\xa9alb')
    meta['date'] = pick('TDRC', 'DATE', 'TYER', '\xa9day')
    meta['tracknumber'] = pick('TRCK', 'TRACKNUMBER', '\xa9trk')
    return meta


def write_metadata(path, title=None, artist=None, album=None):
    """Записывает теги в файл. Возвращает True при успехе."""
    if MutagenFile is None:
        return False
    ext = os.path.splitext(path)[1].lower()
    try:
        audio = MutagenFile(path)
        if audio is None:
            return False
        if audio.tags is None:
            try:
                audio.add_tags()
            except Exception:
                pass

        if type(audio).__name__ == 'MP3':
            # MP3/ID3v2: пишем напрямую текстовые кадры (UTF-8)
            from mutagen.id3 import TIT2, TPE1, TALB
            frames = {'title': ('TIT2', TIT2), 'artist': ('TPE1', TPE1),
                      'album': ('TALB', TALB)}
            for key, value in (('title', title), ('artist', artist), ('album', album)):
                if value is None:
                    continue
                frame_id, frame_cls = frames[key]
                value = str(value).strip()
                if value:
                    audio.tags.add(frame_cls(encoding=3, text=value))
                else:
                    audio.tags.delall(frame_id)
        else:
            mapping = {'title': title, 'artist': artist, 'album': album}
            for key, value in mapping.items():
                if value is None:
                    continue
                value = str(value).strip()
                done = False
                for k in (key, key.upper()):
                    try:
                        if value:
                            audio[k] = [value]
                        elif k in audio:
                            del audio[k]
                        done = True
                        break
                    except Exception:
                        continue
                if not done:
                    return False
        audio.save()
        return True
    except Exception as e:
        print(f"Не удалось записать теги: {e}")
        return False


def set_cover(path, image_path):
    """Записывает картинку из image_path как обложку в теги файла."""
    if MutagenFile is None:
        return False
    try:
        with open(image_path, 'rb') as f:
            data = f.read()
        if not data:
            return False
        mime = 'image/jpeg'
        ext = os.path.splitext(image_path)[1].lower()
        if ext in ('.png',):
            mime = 'image/png'
        elif ext in ('.webp',):
            mime = 'image/webp'

        audio = MutagenFile(path)
        if audio is None:
            return False
        fmt = type(audio).__name__
        if fmt == 'MP3':
            from mutagen.id3 import ID3, APIC, error as id3error
            try:
                tags = ID3(path)
            except id3error:
                tags = ID3()
            # заменяем все существующие APIC
            for key in list(tags.keys()):
                if str(key).startswith('APIC'):
                    del tags[key]
            tags.add(APIC(encoding=3, mime=mime, type=3, description='Cover', data=data))
            tags.save(path)
            return True
        if fmt in ('FLAC', 'OggVorbis', 'Opus', 'OGG'):
            from mutagen.flac import Picture
            pic = Picture()
            pic.data = data
            pic.type = 3
            pic.mime = mime
            if mime == 'image/png':
                try:
                    import struct
                    pic.width = struct.unpack('>I', data[16:20])[0]
                    pic.height = struct.unpack('>I', data[20:24])[0]
                    pic.depth = 8 * data[25] if len(data) > 25 else 24
                except Exception:
                    pass
            if fmt == 'FLAC':
                audio.clear_pictures()
                audio.add_picture(pic)
            else:
                import base64
                pic_bytes = pic.write()
                audio['METADATA_BLOCK_PICTURE'] = [base64.b64encode(pic_bytes).decode()]
            audio.save()
            return True
        if fmt == 'MP4' or path.lower().endswith(('.m4a', '.aac')):
            from mutagen.mp4 import MP4Cover
            audio['covr'] = [MP4Cover(data, imageformat=(
                MP4Cover.FORMAT_PNG if mime == 'image/png' else MP4Cover.FORMAT_JPEG))]
            audio.save()
            return True
        print(f"Установка обложки не поддерживается для формата {fmt}")
        return False
    except Exception as e:
        print(f"Не удалось установить обложку: {e}")
        return False


def remove_cover(path):
    """Удаляет встроенную обложку из тегов файла."""
    if MutagenFile is None:
        return False
    try:
        audio = MutagenFile(path)
        if audio is None or audio.tags is None:
            return True
        fmt = type(audio).__name__
        if fmt == 'MP3':
            for key in list(audio.tags.keys()):
                if str(key).startswith('APIC'):
                    del audio.tags[key]
        elif fmt == 'FLAC':
            audio.clear_pictures()
        elif fmt in ('OggVorbis', 'Opus', 'OGG'):
            for key in ('metadata_block_picture', 'METADATA_BLOCK_PICTURE'):
                try:
                    if key in audio.tags:
                        del audio.tags[key]
                except Exception:
                    pass
        elif fmt == 'MP4':
            try:
                del audio.tags['covr']
            except Exception:
                pass
        audio.save()
        return True
    except Exception as e:
        print(f"Не удалось удалить обложку: {e}")
        return False


# ------------------------------------------------------------------- app ----

class PlasticPlayer(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.plastic.player")
        self._updating = False          # защита от рекурсии прогресса
        self._volume_changing = False   # защита от рекурсии громкости
        self.volume_element = None
        self.playlist = []              # список путей
        self.current_index = -1
        self.is_playing = False
        self.theme = dict(DEFAULT_THEME)
        self.css_provider = Gtk.CssProvider()

    def do_activate(self):
        self.window = Gtk.ApplicationWindow(application=self)
        self.window.set_title("Plastic Player")
        self.window.set_default_size(900, 560)

        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            self.css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.load_theme()

        # --- GStreamer ---
        self.player = Gst.ElementFactory.make("playbin", "player")
        audio_sink = Gst.ElementFactory.make("autoaudiosink", "audio_sink")
        volume_elem = Gst.ElementFactory.make("volume", "volume_elem")
        volume_elem.set_property("volume", 1.0)

        audio_bin = Gst.Bin.new("audio_bin")
        audio_bin.add(volume_elem)
        audio_bin.add(audio_sink)
        volume_elem.link(audio_sink)
        sink_pad = volume_elem.get_static_pad("sink")
        audio_bin.add_pad(Gst.GhostPad.new("sink", sink_pad))

        self.player.set_property("audio-sink", audio_bin)
        self.volume_element = volume_elem

        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", self.on_eos)
        bus.connect("message::error", self.on_error)

        self.build_ui()
        self.load_playlist()
        self.window.present()

        GLib.timeout_add(500, self.update_progress)

    # ------------------------------------------------------------------ UI --

    def build_ui(self):
        toplevel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        toplevel.add_css_class("plastic-root")
        self.window.set_child(toplevel)

        # === Левая панель: обложка + метаданные + транспорт ===
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.add_css_class("plastic-sidebar")
        left.set_margin_top(16)
        left.set_margin_bottom(16)
        left.set_margin_start(16)
        left.set_margin_end(8)
        left.set_size_request(300, -1)
        toplevel.append(left)

        self.cover_frame = Gtk.Frame()
        self.cover_image = Gtk.Image()
        self.cover_image.set_size_request(220, 220)
        self.cover_image.set_from_icon_name("audio-x-generic-symbolic")
        self.cover_image.set_pixel_size(96)
        self.cover_frame.set_child(self.cover_image)
        self.cover_frame.set_halign(Gtk.Align.CENTER)
        left.append(self.cover_frame)

        self.title_label = Gtk.Label(label="Нет выбранного трека")
        self.title_label.set_wrap(True)
        self.title_label.set_justify(Gtk.Justification.CENTER)
        self.title_label.add_css_class("title-2")
        left.append(self.title_label)

        self.artist_label = Gtk.Label(label="")
        self.artist_label.add_css_class("dim-label")
        left.append(self.artist_label)

        self.album_label = Gtk.Label(label="")
        self.album_label.add_css_class("dim-label")
        left.append(self.album_label)

        self.progress = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.progress.set_value(0)
        self.progress.set_draw_value(False)
        self.progress.connect("value-changed", self.on_progress_changed)
        left.append(self.progress)

        self.time_label = Gtk.Label(label="0:00 / 0:00")
        self.time_label.add_css_class("dim-label")
        left.append(self.time_label)

        controls = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        controls.set_halign(Gtk.Align.CENTER)

        prev_btn = Gtk.Button(label="⏮")
        prev_btn.set_tooltip_text("Предыдущий трек")
        prev_btn.connect("clicked", lambda b: self.play_relative(-1))
        controls.append(prev_btn)

        self.play_btn = Gtk.Button(label="▶ Играть")
        self.play_btn.connect("clicked", self.on_play_pause)
        controls.append(self.play_btn)

        next_btn = Gtk.Button(label="⏭")
        next_btn.set_tooltip_text("Следующий трек")
        next_btn.connect("clicked", lambda b: self.play_relative(1))
        controls.append(next_btn)

        stop_btn = Gtk.Button(label="⏹ Стоп")
        stop_btn.connect("clicked", self.on_stop)
        controls.append(stop_btn)
        left.append(controls)

        vol_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        vol_box.append(Gtk.Label(label="Громкость:"))
        self.volume_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 2.0, 0.05)
        self.volume_scale.set_value(1.0)
        self.volume_scale.set_draw_value(False)
        self.volume_scale.set_hexpand(True)
        self.volume_scale.connect("value-changed", self.on_volume_changed)
        vol_box.append(self.volume_scale)
        left.append(vol_box)

        # === Правая панель: плейлист ===
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.set_margin_top(16)
        right.set_margin_bottom(16)
        right.set_margin_start(8)
        right.set_margin_end(16)
        right.set_hexpand(True)
        toplevel.append(right)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lbl = Gtk.Label(label="Плейлист")
        lbl.add_css_class("title-4")
        lbl.set_hexpand(True)
        lbl.set_halign(Gtk.Align.START)
        header.append(lbl)

        add_files_btn = Gtk.Button(label="＋ Файлы")
        add_files_btn.connect("clicked", self.on_add_files)
        header.append(add_files_btn)

        add_dir_btn = Gtk.Button(label="＋ Папка")
        add_dir_btn.connect("clicked", self.on_add_folder)
        header.append(add_dir_btn)

        clear_btn = Gtk.Button(label="✕ Очистить")
        clear_btn.connect("clicked", self.on_clear_playlist)
        header.append(clear_btn)

        theme_btn = Gtk.Button(label="🎨 Оформление")
        theme_btn.set_tooltip_text("Настройка фона и цветов интерфейса")
        theme_btn.connect("clicked", self.on_open_theme_editor)
        header.append(theme_btn)
        right.append(header)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.connect("row-activated", self.on_row_activated)
        scrolled.set_child(self.listbox)
        right.append(scrolled)

        self.count_label = Gtk.Label(label="0 треков")
        self.count_label.add_css_class("dim-label")
        self.count_label.set_halign(Gtk.Align.START)
        right.append(self.count_label)

    def make_row(self, path):
        row = Gtk.ListBoxRow()
        row.add_css_class("plastic-row")
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_top(4)
        box.set_margin_bottom(4)
        box.set_margin_start(6)
        box.set_margin_end(6)

        thumb = Gtk.Image()
        thumb.set_size_request(40, 40)
        pb = load_cover_pixbuf(path, 40)
        if pb:
            thumb.set_from_pixbuf(pb)
        else:
            thumb.set_from_icon_name("audio-x-generic-symbolic")
            thumb.set_pixel_size(24)
        box.append(thumb)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        meta = read_metadata(path)
        t = Gtk.Label(label=meta['title'])
        t.add_css_class("plastic-track-title")
        t.set_ellipsize(Pango.EllipsizeMode.END)
        t.set_xalign(0)
        a = Gtk.Label(label=meta['artist'] or "Неизвестный исполнитель")
        a.set_ellipsize(Pango.EllipsizeMode.END)
        a.set_xalign(0)
        a.add_css_class("dim-label")
        a.add_css_class("caption")
        info.append(t)
        info.append(a)
        box.append(info)

        rm = Gtk.Button(label="🗑")
        rm.set_valign(Gtk.Align.CENTER)
        rm.set_tooltip_text("Убрать из плейлиста")
        rm.connect("clicked", self.on_remove_track, path)
        box.append(rm)

        edit = Gtk.Button(label="✎")
        edit.set_valign(Gtk.Align.CENTER)
        edit.set_tooltip_text("Редактировать теги и обложку")
        edit.connect("clicked", self.on_edit_tags, path)
        box.append(edit)

        row.set_child(box)
        row.track_path = path
        return row

    def refresh_playlist_view(self):
        child = self.listbox.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.listbox.remove(child)
            child = nxt
        for path in self.playlist:
            self.listbox.append(self.make_row(path))
        self.count_label.set_label(f"{len(self.playlist)} трек(ов)")
        self.highlight_current()

    def highlight_current(self):
        row = None
        if 0 <= self.current_index < len(self.playlist):
            row = self.listbox.get_row_at_index(self.current_index)
        self.listbox.select_row(row)

    # ------------------------------------------------------- playlist ops --

    def add_paths(self, paths):
        added = 0
        for p in paths:
            if p and os.path.isfile(p) and os.path.splitext(p)[1].lower() in AUDIO_EXTS:
                if p not in self.playlist:
                    self.playlist.append(p)
                    added += 1
        if added:
            self.refresh_playlist_view()
            self.save_playlist()
            if self.current_index == -1:
                self.play_index(0)

    def on_add_files(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить аудиофайлы")
        dialog.open_multiple(self.window, None, self._on_files_selected)

    def _on_files_selected(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
            self.add_paths([f.get_path() for f in files])
        except Exception as e:
            print(f"Ошибка выбора файлов: {e}")

    def on_add_folder(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить папку с музыкой")
        dialog.select_folder(self.window, None, self._on_folder_selected)

    def _on_folder_selected(self, dialog, result):
        try:
            folder = dialog.select_folder_finish(result)
            if not folder:
                return
            root = folder.get_path()
            found = []
            for dirpath, _, filenames in os.walk(root):
                for fn in sorted(filenames):
                    if os.path.splitext(fn)[1].lower() in AUDIO_EXTS:
                        found.append(os.path.join(dirpath, fn))
            found.sort()
            self.add_paths(found)
        except Exception as e:
            print(f"Ошибка выбора папки: {e}")

    def on_remove_track(self, button, path):
        if path in self.playlist:
            idx = self.playlist.index(path)
            self.playlist.remove(path)
            if idx < self.current_index:
                self.current_index -= 1
            elif idx == self.current_index:
                self.current_index = -1
                self.player.set_state(Gst.State.NULL)
                self.is_playing = False
                self.play_btn.set_label("▶ Играть")
                self.title_label.set_label("Нет выбранного трека")
                self.artist_label.set_label("")
                self.album_label.set_label("")
            self.refresh_playlist_view()
            self.save_playlist()

    def on_clear_playlist(self, button):
        self.playlist.clear()
        self.current_index = -1
        self.player.set_state(Gst.State.NULL)
        self.is_playing = False
        self.play_btn.set_label("▶ Играть")
        self.refresh_playlist_view()
        self.save_playlist()

    def on_row_activated(self, listbox, row):
        if row is not None and hasattr(row, 'track_path'):
            self.play_index(self.playlist.index(row.track_path))

    # ------------------------------------------------------ tag editor --

    def on_edit_tags(self, button, path):
        meta = read_metadata(path)

        dialog = Gtk.Dialog(title="Редактирование трека", transient_for=self.window, modal=True)
        dialog.add_buttons("Отмена", Gtk.ResponseType.CANCEL, "Сохранить", Gtk.ResponseType.OK)
        dialog.set_default_size(420, -1)

        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        entries = {}
        for i, (key, label) in enumerate((
                ('title', 'Название:'), ('artist', 'Исполнитель:'), ('album', 'Альбом:'))):
            lbl = Gtk.Label(label=label)
            lbl.set_xalign(1)
            ent = Gtk.Entry(text=meta.get(key, ''))
            ent.set_hexpand(True)
            grid.attach(lbl, 0, i, 1, 1)
            grid.attach(ent, 1, i, 1, 1)
            entries[key] = ent
        box.append(grid)

        # --- обложка ---
        cov_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        cov_box.set_margin_top(8)
        cover_img = Gtk.Image()
        pb = load_cover_pixbuf(path, 120)
        if pb:
            cover_img.set_from_pixbuf(pb)
        else:
            cover_img.set_from_icon_name("audio-x-generic-symbolic")
            cover_img.set_pixel_size(64)
        cov_box.append(cover_img)

        state = {'image': None}
        set_btn = Gtk.Button(label="Выбрать картинку…")
        rm_btn = Gtk.Button(label="Удалить обложку")
        btns = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        btns.append(set_btn)
        btns.append(rm_btn)
        cov_box.append(btns)
        box.append(cov_box)

        def on_pick(dialog_, result):
            try:
                f = dialog_.open_finish(result)
                p = f.get_path() if f else None
                if p:
                    state['image'] = p
                    img_pb = load_cover_pixbuf(p, 120)
                    if img_pb is None:
                        try:
                            img_pb = GdkPixbuf.Pixbuf.new_from_file_at_size(p, 120, 120)
                        except Exception:
                            img_pb = None
                    if img_pb:
                        cover_img.set_from_pixbuf(img_pb)
            except Exception:
                pass

        def on_set_clicked(b):
            fd = Gtk.FileDialog(title="Выберите изображение обложки")
            fd.open(self.window, None, on_pick)

        def on_remove_clicked(b):
            state['image'] = ''
            cover_img.set_from_icon_name("audio-x-generic-symbolic")
            cover_img.set_pixel_size(64)

        set_btn.connect("clicked", on_set_clicked)
        rm_btn.connect("clicked", on_remove_clicked)

        def on_response(dlg, resp):
            if resp == Gtk.ResponseType.OK:
                write_metadata(path,
                               title=entries['title'].get_text(),
                               artist=entries['artist'].get_text(),
                               album=entries['album'].get_text())
                if state['image']:
                    set_cover(path, state['image'])
                elif state['image'] == '':
                    remove_cover(path)
                if 0 <= self.current_index < len(self.playlist) and \
                        self.playlist[self.current_index] == path:
                    self.play_index(self.current_index)
                else:
                    self.refresh_playlist_view()
            dlg.destroy()

        dialog.connect("response", on_response)
        dialog.present()

    # ---------------------------------------------------------- theme ----

    def load_theme(self):
        if os.path.isfile(THEME_FILE):
            try:
                with open(THEME_FILE, encoding='utf-8') as f:
                    data = json.load(f)
                for k in DEFAULT_THEME:
                    if k in data:
                        self.theme[k] = data[k]
            except Exception as e:
                print(f"Не удалось загрузить тему: {e}")
        self.apply_theme()

    def save_theme(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(THEME_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.theme, f, ensure_ascii=False, indent=1)
        except Exception as e:
            print(f"Не удалось сохранить тему: {e}")

    def apply_theme(self):
        t = self.theme
        rules = []

        win_color = _css_color(t.get('window_bg'), None)
        win_img = t.get('window_bg', '').strip()
        if win_img and os.path.isfile(os.path.expanduser(win_img)):
            uri = GLib.filename_to_uri(os.path.abspath(os.path.expanduser(win_img)))
            rules.append(
                '.plastic-root { background-image: url("%s"); '
                'background-size: cover; background-position: center; }' % uri)
        elif win_color:
            rules.append('.plastic-root { background-color: %s; }' % win_color)

        title_color = _css_color(t.get('track_title_color'), None)
        if title_color:
            rules.append('.plastic-track-title { color: %s; }' % title_color)

        if t.get('row_bg_enabled'):
            row_val = str(t.get('row_bg', '')).strip()
            if row_val and os.path.isfile(os.path.expanduser(row_val)):
                uri = GLib.filename_to_uri(os.path.abspath(os.path.expanduser(row_val)))
                rules.append(
                    '.plastic-row { background-image: url("%s"); '
                    'background-size: cover; background-position: center; }' % uri)
            else:
                row_color = _css_color(row_val, None)
                if row_color:
                    rules.append('.plastic-row { background-color: %s; }' % row_color)
                    rules.append(
                        '.plastic-row:selected { background-color: %s; }' % row_color)

        css = "\n".join(rules)
        try:
            self.css_provider.load_from_string(css)
        except Exception as e:
            print(f"Ошибка применения CSS: {e}")

    def on_open_theme_editor(self, button):
        dialog = Gtk.Dialog(title="Настройка оформления", transient_for=self.window,
                            modal=True)
        dialog.add_buttons("Сбросить", Gtk.ResponseType.REJECT,
                           "Отмена", Gtk.ResponseType.CANCEL,
                           "Применить", Gtk.ResponseType.OK)
        dialog.set_default_size(460, -1)

        box = dialog.get_content_area()
        box.set_spacing(8)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        hint = Gtk.Label(label="Цвет — hex (#RRGGBB) или путь к картинке для фона")
        hint.add_css_class("dim-label")
        hint.add_css_class("caption")
        hint.set_wrap(True)
        hint.set_xalign(0)
        box.append(hint)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8)
        grid.set_margin_top(8)

        widgets = {}
        rows = [
            ('window_bg', 'Фон окна:'),
            ('track_title_color', 'Цвет названий треков:'),
            ('row_bg', 'Фон строк списка:'),
        ]
        for i, (key, label_text) in enumerate(rows):
            lbl = Gtk.Label(label=label_text)
            lbl.set_xalign(1)
            ent = Gtk.Entry(text=str(self.theme.get(key, '')))
            ent.set_hexpand(True)
            grid.attach(lbl, 0, i, 1, 1)
            grid.attach(ent, 1, i, 1, 1)
            pick = Gtk.Button(label="Картинка…")
            pick.set_tooltip_text("Выбрать изображение как фон")
            grid.attach(pick, 2, i, 1, 1)

            def on_pick(b, entry=ent):
                fd = Gtk.FileDialog(title="Выберите изображение фона")
                fd.open(self.window, None,
                        lambda d, res, e=entry: self._theme_pick_cb(d, res, e))
            pick.connect("clicked", on_pick)
            widgets[key] = ent

        chk = Gtk.CheckButton(label="Менять фон строк плейлиста")
        chk.set_active(bool(self.theme.get('row_bg_enabled')))
        grid.attach(chk, 1, len(rows), 2, 1)
        box.append(grid)

        def on_response(dlg, resp):
            if resp == Gtk.ResponseType.OK:
                self.theme['window_bg'] = widgets['window_bg'].get_text().strip()
                self.theme['track_title_color'] = widgets['track_title_color'].get_text().strip()
                self.theme['row_bg'] = widgets['row_bg'].get_text().strip()
                self.theme['row_bg_enabled'] = chk.get_active()
                self.apply_theme()
                self.save_theme()
            elif resp == Gtk.ResponseType.REJECT:
                self.theme = dict(DEFAULT_THEME)
                self.apply_theme()
                self.save_theme()
            dlg.destroy()

        dialog.connect("response", on_response)
        dialog.present()

    def _theme_pick_cb(self, dialog, result, entry):
        try:
            f = dialog.open_finish(result)
            if f:
                p = f.get_path()
                if p:
                    entry.set_text(p)
        except Exception:
            pass

    def save_playlist(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(PLAYLIST_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.playlist, f, ensure_ascii=False, indent=1)
        except Exception as e:
            print(f"Не удалось сохранить плейлист: {e}")

    def load_playlist(self):
        if not os.path.isfile(PLAYLIST_FILE):
            return
        try:
            with open(PLAYLIST_FILE, encoding='utf-8') as f:
                paths = json.load(f)
            self.playlist = [p for p in paths if os.path.isfile(p)]
            self.refresh_playlist_view()
        except Exception as e:
            print(f"Не удалось загрузить плейлист: {e}")

    # ------------------------------------------------------------ playback --

    def play_index(self, index):
        if not (0 <= index < len(self.playlist)):
            return
        path = self.playlist[index]
        self.current_index = index
        self.player.set_state(Gst.State.NULL)
        self.player.set_property("uri", GLib.filename_to_uri(path))
        self.player.set_state(Gst.State.PLAYING)
        self.is_playing = True
        self.play_btn.set_label("⏸ Пауза")

        meta = read_metadata(path)
        self.title_label.set_label(meta['title'])
        self.artist_label.set_label(meta['artist'])
        self.album_label.set_label(meta['album'])

        pb = load_cover_pixbuf(path, 220)
        if pb:
            self.cover_image.set_from_pixbuf(pb)
        else:
            self.cover_image.set_from_icon_name("audio-x-generic-symbolic")

        self.highlight_current()

    def play_relative(self, delta):
        if not self.playlist:
            return
        nxt = self.current_index + delta
        if 0 <= nxt < len(self.playlist):
            self.play_index(nxt)

    def on_play_pause(self, button):
        if self.current_index == -1:
            if self.playlist:
                self.play_index(0)
            return
        if self.is_playing:
            self.player.set_state(Gst.State.PAUSED)
            self.is_playing = False
            self.play_btn.set_label("▶ Играть")
        else:
            self.player.set_state(Gst.State.PLAYING)
            self.is_playing = True
            self.play_btn.set_label("⏸ Пауза")

    def on_stop(self, button):
        self.player.set_state(Gst.State.NULL)
        self.is_playing = False
        self.play_btn.set_label("▶ Играть")
        self.progress.set_value(0)
        self.time_label.set_label("0:00 / 0:00")

    def on_volume_changed(self, scale):
        if self._volume_changing:
            return
        if self.volume_element:
            self.volume_element.set_property("volume", scale.get_value())

    def update_progress(self):
        state = self.player.get_state(0)[1]
        if state == Gst.State.PLAYING:
            try:
                position = self.player.query_position(Gst.Format.TIME)[1]
                duration = self.player.query_duration(Gst.Format.TIME)[1]
                if duration > 0:
                    self._updating = True
                    self.progress.set_value((position / duration) * 100)
                    self._updating = False
                    pos_sec = position // Gst.SECOND
                    dur_sec = duration // Gst.SECOND
                    self.time_label.set_label(
                        f"{self.format_time(pos_sec)} / {self.format_time(dur_sec)}")
            except Exception:
                pass
        return True

    @staticmethod
    def format_time(seconds):
        mins = seconds // 60
        secs = seconds % 60
        return f"{mins}:{secs:02d}"

    def on_progress_changed(self, scale):
        if self._updating:
            return
        try:
            duration = self.player.query_duration(Gst.Format.TIME)[1]
            if duration > 0:
                new_pos = int((scale.get_value() / 100) * duration)
                self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
        except Exception:
            pass

    def on_eos(self, bus, message):
        if self.current_index + 1 < len(self.playlist):
            self.play_index(self.current_index + 1)
        else:
            self.player.set_state(Gst.State.NULL)
            self.is_playing = False
            self.play_btn.set_label("▶ Играть")
            self.progress.set_value(0)

    def on_error(self, bus, message):
        err, debug = message.parse_error()
        print(f"Ошибка GStreamer: {err.message}")


if __name__ == "__main__":
    app = PlasticPlayer()
    app.run(None)
