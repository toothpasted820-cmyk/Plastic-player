#!/usr/bin/env python3
<<<<<<< HEAD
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
=======
"""Plastic Player — музыкальный плеер с Material-иконками, Bandcamp и прокси.

Требует: Python 3, PyGObject (GTK >= 4.10), GStreamer 1.0, python3-cairo.
Опционально: yt-dlp (SoundCloud/YouTube), PySocks (SOCKS-прокси для urllib).
"""
import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Gst', '1.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import Gtk, Gst, GLib, GdkPixbuf, Gdk, Gio, Pango
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
import os
import io
import json
<<<<<<< HEAD

try:
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None
    print("mutagen не установлен — метаданные и обложки будут недоступны")
=======
import time
import math
import threading
import urllib.request
import urllib.parse
import re
import html as html_lib
import logging
from datetime import datetime
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

try:
    import cairo
    HAS_CAIRO = True
except ImportError:
    HAS_CAIRO = False

Gst.init(None)

<<<<<<< HEAD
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
=======
log = logging.getLogger("plastic-player")


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "plastic-player")
PLAYLISTS_DIR = os.path.join(CONFIG_DIR, "playlists")
LIBRARY_FILE = os.path.join(CONFIG_DIR, "library.json")
PROFILE_FILE = os.path.join(CONFIG_DIR, "profile.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")

GIF_TICK_MS = 40
UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9,ru;q=0.8"}
SEEK_JUMP_SEC = 10
LISTEN_DELTA_MAX = 2.0
DEFAULT_PLAYLIST = "Downloads"
AUDIO_EXTS = ('.mp3', '.flac', '.ogg', '.wav', '.m4a', '.opus')

PROXIED_HOSTS = ("youtube.com", "youtu.be", "googlevideo.com",
                 "soundcloud.com", "sndcdn.com", "archive.org")


def resolve_downloads_dir():
    preferred = os.path.join(os.path.expanduser("~"), "Music", "PlasticPlayer")
    fallback = os.path.join(
        os.environ.get("XDG_DATA_HOME",
                       os.path.join(os.path.expanduser("~"), ".local", "share")),
        "plastic-player", "downloads")
    for d in (preferred, fallback):
        try:
            os.makedirs(d, exist_ok=True)
            if os.access(d, os.W_OK):
                return d
        except OSError:
            continue
    return fallback


def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def rgb_to_hex(r, g, b):
    return '#{:02x}{:02x}{:02x}'.format(int(r * 255), int(g * 255), int(b * 255))


def get_timeval():
    """GLib.TimeVal устарел. Если его нет — None (= текущее время)."""
    try:
        tv = GLib.TimeVal()
    except (AttributeError, TypeError):
        return None
    if hasattr(GLib, "get_real_time"):
        us = GLib.get_real_time()
    else:
        us = int(time.time() * 1_000_000)
    tv.tv_sec = us // 1_000_000
    tv.tv_usec = us % 1_000_000
    return tv


def load_css(provider, css):
    """GTK 4.12+: load_from_string; на более старых — load_from_data."""
    if hasattr(provider, "load_from_string"):
        provider.load_from_string(css)
    else:
        provider.load_from_data(css.encode())


def clear_listbox(listbox):
    children = []
    child = listbox.get_first_child()
    while child:
        children.append(child)
        child = child.get_next_sibling()
    for child in children:
        listbox.remove(child)


def clear_box(box):
    child = box.get_first_child()
    while child:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


# ============================================================
#  MATERIAL-ИКОНКИ (Cairo, без внешних файлов)
# ============================================================
def make_icon(name, size=60, color=(0.80, 0.84, 0.96)):
    """Рисует Material-подобный глиф. size — физический размер растра."""
    if not HAS_CAIRO:
        return None
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.set_source_rgba(color[0], color[1], color[2], 1.0)
    cr.set_line_width(max(1.4, size * 0.085))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    s = float(size)
    c = s / 2.0

    if name == "play":
        cr.move_to(s * 0.34, s * 0.24)
        cr.line_to(s * 0.78, c)
        cr.line_to(s * 0.34, s * 0.76)
        cr.close_path()
        cr.fill()
    elif name == "pause":
        w = s * 0.13
        cr.rectangle(s * 0.31, s * 0.26, w, s * 0.48)
        cr.fill()
        cr.rectangle(s * 0.56, s * 0.26, w, s * 0.48)
        cr.fill()
    elif name == "stop":
        cr.rectangle(s * 0.29, s * 0.29, s * 0.42, s * 0.42)
        cr.fill()
    elif name == "prev":
        cr.rectangle(s * 0.24, s * 0.26, s * 0.09, s * 0.48)
        cr.fill()
        cr.move_to(s * 0.76, s * 0.26)
        cr.line_to(s * 0.42, c)
        cr.line_to(s * 0.76, s * 0.74)
        cr.close_path()
        cr.fill()
    elif name == "next":
        cr.rectangle(s * 0.67, s * 0.26, s * 0.09, s * 0.48)
        cr.fill()
        cr.move_to(s * 0.24, s * 0.26)
        cr.line_to(s * 0.58, c)
        cr.line_to(s * 0.24, s * 0.74)
        cr.close_path()
        cr.fill()
    elif name == "add":
        cr.move_to(c, s * 0.26)
        cr.line_to(c, s * 0.74)
        cr.move_to(s * 0.26, c)
        cr.line_to(s * 0.74, c)
        cr.stroke()
    elif name == "trash":
        cr.move_to(s * 0.22, s * 0.30)
        cr.line_to(s * 0.78, s * 0.30)
        cr.stroke()
        cr.move_to(s * 0.40, s * 0.22)
        cr.line_to(s * 0.60, s * 0.22)
        cr.stroke()
        cr.move_to(s * 0.30, s * 0.32)
        cr.line_to(s * 0.34, s * 0.78)
        cr.line_to(s * 0.66, s * 0.78)
        cr.line_to(s * 0.70, s * 0.32)
        cr.stroke()
        cr.move_to(s * 0.44, s * 0.42)
        cr.line_to(s * 0.45, s * 0.68)
        cr.move_to(s * 0.56, s * 0.42)
        cr.line_to(s * 0.55, s * 0.68)
        cr.stroke()
    elif name == "save":
        cr.move_to(s * 0.24, s * 0.24)
        cr.line_to(s * 0.64, s * 0.24)
        cr.line_to(s * 0.76, s * 0.36)
        cr.line_to(s * 0.76, s * 0.76)
        cr.line_to(s * 0.24, s * 0.76)
        cr.close_path()
        cr.stroke()
        cr.rectangle(s * 0.36, s * 0.24, s * 0.24, s * 0.16)
        cr.fill()
        cr.rectangle(s * 0.36, s * 0.54, s * 0.28, s * 0.22)
        cr.stroke()
    elif name == "folder":
        cr.move_to(s * 0.20, s * 0.32)
        cr.line_to(s * 0.40, s * 0.32)
        cr.line_to(s * 0.47, s * 0.41)
        cr.line_to(s * 0.80, s * 0.41)
        cr.line_to(s * 0.80, s * 0.72)
        cr.line_to(s * 0.20, s * 0.72)
        cr.close_path()
        cr.stroke()
    elif name == "search":
        cr.arc(s * 0.44, s * 0.44, s * 0.20, 0, 2 * math.pi)
        cr.stroke()
        cr.move_to(s * 0.59, s * 0.59)
        cr.line_to(s * 0.77, s * 0.77)
        cr.stroke()
    elif name == "download":
        cr.move_to(c, s * 0.22)
        cr.line_to(c, s * 0.58)
        cr.stroke()
        cr.move_to(s * 0.35, s * 0.44)
        cr.line_to(c, s * 0.60)
        cr.line_to(s * 0.65, s * 0.44)
        cr.stroke()
        cr.move_to(s * 0.24, s * 0.76)
        cr.line_to(s * 0.76, s * 0.76)
        cr.stroke()
    elif name == "settings":
        cr.arc(c, c, s * 0.13, 0, 2 * math.pi)
        cr.stroke()
        for i in range(8):
            a = i * math.pi / 4.0
            cr.move_to(c + math.cos(a) * s * 0.22, c + math.sin(a) * s * 0.22)
            cr.line_to(c + math.cos(a) * s * 0.31, c + math.sin(a) * s * 0.31)
        cr.stroke()
    elif name == "library":
        cr.rectangle(s * 0.24, s * 0.26, s * 0.10, s * 0.48)
        cr.stroke()
        cr.rectangle(s * 0.40, s * 0.26, s * 0.10, s * 0.48)
        cr.stroke()
        cr.save()
        cr.translate(s * 0.66, s * 0.50)
        cr.rotate(0.22)
        cr.rectangle(-s * 0.05, -s * 0.24, s * 0.10, s * 0.48)
        cr.stroke()
        cr.restore()
    elif name == "person":
        cr.arc(c, s * 0.36, s * 0.13, 0, 2 * math.pi)
        cr.stroke()
        cr.arc(c, s * 0.84, s * 0.26, math.pi, 2 * math.pi)
        cr.stroke()
    elif name == "music":
        cr.arc(s * 0.34, s * 0.68, s * 0.10, 0, 2 * math.pi)
        cr.fill()
        cr.arc(s * 0.68, s * 0.60, s * 0.10, 0, 2 * math.pi)
        cr.fill()
        cr.move_to(s * 0.44, s * 0.68)
        cr.line_to(s * 0.44, s * 0.28)
        cr.line_to(s * 0.78, s * 0.21)
        cr.line_to(s * 0.78, s * 0.60)
        cr.stroke()
    elif name == "globe":
        cr.arc(c, c, s * 0.26, 0, 2 * math.pi)
        cr.stroke()
        cr.save()
        cr.translate(c, c)
        cr.scale(0.45, 1.0)
        cr.arc(0, 0, s * 0.26, 0, 2 * math.pi)
        cr.restore()
        cr.stroke()
        cr.move_to(s * 0.24, c)
        cr.line_to(s * 0.76, c)
        cr.stroke()
    elif name == "image":
        cr.rectangle(s * 0.20, s * 0.26, s * 0.60, s * 0.48)
        cr.stroke()
        cr.arc(s * 0.36, s * 0.40, s * 0.055, 0, 2 * math.pi)
        cr.fill()
        cr.move_to(s * 0.24, s * 0.70)
        cr.line_to(s * 0.42, s * 0.52)
        cr.line_to(s * 0.54, s * 0.63)
        cr.line_to(s * 0.65, s * 0.49)
        cr.line_to(s * 0.76, s * 0.62)
        cr.stroke()
    elif name == "close":
        cr.move_to(s * 0.30, s * 0.30)
        cr.line_to(s * 0.70, s * 0.70)
        cr.move_to(s * 0.70, s * 0.30)
        cr.line_to(s * 0.30, s * 0.70)
        cr.stroke()
    elif name == "refresh":
        cr.arc(c, c, s * 0.25, math.pi * 0.35, math.pi * 1.85)
        cr.stroke()
        cr.move_to(s * 0.62, s * 0.20)
        cr.line_to(s * 0.72, s * 0.34)
        cr.line_to(s * 0.56, s * 0.36)
        cr.close_path()
        cr.fill()
    elif name == "volume":
        cr.move_to(s * 0.24, s * 0.40)
        cr.line_to(s * 0.36, s * 0.40)
        cr.line_to(s * 0.50, s * 0.26)
        cr.line_to(s * 0.50, s * 0.74)
        cr.line_to(s * 0.36, s * 0.60)
        cr.line_to(s * 0.24, s * 0.60)
        cr.close_path()
        cr.fill()
        cr.arc(s * 0.52, c, s * 0.16, -math.pi / 3, math.pi / 3)
        cr.stroke()
        cr.arc(s * 0.52, c, s * 0.26, -math.pi / 3, math.pi / 3)
        cr.stroke()
    else:
        cr.arc(c, c, s * 0.20, 0, 2 * math.pi)
        cr.stroke()

    surface.flush()
    buf = io.BytesIO()
    surface.write_to_png(buf)
    try:
        return Gdk.Texture.new_from_bytes(GLib.Bytes.new(buf.getvalue()))
    except Exception as e:
        log.warning("Не удалось создать текстуру иконки %s: %s", name, e)
        return None


