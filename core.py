#!/usr/bin/env python3
"""Plastic Player Core — бизнес-логика без GUI-зависимостей.

Этот модуль не импортирует GTK/GStreamer, поэтому его можно
переиспользовать на Android (Kivy), в CLI или в веб-бэкенде.
"""
import os
import json
import re
import urllib.request
import urllib.parse
from datetime import datetime

# === ПУТИ (на Android позже подменяются через set_paths) ===
CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "plastic-player")
PLAYLISTS_DIR = os.path.join(CONFIG_DIR, "playlists")
LIBRARY_FILE = os.path.join(CONFIG_DIR, "library.json")
PROFILE_FILE = os.path.join(CONFIG_DIR, "profile.json")
SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")

UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9,ru;q=0.8"}
AUDIO_EXTS = ('.mp3', '.flac', '.ogg', '.wav', '.m4a', '.opus')
PROXIED_HOSTS = ("youtube.com", "youtu.be", "googlevideo.com",
                 "soundcloud.com", "sndcdn.com", "archive.org")


def resolve_downloads_dir():
    """~/Music, а если недоступна — XDG_DATA_HOME."""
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


def safe_filename(title):
    """Убирает запрещённые символы из имени файла."""
    return "".join(c for c in title if c not in '\\/:*?"<>|').strip() or "track"


def is_audio_file(path):
    """Проверяет расширение файла."""
    return os.path.splitext(path)[1].lower() in AUDIO_EXTS


def find_cover_for_track(track_path):
    """Ищет обложку в папке трека."""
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


def ensure_dirs():
    """Создаёт необходимые директории."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(PLAYLISTS_DIR, exist_ok=True)


def make_opener(proxy_url=""):
    """urllib opener с поддержкой прокси."""
    if proxy_url:
        handler = urllib.request.ProxyHandler({'http': proxy_url, 'https': proxy_url})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()


def ytdlp_opts(proxy_url="", extra=None):
    """Общие опции yt-dlp (включая фикс no-http2 для прокси)."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "proxy": proxy_url if proxy_url else None,
        "compat_opts": ["no-http2"],
    }
    if extra:
        opts.update(extra)
    return opts


# ============================================================
#  ПОИСК
# ============================================================
class MusicSearcher:
    SOURCES = ["Bandcamp", "Hitmos (бесплатно)", "Archive.org",
               "Deezer (превью)", "SoundCloud", "YouTube (VPN)"]

    def __init__(self, proxy_url=""):
        self.proxy_url = proxy_url

    def get_opener(self):
        return make_opener(self.proxy_url)

    def _fetch(self, url, timeout=15):
        req = urllib.request.Request(url, headers=UA)
        with self.get_opener().open(req, timeout=timeout) as resp:
            return resp.read()

    def search(self, query, source):
        """Единая точка входа. source — индекс из SOURCES."""
        if source == 0:
            return self.search_bandcamp(query)
        if source == 1:
            return self.search_hitmos(query)
        if source == 2:
            return self.search_archive(query)
        if source == 3:
            return self.search_deezer(query)
        prefix = "scsearch" if source == 4 else "ytsearch"
        return self.search_ytdlp(f"{prefix}8:{query}")

    @staticmethod
    def needs_ytdlp(source):
        return source >= 4

    def search_bandcamp(self, query):
        try:
            url = f"https://bandcamp.com/search?q={urllib.parse.quote(query)}&item_type=t"
            html = self._fetch(url).decode('utf-8', errors='ignore')
            tracks = re.findall(
                r'<div class="result-info">.*?<a href="([^"]+)".*?class="heading"[^>]*>([^<]+)</a>'
                r'.*?<span class="subhead"[^>]*>([^<]+)</span>', html, re.DOTALL)
            results = []
            for link, title, artist in tracks[:10]:
                artist = artist.strip()
                title = title.strip()
                results.append({
                    "title": f"{artist} — {title}" if artist else title,
                    "uploader": "Bandcamp",
                    "duration": "---",
                    "url": link if link.startswith("http") else f"https://bandcamp.com{link}",
                    "kind": "bandcamp_page",
                })
            return (results, None) if results else ([], "Ничего не найдено на Bandcamp")
        except Exception as ex:
            return [], f"Ошибка Bandcamp: {ex}"

    def search_hitmos(self, query):
        try:
            url = f"https://hitmos.online/?s={urllib.parse.quote(query)}"
            html = self._fetch(url).decode('utf-8', errors='ignore')
            links = re.findall(r'<h2 class="entry-title"><a href="([^"]+)">([^<]+)</a></h2>', html)
            if not links:
                links = re.findall(r'<a href="(https://hitmos\.online/[^"]+)" title="([^"]+)"', html)
            results = []
            for link, title in links[:10]:
                results.append({
                    "title": title.replace("&amp;", "&").replace("&quot;", '"'),
                    "uploader": "Hitmos",
                    "duration": "---",
                    "url": link,
                    "kind": "hitmos_page",
                })
            return (results, None) if results else ([], "Ничего не найдено на Hitmos")
        except Exception as ex:
            return [], f"Ошибка Hitmos: {ex}"

    def search_archive(self, query):
        q = f'({query}) AND mediatype:(audio) AND format:(VBR MP3)'
        params = {"q": q, "fl[]": "identifier,title,creator", "rows": "8", "output": "json"}
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
        try:
            data = json.loads(self._fetch(url, 20).decode())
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

    def search_deezer(self, query):
        url = "https://api.deezer.com/search?q=" + urllib.parse.quote(query) + "&limit=10"
        try:
            data = json.loads(self._fetch(url).decode())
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

    def search_ytdlp(self, search_query):
        import yt_dlp
        opts = ytdlp_opts(self.proxy_url, {"skip_download": True, "socket_timeout": 15})
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_query, download=False)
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