class IconFactory:
    """Кэш иконок + перерисовка при смене акцентного цвета."""

    ICON_SCALE = 3          # supersampling против пикселизации

    def __init__(self, color_hex="#89b4fa"):
        self._color = hex_to_rgb(color_hex)
        self._cache = {}
        self._widgets = []

    def set_color(self, color_hex):
        self._color = hex_to_rgb(color_hex)
        self._cache.clear()
        for img, name, size, use_accent in self._widgets:
            if not use_accent:
                continue
            tex = self.texture(name, size, True)
            if tex is not None:
                img.set_from_paintable(tex)

    def texture(self, name, size=20, use_accent=False):
        key = (name, size, use_accent)
        if key not in self._cache:
            color = self._color if use_accent else (0.80, 0.84, 0.96)
            self._cache[key] = make_icon(name, size * self.ICON_SCALE, color)
        return self._cache[key]

    def image(self, name, size=20, use_accent=False):
        img = Gtk.Image()
        tex = self.texture(name, size, use_accent)
        if tex is not None:
            img.set_from_paintable(tex)
            img.set_pixel_size(size)
        else:
            img.set_from_icon_name("image-missing")
        self._widgets.append((img, name, size, use_accent))
        return img

    def button(self, name, tooltip="", size=20, use_accent=False, css="icon-button"):
        btn = Gtk.Button()
        btn.set_child(self.image(name, size, use_accent))
        if tooltip:
            btn.set_tooltip_text(tooltip)
        btn.add_css_class(css)
        return btn

    def labelled(self, name, text, tooltip="", size=18, use_accent=False):
        btn = Gtk.Button()
        box = Gtk.Box(spacing=6)
        box.append(self.image(name, size, use_accent))
        box.append(Gtk.Label(label=text))
        btn.set_child(box)
        if tooltip:
            btn.set_tooltip_text(tooltip)
        btn.add_css_class("labelled-button")
        return btn


def generate_theme_css(base_color, theme_type="dark", panel_opacity=0.85):
    r, g, b = hex_to_rgb(base_color)
    dark_hex = rgb_to_hex(max(0, r - .3), max(0, g - .3), max(0, b - .3))
    light_hex = rgb_to_hex(min(1, r + .2), min(1, g + .2), min(1, b + .2))
    highlight_hex = rgb_to_hex(min(1, r + .4), min(1, g + .4), min(1, b + .4))
    base_hex = base_color

    # Явные rgba вместо 8-значного hex — GTK CSS парсит их гарантированно.
    br, bg_, bb = int(r * 255), int(g * 255), int(b * 255)
    sel_rgba = f"rgba({br},{bg_},{bb},0.38)"
    hov_rgba = f"rgba({br},{bg_},{bb},0.16)"
    act_rgba = f"rgba({br},{bg_},{bb},0.28)"

    # ВАЖНО: CSS-узел Gtk.ListBox называется "list", НЕ "listbox".
    # Здесь только сброс фона — состояния :hover/:selected задаются в темах,
    # чтобы не конкурировать по специфичности.
    transparent_base = """
    window, notebook, notebook > header, notebook > stack, scrolledwindow,
    viewport, frame, box, separator, popover, textview, text {
        background-color: transparent;
        background-image: none;
    }
    scrolledwindow > viewport { background-color: transparent; background-image: none; }
    list, listview, gridview, columnview, treeview {
        background-color: transparent;
        background-image: none;
        color: inherit;
    }
    list > row, listview > row, gridview > child {
        background-color: transparent;
        background-image: none;
    }
    """

    m3_buttons = f"""
    button.icon-button {{
        background-color: transparent;
        background-image: none;
        border: none;
        border-radius: 20px;
        padding: 6px;
        min-width: 40px;
        min-height: 40px;
        box-shadow: none;
    }}
    button.icon-button:hover {{
        background-color: {hov_rgba};
        background-image: none;
    }}
    button.icon-button:active {{
        background-color: {act_rgba};
        background-image: none;
    }}
    button.play-button {{
        background-color: {sel_rgba};
        background-image: none;
        border: none;
        border-radius: 26px;
        padding: 8px;
        min-width: 52px;
        min-height: 52px;
        box-shadow: none;
    }}
    button.play-button:hover {{
        background-color: {act_rgba};
        background-image: none;
    }}
    button.labelled-button {{
        background-color: {hov_rgba};
        background-image: none;
        border: 1px solid {sel_rgba};
        border-radius: 18px;
        padding: 6px 14px;
        box-shadow: none;
    }}
    button.labelled-button:hover {{
        background-color: {act_rgba};
        background-image: none;
    }}
    """

    if theme_type == "neon":
        text = light_hex
        glow = f"0 0 8px {base_hex}40"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(18, 18, 20, {panel_opacity});
            color: {text}; border: none; border-radius: 8px 8px 0 0; margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {sel_rgba}; color: {highlight_hex};
            border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {hov_rgba}; }}
        .glass-panel {{
            background-color: rgba(18, 18, 20, {panel_opacity});
            border-radius: 16px; padding: 10px; border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {hov_rgba}; border: 1px solid {base_hex}; border-radius: 6px;
            color: {text}; transition: all 0.3s ease;
        }}
        button:hover {{ background-color: {act_rgba}; box-shadow: {glow}; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; }}
        list > row {{
            padding: 8px; border-radius: 6px; margin-bottom: 2px;
            transition: background-color 0.2s;
        }}
        list > row:hover {{
            background-color: {hov_rgba};
            background-image: none;
        }}
        list > row:selected {{
            background-color: {sel_rgba};
            background-image: none;
            color: {text};
            border-left: 3px solid {base_hex};
        }}
        label {{ text-shadow: 0 1px 3px rgba(0,0,0,0.9); color: {text}; font-weight: 500; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid {sel_rgba};
                 border-radius: 6px; color: {text}; }}
        {m3_buttons}
        """
    elif theme_type == "retro":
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
        .glass-panel {{ background-color: rgba(244, 236, 216, {panel_opacity});
                        border-radius: 0; border: 2px solid #5d4037; }}
        button {{ background-color: rgba(93, 64, 55, 0.2); border: 2px solid #5d4037;
                  border-radius: 0; font-family: 'Courier New', monospace; color: #5d4037; }}
        button:hover {{ background-color: rgba(93, 64, 55, 0.4); }}
        scale trough {{ background-color: rgba(93, 64, 55, 0.3); border: 1px solid #5d4037; }}
        scale highlight {{ background-color: {base_hex}; }}
        list > row:hover {{ background-color: rgba(93, 64, 55, 0.18); background-image: none; }}
        list > row:selected {{
            background-color: #5d4037; background-image: none; color: #f4ecd8;
        }}
        label {{ text-shadow: 0 1px 1px rgba(255,255,255,0.5); color: #5d4037; font-weight: bold; }}
        entry {{ background-color: rgba(93, 64, 55, 0.1); border: 2px solid #5d4037;
                 border-radius: 0; color: #5d4037; font-family: 'Courier New', monospace; }}
        button.icon-button {{ border-radius: 0; border: none; }}
        button.play-button {{ border-radius: 0; }}
        button.labelled-button {{ border-radius: 0; }}
        """
    else:
        text = "#cdd6f4"
        css = f"""
        {transparent_base}
        window {{ background-color: transparent; color: {text}; }}
        notebook > header > tabs > tab {{
            background-color: rgba(30, 30, 46, {panel_opacity});
            color: {text}; border: none; border-radius: 8px 8px 0 0; margin: 0 2px; padding: 8px 16px;
        }}
        notebook > header > tabs > tab:checked {{
            background-color: {sel_rgba}; color: {highlight_hex};
            border-bottom: 2px solid {base_hex};
        }}
        notebook > header > tabs > tab:hover {{ background-color: {hov_rgba}; }}
        .glass-panel {{
            background-color: rgba(30, 30, 46, {panel_opacity});
            border-radius: 16px; padding: 10px; border: 1px solid rgba(255,255,255,0.08);
        }}
        button {{
            background-color: {hov_rgba}; border: none; border-radius: 8px;
            padding: 8px 16px; font-weight: bold; transition: all 0.2s ease; color: {text};
        }}
        button:hover {{ background-color: {act_rgba}; }}
        scale trough {{ background-color: rgba(255,255,255,0.1); border-radius: 4px; min-height: 6px; }}
        scale highlight {{ background-color: {highlight_hex}; border-radius: 4px; }}
        list > row {{
            padding: 8px; border-radius: 6px; transition: background-color 0.2s;
        }}
        list > row:hover {{
            background-color: {hov_rgba};
            background-image: none;
        }}
        list > row:selected {{
            background-color: {sel_rgba};
            background-image: none;
            color: {text};
            border-left: 3px solid {base_hex};
        }}
        label.title {{ font-size: 18px; font-weight: bold; color: {highlight_hex};
                       text-shadow: 0 1px 3px rgba(0,0,0,0.9); }}
        label {{ text-shadow: 0 1px 3px rgba(0,0,0,0.9); color: {text}; }}
        entry {{ background-color: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1);
                 border-radius: 6px; color: {text}; }}
        {m3_buttons}
        """
    return css
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)


class GifAnimator:
    """start() всегда вызывает stop() — утечка таймеров невозможна."""

    def __init__(self, on_frame, tick_ms=GIF_TICK_MS):
        self._on_frame = on_frame
        self._tick_ms = tick_ms
        self._source_id = None
        self._iter = None
        self._animation = None

    @property
    def animation(self):
        return self._animation

    def start(self, animation):
        self.stop()
        self._animation = animation
        self._iter = animation.get_iter(get_timeval())
        self._render()
        self._source_id = GLib.timeout_add(self._tick_ms, self._tick)

    def stop(self):
        if self._source_id is not None:
            try:
                GLib.source_remove(self._source_id)
            except Exception:
                pass
        self._source_id = None
        self._iter = None

    def clear(self):
        self.stop()
        self._animation = None

    def _tick(self):
        if not self._iter:
            self._source_id = None
            return False
        try:
            if self._iter.advance(get_timeval()):
                self._render()
            return True
        except Exception as e:
            log.warning("GIF-анимация остановлена: %s", e)
            self._source_id = None
            return False

    def _render(self):
        try:
            frame = self._iter.get_pixbuf()
            if frame:
                self._on_frame(frame)
        except Exception as e:
            log.warning("Ошибка отрисовки кадра GIF: %s", e)


class PlasticPlayer(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="com.plastic.player")
<<<<<<< HEAD
        self._updating = False          # защита от рекурсии прогресса
        self._volume_changing = False   # защита от рекурсии громкости
=======
        self._updating = False
        self._volume_changing = False
        self._shutting_down = False
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
        self.volume_element = None
        self.playlist = []              # список путей
        self.current_index = -1
<<<<<<< HEAD
        self.is_playing = False
        self.theme = dict(DEFAULT_THEME)
        self.css_provider = Gtk.CssProvider()
=======
        self.current_theme = "dark"
        self.accent_color = "#89b4fa"
        self.bg_image = None
        self.panel_opacity = 0.85
        self.cover_size = 200
        self.proxy_url = ""
        self.active_playlist = ""
        self.playlists = {}
        self.playlist_names = []

        self.css_provider = Gtk.CssProvider()
        self._theme_provider_added = False
        self.accent_css_provider = Gtk.CssProvider()
        self._accent_provider_added = False

        # держим ссылки, иначе PyGObject уничтожит виджеты
        self._popover = None
        self._lib_actions = None
        self._pl_actions = None

        self._save_source = None
        self._theme_source = None
        self._username_source = None
        self._last_pos_ns = None
        self._listen_accum = 0.0
        self._socks_ok = None
        self._is_playing = False

        self.preview_player = Gst.ElementFactory.make("playbin", "preview_player")
        self.preview_uri = None
        if self.preview_player:
            pbus = self.preview_player.get_bus()
            pbus.add_signal_watch()
            pbus.connect("message::eos", self.on_preview_eos)
            pbus.connect("message::error", self.on_preview_error_bus)

        self.library = {}
        self.profile = {
            "username": "User",
            "total_plays": 0,
            "listening_time": 0,
            "created_at": datetime.now().isoformat(),
        }

        self.bg_gif = GifAnimator(self._render_bg_frame)
        self.cover_gif = GifAnimator(self._render_cover_frame)

        os.makedirs(CONFIG_DIR, exist_ok=True)
        os.makedirs(PLAYLISTS_DIR, exist_ok=True)
        self.downloads_dir = resolve_downloads_dir()

        self.load_settings()
        self.load_library()
        self.load_profile()

        self.icons = IconFactory(self.accent_color)
        if not HAS_CAIRO:
            log.warning("Нет модуля cairo — иконки будут заглушками. "
                        "sudo apt install python3-cairo")
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

    # ==================== СЕТЬ ====================
    def _socks_available(self):
        if self._socks_ok is None:
            try:
                import socks  # noqa: F401
                self._socks_ok = True
            except ImportError:
                self._socks_ok = False
                log.warning("SOCKS5 для urllib требует PySocks: "
                            "pip install pysocks --break-system-packages")
        return self._socks_ok

    def get_urllib_opener(self, url=""):
        """Прокси только для заблокированных хостов."""
        if not self.proxy_url:
            return urllib.request.build_opener()
        if url:
            host = urllib.parse.urlparse(url).netloc.lower()
            if not any(h in host for h in PROXIED_HOSTS):
                return urllib.request.build_opener()
        if self.proxy_url.startswith("socks") and not self._socks_available():
            return urllib.request.build_opener()
        handler = urllib.request.ProxyHandler({
            'http': self.proxy_url, 'https': self.proxy_url})
        return urllib.request.build_opener(handler)

    def _fetch_html(self, url, timeout=15):
        req = urllib.request.Request(url, headers=UA)
        with self.get_urllib_opener(url).open(req, timeout=timeout) as resp:
            return resp.read().decode('utf-8', errors='ignore')

    # ==================== ЗАПУСК / ЗАВЕРШЕНИЕ ====================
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
<<<<<<< HEAD
        sink_pad = volume_elem.get_static_pad("sink")
        audio_bin.add_pad(Gst.GhostPad.new("sink", sink_pad))
=======
        ghost_pad = Gst.GhostPad.new("sink", volume_elem.get_static_pad("sink"))
        audio_bin.add_pad(ghost_pad)
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

        self.player.set_property("audio-sink", audio_bin)
        self.volume_element = volume_elem

        bus = self.player.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", self.on_eos)
        bus.connect("message::error", self.on_error)
        bus.connect("message::state-changed", self.on_state_changed)

        self.build_ui()
<<<<<<< HEAD
        self.load_playlist()
=======
        self.setup_hotkeys()
        self.setup_drag_drop()
        self.load_all_playlists()
        self.apply_dynamic_theme()
        self.apply_background()

        if self.active_playlist and self.active_playlist in self.playlists:
            self.switch_playlist(self.active_playlist)

>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
        self.window.present()

        GLib.timeout_add(500, self.update_progress)

<<<<<<< HEAD
    # ------------------------------------------------------------------ UI --
=======
    def do_shutdown(self):
        self._shutting_down = True
        try:
            for attr in ("_save_source", "_theme_source", "_username_source"):
                src = getattr(self, attr, None)
                if src is not None:
                    try:
                        GLib.source_remove(src)
                    except Exception:
                        pass
                    setattr(self, attr, None)
            self.save_settings()
            self.save_profile()
            self.bg_gif.clear()
            self.cover_gif.clear()
            self.stop_preview()
            if getattr(self, "player", None):
                self.player.set_state(Gst.State.NULL)
            if getattr(self, "preview_player", None):
                self.preview_player.set_state(Gst.State.NULL)
        except Exception as e:
            log.exception("Ошибка при завершении: %s", e)
        Gtk.Application.do_shutdown(self)

    def _alive(self):
        return (not self._shutting_down) and getattr(self, "window", None) is not None

    def _tab_label(self, icon_name, text):
        box = Gtk.Box(spacing=6)
        box.append(self.icons.image(icon_name, 18, use_accent=True))
        box.append(Gtk.Label(label=text))
        return box

    def _section_header(self, icon_name, text):
        box = Gtk.Box(spacing=8)
        box.set_halign(Gtk.Align.START)
        box.append(self.icons.image(icon_name, 22, use_accent=True))
        lbl = Gtk.Label(label=text)
        lbl.add_css_class("title")
        box.append(lbl)
        return box
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

    def build_ui(self):
        toplevel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        toplevel.add_css_class("plastic-root")
        self.window.set_child(toplevel)

<<<<<<< HEAD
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
=======
        notebook = Gtk.Notebook()
        notebook.set_vexpand(True)
        notebook.set_hexpand(True)
        notebook.connect("switch-page", self.on_notebook_switch)
        notebook.append_page(self.build_player_page(), self._tab_label("music", "Плеер"))
        notebook.append_page(self.build_library_page(), self._tab_label("library", "Библиотека"))
        notebook.append_page(self.build_profile_page(), self._tab_label("person", "Профиль"))
        notebook.append_page(self.build_search_page(), self._tab_label("globe", "Поиск"))
        notebook.append_page(self.build_settings_page(), self._tab_label("settings", "Настройки"))

        overlay = Gtk.Overlay()
        overlay.set_child(self.bg_picture)
        overlay.add_overlay(notebook)
        self.window.set_child(overlay)

    def on_notebook_switch(self, notebook, page, page_num):
        if page_num == 2:
            self.refresh_profile_stats()

    # ==================== СТРАНИЦА ПЛЕЕРА ====================
    def build_player_page(self):
        main_scroll = Gtk.ScrolledWindow()
        main_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        main_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        for m in ("top", "bottom", "start", "end"):
            getattr(main_box, f"set_margin_{m}")(20)
        main_box.set_vexpand(True)
        main_box.set_hexpand(True)

        playlist_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        playlist_box.set_size_request(300, -1)
        playlist_box.add_css_class("glass-panel")

        self.playlist_dropdown = Gtk.DropDown.new(Gtk.StringList.new([]), None)
        self.playlist_dropdown.connect("notify::selected-item", self.on_playlist_changed)
        playlist_box.append(self.playlist_dropdown)

        row_new = Gtk.Box(spacing=6)
        btn_new_pl = self.icons.labelled("add", "Новый", "Создать плейлист", use_accent=True)
        btn_new_pl.set_hexpand(True)
        btn_new_pl.connect("clicked", self.on_new_playlist)
        row_new.append(btn_new_pl)
        pl_cover_btn = self.icons.button("image", "Обложка плейлиста", 20, use_accent=True)
        pl_cover_btn.connect("clicked", self.on_set_playlist_cover)
        row_new.append(pl_cover_btn)
        playlist_box.append(row_new)

        tracks_hdr = Gtk.Box(spacing=6)
        tracks_hdr.set_halign(Gtk.Align.START)
        tracks_hdr.append(self.icons.image("music", 16, use_accent=True))
        tracks_hdr.append(Gtk.Label(label="Треки"))
        playlist_box.append(tracks_hdr)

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

        btn_box1 = Gtk.Box(spacing=6)
        add_btn = self.icons.labelled("add", "Треки", "Добавить аудиофайлы", use_accent=True)
        add_btn.set_hexpand(True)
        add_btn.connect("clicked", self.on_add_files)
        btn_box1.append(add_btn)
        m3u_btn = self.icons.button("folder", "Открыть M3U", 20, use_accent=True)
        m3u_btn.connect("clicked", self.on_open_m3u)
        btn_box1.append(m3u_btn)
        playlist_box.append(btn_box1)

        btn_box2 = Gtk.Box(spacing=6)
        save_btn = self.icons.labelled("save", "Сохранить", "Сохранить плейлист", use_accent=True)
        save_btn.set_hexpand(True)
        save_btn.connect("clicked", self.on_save_current_playlist)
        btn_box2.append(save_btn)
        remove_btn = self.icons.button("trash", "Удалить из списка", 20, use_accent=True)
        remove_btn.connect("clicked", self.on_remove_track)
        btn_box2.append(remove_btn)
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
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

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