# ============================================================
#  ИЗВЛЕЧЕНИЕ ССЫЛОК / ПОТОКОВ
# ============================================================
class TrackExtractor:
    """Достаёт прямые ссылки на mp3 и URL для предпрослушивания."""

    def __init__(self, proxy_url=""):
        self.proxy_url = proxy_url

    def get_opener(self):
        return make_opener(self.proxy_url)

    def _html(self, url, timeout=15):
        req = urllib.request.Request(url, headers=UA)
        with self.get_opener().open(req, timeout=timeout) as resp:
            return resp.read().decode('utf-8', errors='ignore')

    # --- Bandcamp ---
    def bandcamp_stream(self, page_url):
        html = self._html(page_url)
        m = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
        if m:
            return m.group(1)
        m = re.search(r'trackinfo\s*=\s*(\[.*?\]);', html, re.DOTALL)
        if m:
            try:
                data = json.loads(m.group(1))
                if data:
                    return data[0].get('file', {}).get('mp3-128')
            except Exception:
                pass
        return None

    def bandcamp_download_item(self, item):
        html = self._html(item['url'])
        m = re.search(r'"file":\s*\{\s*"mp3-128":\s*"([^"]+)"', html)
        if not m:
            m = re.search(r'"mp3-v0":\s*"([^"]+)"', html)
        if m:
            return {"title": item['title'], "url": m.group(1), "kind": "direct_mp3"}, None
        return None, "Не найдена ссылка на MP3 (трек может быть платным)"

    # --- Hitmos ---
    def hitmos_download_item(self, item):
        html = self._html(item['url'])
        m = re.search(r'(https://hitmos\.online/wp-content/uploads/[^"\']+\.mp3)', html)
        if not m:
            m = re.search(r'data-href="([^"]+\.mp3)"', html)
        if m:
            return {"title": item['title'], "url": m.group(1), "kind": "direct_mp3"}, None
        return None, "Не найдена ссылка на MP3"

    # --- Archive.org ---
    def archive_tracks(self, identifier):
        url = f"https://archive.org/metadata/{identifier}"
        req = urllib.request.Request(url, headers=UA)
        with self.get_opener().open(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        tracks = []
        for f in data.get("files", []):
            name = f.get("name", "")
            fmt = f.get("format", "")
            if name.lower().endswith(".mp3") and "MP3" in fmt:
                tracks.append({
                    "name": name,
                    "url": f"https://archive.org/download/{identifier}/{urllib.parse.quote(name)}",
                    "kind": "direct_mp3",
                    "title": os.path.splitext(name)[0],
                })
        return tracks

    def archive_first_stream(self, identifier):
        tracks = self.archive_tracks(identifier)
        return tracks[0]["url"] if tracks else None

    # --- Универсальный поток для превью ---
    def preview_stream(self, item):
        kind = item.get("kind")
        if kind == "bandcamp_page":
            return self.bandcamp_stream(item['url'])
        if kind == "deezer":
            return item['url']
        if kind == "archive":
            return self.archive_first_stream(item['url'])
        if kind == "direct_mp3":
            return item['url']
        if kind == "hitmos_page":
            dl_item, err = self.hitmos_download_item(item)
            return dl_item["url"] if dl_item else None
        # YouTube / SoundCloud
        import yt_dlp
        opts = ytdlp_opts(self.proxy_url, {"skip_download": True, "format": "bestaudio/best"})
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(item['url'], download=False)
            return info.get('url')


# ============================================================
#  СКАЧИВАНИЕ
# ============================================================
class Downloader:
    def __init__(self, proxy_url="", downloads_dir=None):
        self.proxy_url = proxy_url
        self.downloads_dir = downloads_dir or resolve_downloads_dir()

    def download(self, item):
        """Возвращает (path, error)."""
        os.makedirs(self.downloads_dir, exist_ok=True)
        path = None
        try:
            safe = safe_filename(item["title"])
            kind = item.get("kind")
            if kind in ("direct_mp3", "deezer"):
                ext = os.path.splitext(urllib.parse.urlparse(item["url"]).path)[1].lower()
                if ext not in AUDIO_EXTS:
                    ext = '.mp3'
                suffix = " (preview)" if kind == "deezer" else ""
                path = os.path.join(self.downloads_dir, safe + suffix + ext)
                req = urllib.request.Request(item["url"], headers=UA)
                timeout = 30 if kind == "deezer" else 60
                with make_opener(self.proxy_url).open(req, timeout=timeout) as resp, open(path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
            else:
                import yt_dlp
                opts = ytdlp_opts(self.proxy_url, {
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
                    base = ydl.prepare_filename(info)
                    path = os.path.splitext(base)[0] + ".mp3"
                    if not os.path.exists(path):
                        path = base
            return path, None
        except Exception as ex:
            return path, str(ex)


# ============================================================
#  БИБЛИОТЕКА
# ============================================================
class LibraryManager:
    def __init__(self):
        self.library = {}
        self.load()

    def load(self):
        try:
            if os.path.exists(LIBRARY_FILE):
                with open(LIBRARY_FILE, 'r', encoding='utf-8') as f:
                    self.library = json.load(f)
        except Exception as e:
            print(f"Ошибка загрузки библиотеки: {e}")
            self.library = {}

    def save(self):
        try:
            with open(LIBRARY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.library, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения библиотеки: {e}")

    def add(self, track_path):
        if track_path not in self.library:
            self.library[track_path] = {
                "plays": 0,
                "last_played": None,
                "added_at": datetime.now().isoformat(),
            }
            self.save()
            return True
        return False

    def remove(self, track_path):
        if track_path in self.library:
            del self.library[track_path]
            self.save()
            return True
        return False

    def register_play(self, track_path):
        self.add(track_path)
        info = self.library.get(track_path)
        if info is not None:
            info["plays"] = info.get("plays", 0) + 1
            info["last_played"] = datetime.now().isoformat()
            self.save()

    def reset_stats(self):
        for info in self.library.values():
            info["plays"] = 0
            info["last_played"] = None
        self.save()

    def existing_count(self):
        return sum(1 for p in self.library if os.path.isfile(p))

    def filtered(self, query=""):
        """Список (path, info) существующих файлов с фильтром по имени."""
        q = (query or "").lower()
        out = []
        for path, info in sorted(self.library.items()):
            if not os.path.isfile(path):
                continue
            if q and q not in os.path.basename(path).lower():
                continue
            out.append((path, info))
        return out


# ============================================================
#  ПРОФИЛЬ
# ============================================================
class ProfileManager:
    def __init__(self):
        self.profile = {
            "username": "User",
            "total_plays": 0,
            "listening_time": 0,
            "created_at": datetime.now().isoformat(),
        }
        self.load()

    def load(self):
        try:
            if os.path.exists(PROFILE_FILE):
                with open(PROFILE_FILE, 'r', encoding='utf-8') as f:
                    self.profile.update(json.load(f))
        except Exception as e:
            print(f"Ошибка загрузки профиля: {e}")

    def save(self):
        try:
            with open(PROFILE_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.profile, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения профиля: {e}")

    def get(self, key, default=None):
        return self.profile.get(key, default)

    def set_username(self, name):
        self.profile["username"] = name
        self.save()

    def increment_plays(self):
        self.profile["total_plays"] = self.profile.get("total_plays", 0) + 1
        self.save()

    def tick_listening(self):
        """+1 секунда прослушивания; сохраняет раз в минуту."""
        self.profile["listening_time"] = self.profile.get("listening_time", 0) + 1
        if self.profile["listening_time"] % 60 == 0:
            self.save()

    def reset_stats(self):
        self.profile["total_plays"] = 0
        self.profile["listening_time"] = 0
        self.save()


# ============================================================
#  НАСТРОЙКИ
# ============================================================
class SettingsManager:
    DEFAULTS = {
        "active_playlist": "",
        "theme": "dark",
        "accent_color": "#89b4fa",
        "bg_image": None,
        "panel_opacity": 0.85,
        "cover_size": 200,
        "proxy_url": "",
    }

    def __init__(self):
        self.settings = dict(self.DEFAULTS)
        self.load()

    def load(self):
        try:
            if os.path.exists(SETTINGS_FILE):
                with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                    self.settings.update(json.load(f))
        except Exception as e:
            print(f"Ошибка загрузки настроек: {e}")

    def save(self):
        try:
            with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.settings, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Ошибка сохранения настроек: {e}")

    def get(self, key, default=None):
        return self.settings.get(key, self.DEFAULTS.get(key, default))

    def set(self, key, value, autosave=True):
        self.settings[key] = value
        if autosave:
            self.save()


# ============================================================
#  ПЛЕЙЛИСТЫ
# ============================================================
class PlaylistManager:
    def __init__(self):
        self.playlists = {}
        self.names = []
        self.load_all()

    def load_all(self):
        self.playlists = {}
        self.names = []
        if not os.path.isdir(PLAYLISTS_DIR):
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
                self.names.append(name)
            except Exception as e:
                print(f"Ошибка загрузки плейлиста {name}: {e}")

    def create(self, name):
        if not name or name in self.playlists:
            return False
        self.playlists[name] = []
        self.names.append(name)
        self.save(name, [])
        return True

    def save(self, name, tracks):
        if not name:
            return False
        try:
            with open(os.path.join(PLAYLISTS_DIR, f"{name}.json"), 'w', encoding='utf-8') as f:
                json.dump(list(tracks), f, ensure_ascii=False, indent=2)
            self.playlists[name] = list(tracks)
            return True
        except Exception as e:
            print(f"Ошибка сохранения плейлиста: {e}")
            return False

    def existing_tracks(self, name):
        return [p for p in self.playlists.get(name, []) if os.path.isfile(p)]

    # --- обложки ---
    def get_cover(self, name):
        try:
            path = os.path.join(PLAYLISTS_DIR, f"{name}_cover.txt")
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return f.read().strip()
        except Exception:
            pass
        return None

    def set_cover(self, name, cover_path):
        try:
            with open(os.path.join(PLAYLISTS_DIR, f"{name}_cover.txt"), 'w', encoding='utf-8') as f:
                f.write(cover_path)
            return True
        except Exception as e:
            print(f"Ошибка сохранения обложки: {e}")
            return False

    # --- M3U ---
    @staticmethod
    def parse_m3u(m3u_path):
        """Возвращает список существующих локальных путей из m3u."""
        base = os.path.dirname(m3u_path)
        out = []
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
                    path = line if os.path.isabs(line) else os.path.normpath(os.path.join(base, line))
                    if os.path.isfile(path):
                        out.append(path)
        except Exception as e:
            print(f"Ошибка чтения файла {m3u_path}: {e}")
        return out