<<<<<<< HEAD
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
=======
        # === PLAY/PAUSE — ОДНА КНОПКА ===
        controls = Gtk.Box(spacing=8)
        controls.set_halign(Gtk.Align.CENTER)
        controls.set_margin_top(5)

        prev_btn = self.icons.button("prev", "Предыдущий", 24, use_accent=True)
        prev_btn.connect("clicked", self.on_prev)
        controls.append(prev_btn)

        self.play_pause_btn = self.icons.button(
            "play", "Играть / Пауза (Space)", 30, use_accent=True, css="play-button")
        self.play_pause_btn.connect("clicked", lambda *_: self.toggle_play())
        controls.append(self.play_pause_btn)

        stop_btn = self.icons.button("stop", "Стоп", 22, use_accent=True)
        stop_btn.connect("clicked", self.on_stop)
        controls.append(stop_btn)

        next_btn = self.icons.button("next", "Следующий", 24, use_accent=True)
        next_btn.connect("clicked", self.on_next)
        controls.append(next_btn)

        control_box.append(controls)

        vol_box = Gtk.Box(spacing=8)
        vol_box.set_halign(Gtk.Align.CENTER)
        vol_box.append(self.icons.image("volume", 18, use_accent=True))
        self.volume_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 2.0, 0.05)
        self.volume_scale.set_value(1.0)
        self.volume_scale.set_size_request(160, -1)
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

    # ---------- иконки на кнопках ----------
    def _set_btn_icon(self, btn, icon_name, tooltip=None, size=20):
        img = btn.get_child()
        if isinstance(img, Gtk.Image):
            tex = self.icons.texture(icon_name, size, True)
            if tex is not None:
                img.set_from_paintable(tex)
        if tooltip:
            btn.set_tooltip_text(tooltip)

    def update_play_button(self, playing=None):
        if not self._alive() or not hasattr(self, "play_pause_btn"):
            return
        if playing is None:
            playing = (self.player.get_state(0)[1] == Gst.State.PLAYING)
        if playing == self._is_playing:
            return
        self._is_playing = playing
        self._set_btn_icon(
            self.play_pause_btn,
            "pause" if playing else "play",
            "Пауза (Space)" if playing else "Играть (Space)",
            size=30)

    def on_state_changed(self, bus, message):
        if message.src != self.player:
            return
        _old, new, _pending = message.parse_state_changed()
        if new in (Gst.State.PLAYING, Gst.State.PAUSED, Gst.State.NULL, Gst.State.READY):
            self.update_play_button(new == Gst.State.PLAYING)

    # ==================== БИБЛИОТЕКА ====================
    def build_library_page(self):
        lib_scroll = Gtk.ScrolledWindow()
        lib_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        lib_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(lib_box, f"set_margin_{m}")(20)
        lib_box.add_css_class("glass-panel")

        lib_box.append(self._section_header("library", "Моя библиотека"))

        search_box = Gtk.Box(spacing=6)
        self.lib_search = Gtk.Entry()
        self.lib_search.set_placeholder_text("Поиск треков...")
        self.lib_search.set_hexpand(True)
        self.lib_search.connect("changed", self.on_library_search)
        search_box.append(self.lib_search)

        add_to_lib_btn = self.icons.button("add", "Добавить файлы", 20, use_accent=True)
        add_to_lib_btn.connect("clicked", self.on_add_to_library)
        search_box.append(add_to_lib_btn)
        del_from_lib_btn = self.icons.button("trash", "Удалить из библиотеки", 20, use_accent=True)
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

    def load_library(self):
        try:
            if os.path.exists(LIBRARY_FILE):
                with open(LIBRARY_FILE, 'r', encoding='utf-8') as f:
                    self.library = json.load(f)
        except Exception as e:
            log.exception("Ошибка загрузки библиотеки: %s", e)
            self.library = {}

    def save_library(self):
        try:
            with open(LIBRARY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.library, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.exception("Ошибка сохранения библиотеки: %s", e)

    def add_to_library(self, track_path):
        if track_path not in self.library:
            self.library[track_path] = {
                "plays": 0,
                "last_played": None,
                "added_at": datetime.now().isoformat(),
            }
            self.save_library()
            return True
        return False

    def refresh_library_view(self):
        if not self._alive() or not hasattr(self, 'library_list'):
            return
        clear_listbox(self.library_list)
        query = self.lib_search.get_text().lower() if hasattr(self, 'lib_search') else ""
        shown = 0
        for path, info in sorted(self.library.items()):
            if not os.path.isfile(path):
                continue
            name = os.path.basename(path)
            if query and query not in name.lower():
                continue
            row_box = Gtk.Box(spacing=8)
            row_box.append(self.icons.image("music", 16))
            label = Gtk.Label(
                label=f"{name} ({info.get('plays', 0)} просл.)",
                halign=Gtk.Align.START, margin_top=4, margin_bottom=4)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_hexpand(True)
            row_box.append(label)
            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            row.file_path = path
            row.label_widget = label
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
        dialog.set_default_filter(self._audio_filter())
        dialog.open_multiple(self.window, None, self.on_library_files_selected)

    def on_library_files_selected(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
            added = 0
            for file in files or []:
                path = file.get_path()
                if path and os.path.isfile(path):
                    if self.add_to_library(path):
                        added += 1
            self.refresh_library_view()
            self.refresh_profile_stats()
            if added:
                log.info("Добавлено %d треков в библиотеку", added)
        except Exception:
            pass

    def on_remove_from_library(self, button):
        row = self.library_list.get_selected_row()
        if row is None:
            return
        path = row.file_path
        if path not in self.library:
            return
        del self.library[path]
        self.save_library()
        self.library_list.remove(row)
        count = sum(1 for p in self.library if os.path.isfile(p))
        self.library_info.set_label(f"Треков в библиотеке: {count}")
        self.refresh_profile_stats()

        if path in self.playlist:
            idx = self.playlist.index(path)
            was_current = (idx == self.current_index)
            if was_current:
                self.player.set_state(Gst.State.NULL)
                self.title_label.set_label("Трек удален")
                self.current_index = -1
                self._last_pos_ns = None
                self.update_cover()
            self.playlist.pop(idx)
            pl_row = self.playlist_list.get_row_at_index(idx)
            if pl_row:
                self.playlist_list.remove(pl_row)
            if not was_current and idx < self.current_index:
                self.current_index -= 1
            self.update_playlist_info()
            self.on_save_current_playlist(None)

    def on_library_right_click(self, gesture, n_press, x, y):
        row = self.library_list.get_row_at_y(y)
        if row:
            self.library_list.select_row(row)
            self._show_row_menu(self.library_list, self._build_lib_menu(), x, y)

    def _build_lib_menu(self):
        group = Gio.SimpleActionGroup()
        action = Gio.SimpleAction.new("delete-lib-track", None)
        action.connect("activate", lambda *a: self.on_remove_from_library(None))
        group.add_action(action)
        self.window.insert_action_group("lib", group)
        self._lib_actions = group
        menu = Gio.Menu()
        menu.append_item(Gio.MenuItem.new("Удалить из библиотеки", "lib.delete-lib-track"))
        return menu

    # ==================== КОНТЕКСТНОЕ МЕНЮ ====================
    def _show_row_menu(self, anchor, menu_model, x, y):
        if self._popover is not None:
            try:
                self._popover.popdown()
                if self._popover.get_parent() is not None:
                    self._popover.unparent()
            except Exception:
                pass
            self._popover = None

        popover = Gtk.PopoverMenu.new_from_model(menu_model)
        popover.set_has_arrow(False)
        popover.set_parent(anchor)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        popover.set_pointing_to(rect)
        popover.connect("closed", self._on_popover_closed)
        self._popover = popover
        popover.popup()

    def _on_popover_closed(self, popover):
        def detach(p):
            if p.get_parent() is not None:
                p.unparent()
            if self._popover is p:
                self._popover = None
            return False
        GLib.idle_add(detach, popover)

    # ==================== ПРОФИЛЬ ====================
    def build_profile_page(self):
        profile_scroll = Gtk.ScrolledWindow()
        profile_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        profile_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        for m in ("top", "bottom", "start", "end"):
            getattr(profile_box, f"set_margin_{m}")(20)
        profile_box.add_css_class("glass-panel")

        profile_box.append(self._section_header("person", "Мой профиль"))

        name_box = Gtk.Box(spacing=10)
        name_box.append(Gtk.Label(label="Имя:"))
        self.username_entry = Gtk.Entry()
        self.username_entry.set_text(self.profile.get("username", "User"))
        self.username_entry.set_hexpand(True)
        self.username_entry.connect("changed", self.on_username_changed)
        name_box.append(self.username_entry)
        profile_box.append(name_box)

        self.stats_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        profile_box.append(self.stats_box)
        self.refresh_profile_stats()

        reset_btn = self.icons.labelled("refresh", "Сбросить статистику", use_accent=True)
        reset_btn.set_halign(Gtk.Align.START)
        reset_btn.connect("clicked", self.on_reset_stats)
        profile_box.append(reset_btn)

        profile_scroll.set_child(profile_box)
        return profile_scroll

    def refresh_profile_stats(self):
        if not self._alive() or not hasattr(self, 'stats_box'):
            return
        clear_box(self.stats_box)
        total_plays = self.profile.get("total_plays", 0)
        listening_time = int(self.profile.get("listening_time", 0))
        created = str(self.profile.get("created_at") or "N/A")[:10]
        stats = [
            ("music", f"Всего прослушиваний: {total_plays}"),
            ("volume", f"Время прослушивания: {listening_time // 3600}ч "
                       f"{(listening_time % 3600) // 60}мин"),
            ("person", f"Дата регистрации: {created}"),
            ("library", f"Треков в библиотеке: {len(self.library)}"),
        ]
        for icon_name, text in stats:
            row = Gtk.Box(spacing=8)
            row.set_halign(Gtk.Align.START)
            row.append(self.icons.image(icon_name, 16, use_accent=True))
            row.append(Gtk.Label(label=text))
            self.stats_box.append(row)

    def load_profile(self):
        try:
            if os.path.exists(PROFILE_FILE):
                with open(PROFILE_FILE, 'r', encoding='utf-8') as f:
                    self.profile.update(json.load(f))
        except Exception as e:
            log.exception("Ошибка загрузки профиля: %s", e)

    def save_profile(self):
        try:
            with open(PROFILE_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.profile, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.exception("Ошибка сохранения профиля: %s", e)

    def update_play_stats(self, track_path):
        self.add_to_library(track_path)
        if track_path in self.library:
            info = self.library[track_path]
            info["plays"] = info.get("plays", 0) + 1
            info["last_played"] = datetime.now().isoformat()
            self.save_library()
        self.profile["total_plays"] = self.profile.get("total_plays", 0) + 1
        self.save_profile()
        self._update_library_row_counter(track_path)
        self.refresh_profile_stats()

    def _update_library_row_counter(self, track_path):
        if not self._alive() or not hasattr(self, "library_list"):
            return
        child = self.library_list.get_first_child()
        while child:
            if getattr(child, "file_path", None) == track_path:
                label = getattr(child, "label_widget", None)
                if isinstance(label, Gtk.Label):
                    plays = self.library.get(track_path, {}).get("plays", 0)
                    label.set_label(f"{os.path.basename(track_path)} ({plays} просл.)")
                return
            child = child.get_next_sibling()

    def on_username_changed(self, entry):
        self.profile["username"] = entry.get_text()
        if self._username_source is not None:
            try:
                GLib.source_remove(self._username_source)
            except Exception:
                pass
        self._username_source = GLib.timeout_add(500, self._flush_username)

    def _flush_username(self):
        self._username_source = None
        self.save_profile()
        return False

    def on_reset_stats(self, button):
        self.profile["total_plays"] = 0
        self.profile["listening_time"] = 0
        self._listen_accum = 0.0
        self.save_profile()
        for path in self.library:
            self.library[path]["plays"] = 0
            self.library[path]["last_played"] = None
        self.save_library()
        self.refresh_library_view()
        self.refresh_profile_stats()
        log.info("Статистика сброшена")

    # ==================== ПОИСК ====================
    def build_search_page(self):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(20)
        box.add_css_class("glass-panel")

        box.append(self._section_header("globe", "Поиск треков в интернете"))

        src_row = Gtk.Box(spacing=10)
        src_row.append(Gtk.Label(label="Источник:"))
        self.source_names = ["Bandcamp", "Hitmos (бесплатно)", "Archive.org",
                             "Deezer (превью)", "SoundCloud", "YouTube (VPN)"]
        self.source_dropdown = Gtk.DropDown.new(Gtk.StringList.new(self.source_names), None)
        self.source_dropdown.set_selected(0)
        src_row.append(self.source_dropdown)
        box.append(src_row)

        row = Gtk.Box(spacing=6)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Название трека или исполнитель...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("activate", self.on_search_tracks)
        row.append(self.search_entry)
        self.search_btn = self.icons.labelled("search", "Найти", use_accent=True)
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

    def on_search_tracks(self, widget):
        query = self.search_entry.get_text().strip()
        if not query:
            return
        source = self.source_dropdown.get_selected()
        if source >= 4:
            try:
                import yt_dlp  # noqa: F401
            except ImportError:
                self.search_status.set_label(
                    "❌ Не установлен yt-dlp! pip install yt-dlp --break-system-packages")
                return
        self.search_btn.set_sensitive(False)
        self.search_status.set_label(f"⏳ Ищу «{query}»...")
        threading.Thread(target=self._search_worker, args=(query, source), daemon=True).start()

    def _search_worker(self, query, source):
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
            html = self._fetch_html(url)
            pattern = (r'<div class="result-info">.*?<a href="([^"]+)".*?'
                       r'class="heading"[^>]*>(.*?)</a>.*?'
                       r'<(?:span|div) class="subhead"[^>]*>(.*?)</(?:span|div)>')
            tracks = re.findall(pattern, html, re.DOTALL)
            results = []
            for link, raw_title, raw_sub in tracks[:10]:
                title = html_lib.unescape(re.sub(r'<[^>]+>', '', raw_title)).strip()
                sub = html_lib.unescape(re.sub(r'<[^>]+>', '', raw_sub)).strip()
                artist = sub
                if sub.lower().startswith("from "):
                    m = re.search(r'\bby\s+(.+)$', sub, re.IGNORECASE)
                    artist = m.group(1).strip() if m else ""
                results.append({
                    "title": f"{artist} — {title}" if artist else title,
                    "uploader": "Bandcamp",
                    "duration": "---",
                    "url": link if link.startswith("http") else f"https://bandcamp.com{link}",
                    "kind": "bandcamp_page",
                })
            if not results:
                return [], "Ничего не найдено на Bandcamp"
            return results, None
        except Exception as ex:
            return [], f"Ошибка Bandcamp: {ex}"

    def _search_hitmos(self, query):
        try:
            url = f"https://hitmos.online/?s={urllib.parse.quote(query)}"
            html = self._fetch_html(url)
            post_links = re.findall(
                r'<h2 class="entry-title"><a href="([^"]+)">([^<]+)</a></h2>', html)
            if not post_links:
                post_links = re.findall(
                    r'<a href="(https://hitmos\.online/[^"]+)" title="([^"]+)"', html)
            results = []
            for link, title in post_links[:10]:
                results.append({
                    "title": html_lib.unescape(title),
                    "uploader": "Hitmos",
                    "duration": "---",
                    "url": link,
                    "kind": "hitmos_page",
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
            req = urllib.request.Request(url, headers=UA)
            with self.get_urllib_opener(url).open(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
            results = []
            for d in data.get("response", {}).get("docs", []):
                ident = d.get("identifier")
                if not ident:
                    continue
                creator = d.get("creator", "")
                if isinstance(creator, list):
                    creator = ", ".join(creator)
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
            req = urllib.request.Request(url, headers=UA)
            with self.get_urllib_opener(url).open(req, timeout=15) as resp:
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

    def _ytdlp_opts(self, extra=None):
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 20,
            "proxy": self.proxy_url if self.proxy_url else None,
            "compat_opts": ["no-http2"],
        }
        if extra:
            opts.update(extra)
        return opts

    def _search_ytdlp(self, search_query):
        import yt_dlp
        opts = self._ytdlp_opts({"skip_download": True, "socket_timeout": 15})
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_query, download=False)
            if not info:
                return [], "Пустой ответ yt-dlp"
            results = []
            for e in (info.get("entries") or []):
                if not e:
                    continue
                dur = int(e.get("duration") or 0)
                results.append({
                    "title": e.get("title", "???"),
                    "uploader": e.get("uploader", ""),
                    "duration": f"{dur // 60}:{dur % 60:02d}",
                    "url": e.get("webpage_url") or f"https://youtu.be/{e.get('id')}",
                    "kind": "ytdlp",
                })
            return results, None
        except Exception as ex:
            return [], str(ex)

    def _build_result_row(self, item, indent=6):
        row_box = Gtk.Box(spacing=8)
        for m in ("top", "bottom", "end"):
            getattr(row_box, f"set_margin_{m}")(6)
        row_box.set_margin_start(indent)

        lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        lbl_box.set_hexpand(True)
        lbl_box.append(Gtk.Label(label=item['title'], halign=Gtk.Align.START, wrap=True))
        sub_lbl = Gtk.Label(label=f"{item.get('uploader', '')} · {item.get('duration', '')}",
                            halign=Gtk.Align.START)
        sub_lbl.set_opacity(0.6)
        lbl_box.append(sub_lbl)
        row_box.append(lbl_box)

        preview_btn = self.icons.button("play", "Послушать", 20, use_accent=True)
        preview_btn.connect("clicked", self.on_preview_track, item, preview_btn)
        row_box.append(preview_btn)

        dl_btn = self.icons.button("download", "Скачать", 20, use_accent=True)
        dl_btn.connect("clicked", self.on_download_track, item, dl_btn)
        row_box.append(dl_btn)

        row = Gtk.ListBoxRow()
        row.set_child(row_box)
        row.preview_btn = preview_btn
        row.item_url = item.get('url')
        return row, dl_btn

    def _show_search_results(self, results, error):
        if not self._alive():
            return
        self.search_btn.set_sensitive(True)
        self.stop_preview()
        clear_listbox(self.search_results_list)
        if error:
            self.search_status.set_label(f"❌ Ошибка: {error[:120]}")
            return
        if not results:
            self.search_status.set_label("Ничего не найдено 😕")
            return
        self.search_status.set_label(f"✅ Найдено: {len(results)}")
        for item in results:
            row, _ = self._build_result_row(item)
            self.search_results_list.append(row)

    # ==================== ПРЕДПРОСЛУШИВАНИЕ ====================
    def on_preview_track(self, button, item, btn_widget):
        if (self.preview_uri == item['url'] and self.preview_player
                and self.preview_player.get_state(0)[1] == Gst.State.PLAYING):
            self.stop_preview()
            self.search_status.set_label("⏹ Превью остановлено")
            return
        self.stop_preview()
        self.search_status.set_label(f"🎧 Слушаем: {item['title'][:50]}...")
        self._set_btn_icon(btn_widget, "refresh", "Загрузка...")
        btn_widget.set_sensitive(False)
        threading.Thread(target=self._preview_worker, args=(item, btn_widget), daemon=True).start()

    def stop_preview(self):
        if self.preview_player:
            self.preview_player.set_state(Gst.State.NULL)
        self.preview_uri = None
        self._reset_preview_buttons()

    def _reset_preview_buttons(self):
        if not self._alive() or not hasattr(self, 'search_results_list'):
            return
        child = self.search_results_list.get_first_child()
        while child:
            btn = getattr(child, "preview_btn", None)
            if btn is not None:
                self._set_btn_icon(btn, "play", "Послушать")
                btn.set_sensitive(True)
            child = child.get_next_sibling()

    def _preview_worker(self, item, btn_widget):
        try:
            kind = item.get("kind")
            if kind == "bandcamp_page":
                stream_url = self._bandcamp_stream(item['url'])
            elif kind == "hitmos_page":
                stream_url = self._hitmos_find_mp3(item['url'])
            elif kind in ("deezer", "direct_mp3"):
                stream_url = item['url']
            elif kind == "archive":
                stream_url = self._archive_first_mp3(item['url'])
            else:
                import yt_dlp
                opts = self._ytdlp_opts({"skip_download": True, "format": "bestaudio/best"})
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(item['url'], download=False)
                if not info:
                    raise RuntimeError("yt-dlp вернул пустой ответ")
                if info.get("_type") == "playlist" or "entries" in info:
                    entries = info.get("entries") or []
                    if not entries:
                        raise RuntimeError("Пустой плейлист")
                    info = entries[0]
                stream_url = info.get('url')
            GLib.idle_add(self._start_preview, stream_url, item, btn_widget)
        except Exception as e:
            log.warning("Ошибка превью: %s", e)
            GLib.idle_add(self._preview_error, str(e), btn_widget)

    def _start_preview(self, stream_url, item, btn_widget):
        if not self._alive():
            return
        if not stream_url:
            self._set_btn_icon(btn_widget, "close", "Нет потока")
            btn_widget.set_sensitive(True)
            self.search_status.set_label("❌ Не удалось получить поток")
            return
        self.preview_uri = item['url']
        self.preview_player.set_property("uri", stream_url)
        ret = self.preview_player.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            self._set_btn_icon(btn_widget, "close", "Ошибка")
            btn_widget.set_sensitive(True)
            self.search_status.set_label("❌ GStreamer не смог запустить поток")
            return
        self._set_btn_icon(btn_widget, "stop", "Остановить")
        btn_widget.set_sensitive(True)
        self.search_status.set_label(f"🎧 Играет: {item['title'][:60]}")

    def _preview_error(self, error, btn_widget):
        if not self._alive():
            return
        self._set_btn_icon(btn_widget, "close", "Ошибка")
        btn_widget.set_sensitive(True)
        self.search_status.set_label(f"❌ Ошибка превью: {error[:80]}")

    def on_preview_eos(self, bus, message):
        self.stop_preview()
        if self._alive() and hasattr(self, 'search_status'):
            self.search_status.set_label("✅ Превью завершено")

    def on_preview_error_bus(self, bus, message):
        err, debug = message.parse_error()
        log.warning("Ошибка превью GStreamer: %s", err.message)
        self.stop_preview()
        if self._alive() and hasattr(self, 'search_status'):
            self.search_status.set_label(f"❌ Ошибка превью: {err.message[:80]}")

    # ==================== ИЗВЛЕЧЕНИЕ ССЫЛОК ====================
    def _bandcamp_stream(self, page_url):
        html = self._fetch_html(page_url)
        match = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
        if match:
            return match.group(1)
        match = re.search(r'trackinfo\s*=\s*(\[.*?\]);', html, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(1))
                if data:
                    return data[0].get('file', {}).get('mp3-128')
            except Exception:
                pass
        return None

    def _hitmos_find_mp3(self, page_url):
        html = self._fetch_html(page_url)
        match = re.search(r'(https://hitmos\.online/wp-content/uploads/[^"\']+\.mp3)', html)
        if not match:
            match = re.search(r'data-href="([^"]+\.mp3)"', html)
        return match.group(1) if match else None

    def _archive_tracks(self, identifier):
        url = f"https://archive.org/metadata/{identifier}"
        req = urllib.request.Request(url, headers=UA)
        with self.get_urllib_opener(url).open(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        tracks = []
        for f in data.get("files", []):
            name = f.get("name", "")
            fmt = f.get("format", "")
            if name.lower().endswith(".mp3") and "MP3" in fmt:
                tracks.append({
                    "title": os.path.splitext(name)[0],
                    "uploader": "archive.org",
                    "duration": "---",
                    "url": f"https://archive.org/download/{identifier}/{urllib.parse.quote(name)}",
                    "kind": "direct_mp3",
                })
        return tracks

    def _archive_first_mp3(self, identifier):
        tracks = self._archive_tracks(identifier)
        return tracks[0]["url"] if tracks else None

    # ==================== СКАЧИВАНИЕ ====================
    def on_download_track(self, button, item, dl_btn):
        kind = item.get("kind")
        if kind == "bandcamp_page":
            dl_btn.set_sensitive(False)
            self._set_btn_icon(dl_btn, "refresh", "Анализ...")
            threading.Thread(target=self._bandcamp_extract_worker,
                             args=(item, dl_btn), daemon=True).start()
            return
        if kind == "hitmos_page":
            dl_btn.set_sensitive(False)
            self._set_btn_icon(dl_btn, "refresh", "Анализ...")
            threading.Thread(target=self._hitmos_extract_worker,
                             args=(item, dl_btn), daemon=True).start()
            return
        if kind == "archive":
            if getattr(dl_btn, "_expanded", False):
                self._collapse_archive(dl_btn)
                return
            cached = getattr(dl_btn, "_cached_tracks", None)
            if cached is not None:
                self._archive_show_tracks(item, cached, None, dl_btn)
                return
            dl_btn.set_sensitive(False)
            self._set_btn_icon(dl_btn, "refresh", "Загрузка списка...")
            threading.Thread(target=self._archive_list_worker,
                             args=(item, dl_btn), daemon=True).start()
            return
        dl_btn.set_sensitive(False)
        self._set_btn_icon(dl_btn, "refresh", "Скачиваю...")
        self.search_status.set_label(f"⬇️ Скачиваю: {item['title'][:60]}")
        threading.Thread(target=self._download_worker, args=(item, dl_btn), daemon=True).start()

    def _collapse_archive(self, dl_btn):
        if not self._alive():
            return
        rows = getattr(dl_btn, "_child_rows", [])
        child_urls = {getattr(r, "item_url", None) for r in rows}
        if self.preview_uri and self.preview_uri in child_urls:
            self.stop_preview()
        for row in rows:
            if row.get_parent() is not None:
                self.search_results_list.remove(row)
        dl_btn._child_rows = []
        dl_btn._expanded = False
        self._set_btn_icon(dl_btn, "download", "Скачать")
        dl_btn.set_sensitive(True)
        self.search_status.set_label("📂 Список треков свёрнут")

    def _bandcamp_extract_worker(self, item, dl_btn):
        try:
            html = self._fetch_html(item['url'])
            match = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
            if not match:
                match = re.search(r'"mp3-v0":\s*"([^"]+)"', html)
            if match:
                dl_item = {"title": item['title'], "url": match.group(1), "kind": "direct_mp3"}
                GLib.idle_add(self._start_direct_download, dl_item, dl_btn)
            else:
                GLib.idle_add(self._download_done, None,
                              "Не найдена ссылка на MP3 (трек может быть платным)", dl_btn, item)
        except Exception as e:
            GLib.idle_add(self._download_done, None, str(e), dl_btn, item)

    def _hitmos_extract_worker(self, item, dl_btn):
        try:
            direct = self._hitmos_find_mp3(item['url'])
            if direct:
                dl_item = {"title": item['title'], "url": direct, "kind": "direct_mp3"}
                GLib.idle_add(self._start_direct_download, dl_item, dl_btn)
            else:
                GLib.idle_add(self._download_done, None, "Не найдена ссылка на MP3", dl_btn, item)
        except Exception as e:
            GLib.idle_add(self._download_done, None, str(e), dl_btn, item)

    def _start_direct_download(self, item, dl_btn):
        if not self._alive():
            return
        self._set_btn_icon(dl_btn, "refresh", "Скачиваю...")
        self.search_status.set_label(f"⬇️ Скачиваю: {item['title'][:40]}")
        threading.Thread(target=self._download_worker, args=(item, dl_btn), daemon=True).start()

    def _archive_list_worker(self, item, dl_btn):
        try:
            tracks = self._archive_tracks(item['url'])
            error = None
        except Exception as ex:
            tracks, error = [], str(ex)
        GLib.idle_add(self._archive_show_tracks, item, tracks, error, dl_btn)

    def _archive_show_tracks(self, item, tracks, error, dl_btn):
        if not self._alive():
            return
        if error or not tracks:
            self._set_btn_icon(dl_btn, "close", "Нет mp3")
            dl_btn.set_sensitive(True)
            self.search_status.set_label(f"❌ {error or 'Нет mp3'}")
            return
        if getattr(dl_btn, "_expanded", False):
            return

        parent_row = dl_btn.get_ancestor(Gtk.ListBoxRow)
        base = (parent_row.get_index() + 1) if parent_row is not None else -1
        rows = []
        for offset, t in enumerate(tracks[:30]):
            row, _ = self._build_result_row(t, indent=30)
            pos = (base + offset) if base >= 0 else -1
            self.search_results_list.insert(row, pos)
            rows.append(row)

        dl_btn._child_rows = rows
        dl_btn._cached_tracks = tracks
        dl_btn._expanded = True
        self._set_btn_icon(dl_btn, "folder", f"Свернуть ({len(rows)})")
        dl_btn.set_sensitive(True)
        self.search_status.set_label(f"📂 {item['title'][:50]} — {len(rows)} треков ниже")

    def _download_worker(self, item, dl_btn):
        path, error = None, None
        try:
            safe = "".join(c for c in item["title"] if c not in '\\/:*?"<>|').strip() or "track"
            kind = item.get("kind")
            if kind in ("direct_mp3", "deezer"):
                ext = os.path.splitext(urllib.parse.urlparse(item["url"]).path)[1].lower()
                if ext not in AUDIO_EXTS:
                    ext = '.mp3'
                suffix = " (preview)" if kind == "deezer" else ""
                path = os.path.join(self.downloads_dir, safe + suffix + ext)
                req = urllib.request.Request(item["url"], headers=UA)
                timeout = 30 if kind == "deezer" else 60
                with self.get_urllib_opener(item["url"]).open(req, timeout=timeout) as resp, \
                        open(path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
            else:
                import yt_dlp
                opts = self._ytdlp_opts({
                    "format": "bestaudio/best",
                    "outtmpl": os.path.join(self.downloads_dir, "%(title)s.%(ext)s"),
                    "postprocessors": [{
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }],
                })
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(item["url"], download=True)
                    if not info:
                        raise RuntimeError("yt-dlp вернул пустой ответ")
                    if info.get("_type") == "playlist":
                        raise RuntimeError("Получен плейлист вместо трека")
                    base = ydl.prepare_filename(info)
                path = os.path.splitext(base)[0] + ".mp3"
                if not os.path.exists(path):
                    path = base
        except Exception as ex:
            error = str(ex)
            log.warning("Ошибка скачивания: %s", ex)
        GLib.idle_add(self._download_done, path, error, dl_btn, item)

    def _download_done(self, path, error, dl_btn, item):
        if not self._alive():
            return
        if error or not path or not os.path.exists(path):
            self._set_btn_icon(dl_btn, "close", "Ошибка")
            dl_btn.set_sensitive(True)
            self.search_status.set_label(f"❌ Не скачалось: {(error or '')[:120]}")
            return
        self._set_btn_icon(dl_btn, "save", "В библиотеке")
        self.add_to_library(path)
        self._ensure_active_playlist()
        if path not in self.playlist:
            self.add_track_row(path)
            self.on_save_current_playlist(None)
        self.refresh_library_view()
        self.refresh_profile_stats()
        self.search_status.set_label(f"✅ Скачано: {os.path.basename(path)}")

    def _ensure_active_playlist(self):
        if self.active_playlist and self.active_playlist in self.playlists:
            return
        name = DEFAULT_PLAYLIST
        if name not in self.playlists:
            self.playlists[name] = []
            self.playlist_names.append(name)
            self.playlist_dropdown.set_model(Gtk.StringList.new(self.playlist_names))
        self.switch_playlist(name)
        self.playlist_dropdown.set_selected(self.playlist_names.index(name))

    # ==================== НАСТРОЙКИ ====================
    def build_settings_page(self):
        settings_scroll = Gtk.ScrolledWindow()
        settings_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        settings_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        for m in ("top", "bottom", "start", "end"):
            getattr(settings_box, f"set_margin_{m}")(20)
        settings_box.add_css_class("glass-panel")

        settings_box.append(self._section_header("settings", "Настройки интерфейса"))

        accent_box = Gtk.Box(spacing=10)
        accent_box.append(Gtk.Label(label="Акцентный цвет:"))
        self.accent_btn = Gtk.Button()
        self.accent_btn.add_css_class("accent-button")
        self.update_accent_button_color()
        self.accent_btn.connect("clicked", self.on_choose_accent_color)
        accent_box.append(self.accent_btn)
        settings_box.append(accent_box)

        theme_box = Gtk.Box(spacing=10)
        theme_box.append(Gtk.Label(label="Тема оформления:"))
        themes_list = ["dark", "neon", "retro"]
        self.theme_dropdown = Gtk.DropDown.new(Gtk.StringList.new(themes_list), None)
        idx = themes_list.index(self.current_theme) if self.current_theme in themes_list else 0
        self.theme_dropdown.set_selected(idx)
        self.theme_dropdown.connect("notify::selected-item", self.on_theme_dropdown_changed)
        theme_box.append(self.theme_dropdown)
        settings_box.append(theme_box)

        opacity_box = Gtk.Box(spacing=10)
        opacity_box.append(Gtk.Label(label="Прозрачность панелей:"))
        self.opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 1.0, 0.05)
        self.opacity_scale.set_value(self.panel_opacity)
        self.opacity_scale.set_hexpand(True)
        self.opacity_scale.connect("value-changed", self.on_opacity_changed)
        opacity_box.append(self.opacity_scale)
        settings_box.append(opacity_box)

        cover_size_box = Gtk.Box(spacing=10)
        cover_size_box.append(Gtk.Label(label="Размер обложки:"))
        self.cover_size_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 100, 400, 10)
        self.cover_size_scale.set_value(self.cover_size)
        self.cover_size_scale.set_hexpand(True)
        self.cover_size_scale.connect("value-changed", self.on_cover_size_changed)
        cover_size_box.append(self.cover_size_scale)
        settings_box.append(cover_size_box)

        proxy_box = Gtk.Box(spacing=10)
        proxy_box.append(Gtk.Label(label="Прокси (HTTP/SOCKS5):"))
        self.proxy_entry = Gtk.Entry()
        self.proxy_entry.set_placeholder_text("socks5://ip:port (пусто = напрямую)")
        self.proxy_entry.set_text(self.proxy_url)
        self.proxy_entry.set_hexpand(True)
        self.proxy_entry.connect("changed", self.on_proxy_changed)
        proxy_box.append(self.proxy_entry)
        settings_box.append(proxy_box)

        proxy_hint = Gtk.Label(
            label="Прокси применяется только к YouTube / SoundCloud / Archive.org")
        proxy_hint.set_halign(Gtk.Align.START)
        proxy_hint.set_opacity(0.6)
        settings_box.append(proxy_hint)

        bg_box = Gtk.Box(spacing=10)
        bg_box.append(Gtk.Label(label="Фоновое изображение (GIF/IMG):"))
        bg_btn = self.icons.labelled("image", "Выбрать файл", use_accent=True)
        bg_btn.connect("clicked", self.on_choose_bg)
        bg_box.append(bg_btn)
        settings_box.append(bg_box)

        self.bg_info_label = Gtk.Label(label="Фон не установлен")
        self.bg_info_label.set_halign(Gtk.Align.START)
        settings_box.append(self.bg_info_label)

        reset_bg_btn = self.icons.labelled("trash", "Убрать фон", use_accent=True)
        reset_bg_btn.set_halign(Gtk.Align.START)
        reset_bg_btn.connect("clicked", self.on_reset_bg)
        settings_box.append(reset_bg_btn)

        settings_scroll.set_child(settings_box)
        return settings_scroll

    def _schedule_save(self):
        if self._save_source:
            GLib.source_remove(self._save_source)
        self._save_source = GLib.timeout_add(500, self._flush_save)

    def _flush_save(self):
        self._save_source = None
        self.save_settings()
        return False

    def on_proxy_changed(self, entry):
        self.proxy_url = entry.get_text().strip()
        self._socks_ok = None
        self._schedule_save()

    def on_opacity_changed(self, scale):
        self.panel_opacity = scale.get_value()
        self._schedule_theme_apply()
        self._schedule_save()

    def _schedule_theme_apply(self):
        if self._theme_source is not None:
            try:
                GLib.source_remove(self._theme_source)
            except Exception:
                pass
        self._theme_source = GLib.timeout_add(80, self._flush_theme_apply)

    def _flush_theme_apply(self):
        self._theme_source = None
        self.apply_dynamic_theme()
        return False

    def on_cover_size_changed(self, scale):
        self.cover_size = int(scale.get_value())
        self.cover_image.set_size_request(self.cover_size, self.cover_size)
        if self.cover_gif.animation is not None:
            self.cover_gif.start(self.cover_gif.animation)
        else:
            self.update_cover()
        self._schedule_save()

    def _image_filter(self):
        f = Gtk.FileFilter()
        f.set_name("Изображения и GIF")
        f.add_mime_type("image/*")
        for pattern in ("*.gif", "*.webp", "*.apng", "*.png", "*.jpg", "*.jpeg"):
            f.add_pattern(pattern)
        return f

    def _audio_filter(self):
        f = Gtk.FileFilter()
        f.set_name("Аудио файлы")
        f.add_mime_type("audio/*")
        for ext in AUDIO_EXTS:
            f.add_pattern(f"*{ext}")
        return f

    def on_choose_bg(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Выберите фоновое изображение или GIF")
        dialog.set_default_filter(self._image_filter())
        dialog.open(self.window, None, self.on_bg_selected)

    def on_bg_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file:
                self.bg_image = file.get_path()
                self.apply_background()
                self.apply_dynamic_theme()
                self.save_settings()
                log.info("Фон установлен: %s", os.path.basename(self.bg_image))
        except Exception:
            pass

    def on_reset_bg(self, button):
        self.bg_image = None
        self.apply_background()
        self.apply_dynamic_theme()
        self.save_settings()
        log.info("Фон сброшен")

    def get_theme_bg_color(self):
        return {"dark": "#1e1e2e", "neon": "#121214", "retro": "#f4ecd8"}.get(
            self.current_theme, "#1e1e2e")

    def set_solid_background(self):
        color_hex = self.get_theme_bg_color().lstrip('#')
        pixel = (int(color_hex, 16) << 8) | 0xFF
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 8, 8)
        pixbuf.fill(pixel)
        self.bg_picture.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

    def apply_background(self):
        self.bg_gif.clear()
        if not self.bg_image or not os.path.exists(self.bg_image):
            self.set_solid_background()
            if hasattr(self, 'bg_info_label'):
                self.bg_info_label.set_label("Фон не установлен (заливка цветом темы)")
            return
        if hasattr(self, 'bg_info_label'):
            self.bg_info_label.set_label(f"Текущий фон: {os.path.basename(self.bg_image)}")
        try:
            ext = os.path.splitext(self.bg_image)[1].lower()
            if ext in ('.gif', '.webp', '.apng'):
                anim = GdkPixbuf.PixbufAnimation.new_from_file(self.bg_image)
                if anim.is_static_image():
                    pixbuf = anim.get_static_image()
                    self.bg_picture.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
                    return
                self.bg_gif.start(anim)
            else:
                self.bg_picture.set_paintable(Gdk.Texture.new_from_filename(self.bg_image))
        except Exception as e:
            log.warning("Ошибка установки фона: %s", e)
            self.set_solid_background()

    def _render_bg_frame(self, frame):
        if not self._alive():
            return
        self.bg_picture.set_paintable(Gdk.Texture.new_for_pixbuf(frame))

    def update_accent_button_color(self):
        display = Gdk.Display.get_default()
        if display is None:
            return
        css = (
            "button.accent-button {"
            f" background-color: {self.accent_color};"
            f" background-image: linear-gradient({self.accent_color}, {self.accent_color});"
            " border: 1px solid rgba(0,0,0,0.35);"
            " border-radius: 6px;"
            " min-width: 36px; min-height: 24px;"
            " padding: 0; box-shadow: none; }"
            "button.accent-button:hover {"
            f" background-image: linear-gradient({self.accent_color}, {self.accent_color});"
            " }"
        )
        load_css(self.accent_css_provider, css)
        if not self._accent_provider_added:
            Gtk.StyleContext.add_provider_for_display(
                display, self.accent_css_provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            self._accent_provider_added = True

    def apply_dynamic_theme(self):
        display = Gdk.Display.get_default()
        if display is None:
            return
        css_string = generate_theme_css(self.accent_color, self.current_theme, self.panel_opacity)
        load_css(self.css_provider, css_string)
        if not self._theme_provider_added:
            Gtk.StyleContext.add_provider_for_display(
                display, self.css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            self._theme_provider_added = True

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
                self.icons.set_color(self.accent_color)
                self.save_settings()
        except Exception:
            pass

    # ==================== ОБЛОЖКИ ====================
    def show_cover_placeholder(self):
        self.cover_gif.clear()
        pixbuf = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8,
                                      self.cover_size, self.cover_size)
        pixbuf.fill(0x404040FF)
        self.cover_image.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))

    def update_cover(self, track_path=None):
        self.cover_gif.clear()
        cover_to_show = None
        if self.active_playlist:
            pl_cover = self.get_playlist_cover(self.active_playlist)
            if pl_cover and os.path.exists(pl_cover):
                cover_to_show = pl_cover
        if not cover_to_show and track_path:
            cover_to_show = self.find_cover_for_track(track_path)
        if not cover_to_show:
            self.show_cover_placeholder()
            return
        try:
            ext = os.path.splitext(cover_to_show)[1].lower()
            if ext in ('.gif', '.webp', '.apng'):
                anim = GdkPixbuf.PixbufAnimation.new_from_file(cover_to_show)
                if anim and not anim.is_static_image():
                    self.cover_gif.start(anim)
                    return
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                cover_to_show, self.cover_size, self.cover_size, True)
            self.cover_image.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
        except Exception as e:
            log.warning("Ошибка загрузки обложки %s: %s", cover_to_show, e)
            self.show_cover_placeholder()

    def _render_cover_frame(self, frame):
        if not self._alive():
            return
        try:
            scaled = frame.scale_simple(self.cover_size, self.cover_size,
                                        GdkPixbuf.InterpType.BILINEAR)
            self.cover_image.set_paintable(Gdk.Texture.new_for_pixbuf(scaled or frame))
        except Exception as e:
            log.warning("Ошибка отрисовки кадра обложки: %s", e)

    def get_playlist_cover(self, playlist_name):
        try:
            path = os.path.join(PLAYLISTS_DIR, f"{playlist_name}_cover.txt")
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return f.read().strip()
        except Exception:
            pass
        return None

    def on_set_playlist_cover(self, button):
        if not self.active_playlist:
            log.warning("Сначала выберите или создайте плейлист")
            return
        dialog = Gtk.FileDialog()
        dialog.set_title("Выберите обложку для плейлиста (GIF/IMG)")
        dialog.set_default_filter(self._image_filter())
        dialog.open(self.window, None, self.on_playlist_cover_selected)

    def on_playlist_cover_selected(self, dialog, result):
        try:
            file = dialog.open_finish(result)
            if file and self.active_playlist:
                path = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}_cover.txt")
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(file.get_path())
                self.update_cover()
                log.info("Обложка плейлиста '%s' установлена", self.active_playlist)
        except Exception:
            pass

    def find_cover_for_track(self, track_path):
        folder = os.path.dirname(track_path)
        if not folder:
            return None
        cover_names = ["cover.jpg", "cover.png", "folder.jpg", "folder.png",
                       "front.jpg", "front.png", "Cover.jpg", "Cover.png",
                       "Folder.jpg", "Folder.png", "Front.jpg", "Front.png",
                       "COVER.jpg", "COVER.png", "cover.gif", "folder.gif"]
        for name in cover_names:
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                return path
        return None

    # ==================== ПЛЕЙЛИСТЫ ====================
    def load_settings(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    s = json.load(f)
                self.active_playlist = s.get("active_playlist", "")
                self.current_theme = s.get("theme", "dark")
                self.accent_color = s.get("accent_color", "#89b4fa")
                self.bg_image = s.get("bg_image", None)
                self.panel_opacity = s.get("panel_opacity", 0.85)
                self.cover_size = s.get("cover_size", 200)
                self.proxy_url = s.get("proxy_url", "")
        except Exception as e:
            log.exception("Ошибка загрузки настроек: %s", e)

    def save_settings(self):
        try:
            settings = {
                "active_playlist": self.active_playlist,
                "theme": self.current_theme,
                "accent_color": self.accent_color,
                "bg_image": self.bg_image,
                "panel_opacity": self.panel_opacity,
                "cover_size": self.cover_size,
                "proxy_url": self.proxy_url,
            }
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except Exception as e:
            log.exception("Ошибка сохранения настроек: %s", e)

    def load_all_playlists(self):
        self.playlists = {}
        self.playlist_names = []
        if not os.path.exists(PLAYLISTS_DIR):
            return
        for filename in sorted(os.listdir(PLAYLISTS_DIR)):
            if not filename.endswith(".json"):
                continue
            name = filename[:-5]
            try:
                with open(os.path.join(PLAYLISTS_DIR, filename), 'r', encoding='utf-8') as f:
                    data = json.load(f)
                tracks = data.get("tracks", []) if isinstance(data, dict) else data
                self.playlists[name] = tracks
                self.playlist_names.append(name)
            except Exception as e:
                log.warning("Ошибка загрузки плейлиста %s: %s", name, e)
        self.playlist_dropdown.set_model(Gtk.StringList.new(self.playlist_names))

    def on_playlist_changed(self, dropdown, pspec):
        selected = dropdown.get_selected()
        if 0 <= selected < len(self.playlist_names):
            self.switch_playlist(self.playlist_names[selected])

    def add_track_row(self, path):
        self.playlist.append(path)
        row_box = Gtk.Box(spacing=8)
        row_box.append(self.icons.image("music", 16))
        label = Gtk.Label(label=os.path.basename(path), halign=Gtk.Align.START,
                          margin_top=4, margin_bottom=4)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_hexpand(True)
        row_box.append(label)
        row = Gtk.ListBoxRow()
        row.set_child(row_box)
        row.file_path = path
        self.playlist_list.append(row)
        self.update_playlist_info()

    def switch_playlist(self, name):
        if name not in self.playlists:
            return
        self.stop_preview()
        self.player.set_state(Gst.State.NULL)
        self.current_index = -1
        self._last_pos_ns = None
        self.title_label.set_label("Нет выбранного трека")
        self._updating = True
        try:
            self.progress.set_value(0)
        finally:
            self._updating = False
        self.time_label.set_label("0:00 / 0:00")
        self.playlist.clear()
        clear_listbox(self.playlist_list)
        for path in self.playlists[name]:
            if os.path.isfile(path):
                self.add_track_row(path)
        self.active_playlist = name
        self.update_cover()
        self.save_settings()

    def on_new_playlist(self, button):
        win = Gtk.Window(transient_for=self.window, modal=True)
        win.set_title("Новый плейлист")
        win.set_default_size(320, 120)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        for m in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{m}")(12)
        entry = Gtk.Entry()
        entry.set_placeholder_text("Название плейлиста...")
        box.append(entry)
        btns = Gtk.Box(spacing=6)
        btn_ok = self.icons.labelled("add", "Создать", use_accent=True)
        btn_cancel = self.icons.labelled("close", "Отмена", use_accent=True)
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
            return
        filepath = os.path.join(PLAYLISTS_DIR, f"{self.active_playlist}.json")
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(self.playlist, f, ensure_ascii=False, indent=2)
            self.playlists[self.active_playlist] = list(self.playlist)
            if button is not None:
                log.info("Плейлист '%s' сохранён (%d треков)",
                         self.active_playlist, len(self.playlist))
        except Exception as e:
            log.exception("Ошибка сохранения плейлиста: %s", e)

    def on_remove_track(self, button):
        row = self.playlist_list.get_selected_row()
        if row is None:
            return
        index = row.get_index()
        if not (0 <= index < len(self.playlist)):
            return
        was_current = (index == self.current_index)
        if was_current:
            self.player.set_state(Gst.State.NULL)
            self.title_label.set_label("Нет выбранного трека")
            self.current_index = -1
            self._last_pos_ns = None
            self.update_cover()
        self.playlist.pop(index)
        self.playlist_list.remove(row)
        self.update_playlist_info()
        if not was_current and index < self.current_index:
            self.current_index -= 1
            self.highlight_current_track()
        self.on_save_current_playlist(None)

    def on_playlist_right_click(self, gesture, n_press, x, y):
        row = self.playlist_list.get_row_at_y(y)
        if row:
            self.playlist_list.select_row(row)
            self._show_row_menu(self.playlist_list, self._build_pl_menu(), x, y)

    def _build_pl_menu(self):
        group = Gio.SimpleActionGroup()
        action = Gio.SimpleAction.new("delete-pl-track", None)
        action.connect("activate", lambda *a: self.on_remove_track(None))
        group.add_action(action)
        self.window.insert_action_group("pl", group)
        self._pl_actions = group
        menu = Gio.Menu()
        menu.append_item(Gio.MenuItem.new("Удалить из плейлиста", "pl.delete-pl-track"))
        return menu

    # ==================== ФАЙЛЫ / M3U / DND ====================
    def on_add_files(self, button):
        dialog = Gtk.FileDialog()
        dialog.set_title("Добавить аудиофайлы")
        dialog.set_default_filter(self._audio_filter())
        dialog.open_multiple(self.window, None, self.on_files_selected)
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

    def _on_files_selected(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
<<<<<<< HEAD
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
=======
            self._ensure_active_playlist()
            for file in files or []:
                path = file.get_path()
                if path and path not in self.playlist:
                    self.add_track_row(path)
                    self.add_to_library(path)
            self.refresh_library_view()
            self.on_save_current_playlist(None)
            if self.current_index == -1 and self.playlist:
                self.play_index(0)
        except Exception:
            pass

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
            if not file:
                return
            self._ensure_active_playlist()
            added = self.parse_m3u(file.get_path())
            self.refresh_library_view()
            if added:
                self.on_save_current_playlist(None)
                if self.current_index == -1 and self.playlist:
                    self.play_index(len(self.playlist) - added)
            else:
                log.info("В плейлисте не найдено доступных локальных треков.")
        except Exception:
            pass

    def parse_m3u(self, m3u_path):
        m3u_dir = os.path.dirname(m3u_path)
        added = 0
        try:
            with open(m3u_path, 'r', encoding='utf-8-sig', errors='ignore') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if line.startswith('file://'):
                        line = urllib.parse.unquote(urllib.parse.urlparse(line).path)
                    elif line.startswith(('http://', 'https://')):
                        continue
                    path = line if os.path.isabs(line) else os.path.normpath(
                        os.path.join(m3u_dir, line))
                    if os.path.isfile(path) and path not in self.playlist:
                        self.add_track_row(path)
                        self.add_to_library(path)
                        added += 1
        except Exception as e:
            log.exception("Ошибка чтения файла %s: %s", m3u_path, e)
        return added

    def setup_drag_drop(self):
        drop_target = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop_target.connect("drop", self.on_file_drop)
        self.window.add_controller(drop_target)

    def on_file_drop(self, target, value, x, y):
        try:
            self._ensure_active_playlist()
            added = 0
            for gfile in value:
                path = gfile.get_path()
                if path and os.path.isfile(path) and path not in self.playlist:
                    if os.path.splitext(path)[1].lower() in AUDIO_EXTS:
                        self.add_track_row(path)
                        self.add_to_library(path)
                        added += 1
            if added:
                self.refresh_library_view()
                self.on_save_current_playlist(None)
                if self.current_index == -1:
                    self.play_index(len(self.playlist) - added)
        except Exception as e:
            log.exception("Ошибка при перетаскивании: %s", e)

    # ==================== ГОРЯЧИЕ КЛАВИШИ ====================
    def setup_hotkeys(self):
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.LOCAL)
        self.window.add_controller(controller)

        def guard(fn):
            def handler(*args):
                if self._typing_in_text_widget():
                    return False
                fn()
                return True
            return handler

        shortcuts = [
            ("space", guard(self.toggle_play)),
            ("<Control>o", guard(lambda: self.on_add_files(None))),
            ("<Control>m", guard(lambda: self.on_open_m3u(None))),
            ("<Control>s", guard(lambda: self.on_save_current_playlist(None))),
            ("Right", guard(self.seek_forward)),
            ("Left", guard(self.seek_backward)),
            ("Up", guard(lambda: self.change_volume(0.05))),
            ("Down", guard(lambda: self.change_volume(-0.05))),
            ("Delete", guard(lambda: self.on_remove_track(None))),
            ("n", guard(lambda: self.on_next(None))),
            ("p", guard(lambda: self.on_prev(None))),
        ]
        for key, cb in shortcuts:
            controller.add_shortcut(Gtk.Shortcut.new(
                trigger=Gtk.ShortcutTrigger.parse_string(key),
                action=Gtk.CallbackAction.new(cb)))

    def _typing_in_text_widget(self):
        focus = self.window.get_focus() if hasattr(self, 'window') else None
        return isinstance(focus, (Gtk.Editable, Gtk.TextView))

    def toggle_play(self):
        """Единая кнопка Play/Pause."""
        _, state, _ = self.player.get_state(0)
        if state == Gst.State.PLAYING:
            self.player.set_state(Gst.State.PAUSED)
            self._last_pos_ns = None
            self.update_play_button(False)
        elif self.current_index == -1 and self.playlist:
            self.play_index(0)
        else:
            self.player.set_state(Gst.State.PLAYING)
            self.update_play_button(True)

    def seek_forward(self):
        try:
            duration = self.player.query_duration(Gst.Format.TIME)[1]
            position = self.player.query_position(Gst.Format.TIME)[1]
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH,
                                    min(position + SEEK_JUMP_SEC * Gst.SECOND, duration))
            self._last_pos_ns = None
        except Exception:
            pass

    def seek_backward(self):
        try:
            position = self.player.query_position(Gst.Format.TIME)[1]
            self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH,
                                    max(position - SEEK_JUMP_SEC * Gst.SECOND, 0))
            self._last_pos_ns = None
        except Exception:
            pass

    def change_volume(self, delta):
        if self.volume_element:
            current = self.volume_element.get_property("volume")
            new_vol = max(0.0, min(2.0, current + delta))
            self.volume_element.set_property("volume", new_vol)
            self._volume_changing = True
            try:
                self.volume_scale.set_value(new_vol)
            finally:
                self._volume_changing = False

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
            log.warning("Файл не найден: %s", path)
            return
        self.stop_preview()
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
        self.current_index = index
        self._last_pos_ns = None
        self.player.set_state(Gst.State.NULL)
<<<<<<< HEAD
        self.player.set_property("uri", GLib.filename_to_uri(path))
        self.player.set_state(Gst.State.PLAYING)
        self.is_playing = True
        self.play_btn.set_label("⏸ Пауза")

        meta = read_metadata(path)
        self.title_label.set_label(meta['title'])
        self.artist_label.set_label(meta['artist'])
        self.album_label.set_label(meta['album'])
=======
        self.player.set_property("uri", GLib.filename_to_uri(path, None))
        ret = self.player.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            log.error("Не удалось воспроизвести: %s", path)
            self.current_index = -1
            self.title_label.set_label(f"❌ Не удалось воспроизвести: {os.path.basename(path)}")
            self.player.set_state(Gst.State.NULL)
            self.update_play_button(False)
            return
        self.title_label.set_label(os.path.basename(path))
        self.update_cover(path)
        self.highlight_current_track()
        self.update_play_stats(path)
        self.update_play_button(True)

    def highlight_current_track(self):
        if self.current_index < 0:
            return
        row = self.playlist_list.get_row_at_index(self.current_index)
        if row:
            self.playlist_list.select_row(row)
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

        pb = load_cover_pixbuf(path, 220)
        if pb:
            self.cover_image.set_from_pixbuf(pb)
        else:
            self.cover_image.set_from_icon_name("audio-x-generic-symbolic")

<<<<<<< HEAD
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
=======
    def on_play(self, button):
        if self.playlist and self.current_index == -1:
            self.play_index(0)
        else:
            self.player.set_state(Gst.State.PLAYING)
            self.update_play_button(True)

    def on_pause(self, button):
        self.player.set_state(Gst.State.PAUSED)
        self._last_pos_ns = None
        self.update_play_button(False)

    def on_stop(self, button):
        self.player.set_state(Gst.State.NULL)
        self._last_pos_ns = None
        self._updating = True
        try:
            self.progress.set_value(0)
        finally:
            self._updating = False
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
        self.time_label.set_label("0:00 / 0:00")
        self.update_play_button(False)

<<<<<<< HEAD
=======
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

>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
    def on_volume_changed(self, scale):
        if self._volume_changing:
            return
        if self.volume_element:
            self.volume_element.set_property("volume", scale.get_value())

    def update_progress(self):
        if not self._alive():
            return False
        playing = (self.player.get_state(0)[1] == Gst.State.PLAYING)
        self.update_play_button(playing)
        if not playing:
            self._last_pos_ns = None
            return True
        try:
            ok_p, position = self.player.query_position(Gst.Format.TIME)
            ok_d, duration = self.player.query_duration(Gst.Format.TIME)
            if not (ok_p and ok_d and duration > 0):
                return True
            self._updating = True
            try:
<<<<<<< HEAD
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
=======
                self.progress.set_value((position / duration) * 100)
            finally:
                self._updating = False
            self.time_label.set_label(
                f"{self.format_time(position // Gst.SECOND)} / "
                f"{self.format_time(duration // Gst.SECOND)}")
            if self._last_pos_ns is not None:
                delta = (position - self._last_pos_ns) / Gst.SECOND
                if 0 < delta < LISTEN_DELTA_MAX:
                    self._listen_accum += delta
                    if self._listen_accum >= 1.0:
                        whole = int(self._listen_accum)
                        self._listen_accum -= whole
                        old = int(self.profile.get("listening_time", 0))
                        new = old + whole
                        self.profile["listening_time"] = new
                        if new // 60 != old // 60:
                            self.save_profile()
                            self.refresh_profile_stats()
            self._last_pos_ns = position
        except Exception:
            pass
        return True

    def format_time(self, seconds):
        seconds = max(0, int(seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

    def on_progress_changed(self, scale):
        if self._updating:
            return
        try:
            duration = self.player.query_duration(Gst.Format.TIME)[1]
            if duration > 0:
                new_pos = int((scale.get_value() / 100) * duration)
                self.player.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, new_pos)
<<<<<<< HEAD
=======
                self._last_pos_ns = None
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)
        except Exception:
            pass

    def on_eos(self, bus, message):
<<<<<<< HEAD
        if self.current_index + 1 < len(self.playlist):
            self.play_index(self.current_index + 1)
        else:
            self.player.set_state(Gst.State.NULL)
            self.is_playing = False
            self.play_btn.set_label("▶ Играть")
            self.progress.set_value(0)
=======
        self._last_pos_ns = None
        if self.playlist and 0 <= self.current_index < len(self.playlist) - 1:
            self.play_index(self.current_index + 1)
        else:
            self.player.set_state(Gst.State.NULL)
            self._updating = True
            try:
                self.progress.set_value(0)
            finally:
                self._updating = False
            self.time_label.set_label("0:00 / 0:00")
            self.title_label.set_label("Плейлист завершён")
            self.update_play_button(False)
>>>>>>> 737d81a (fix: accent selection via list>row:selected with explicit rgba colors)

    def on_error(self, bus, message):
        err, debug = message.parse_error()
        log.error("Ошибка GStreamer: %s", err.message)



if __name__ == "__main__":
    setup_logging()
    app = PlasticPlayer()
    app.run(None)
