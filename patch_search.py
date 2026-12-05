#!/usr/bin/env python3
"""Добавляет выбор источника поиска: Deezer / SoundCloud / YouTube"""

with open('main.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Добавляем выпадающий список источников в интерфейс поиска
old_header = '''        header = Gtk.Label(label="🌐 Поиск треков (YouTube)")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        box.append(header)'''

new_header = '''        header = Gtk.Label(label="🌐 Поиск треков в интернете")
        header.add_css_class("title")
        header.set_halign(Gtk.Align.START)
        box.append(header)

        src_row = Gtk.Box(spacing=10)
        src_row.append(Gtk.Label(label="Источник:"))
        self.source_names = ["Deezer (работает без VPN)", "SoundCloud", "YouTube (нужен VPN)"]
        self.source_dropdown = Gtk.DropDown.new(Gtk.StringList.new(self.source_names), None)
        self.source_dropdown.set_selected(0)
        src_row.append(self.source_dropdown)
        box.append(src_row)'''

assert old_header in code, "Не найден блок заголовка поиска!"
code = code.replace(old_header, new_header)

# 2. Заменяем _search_worker на мульти-источниковый
old_worker_start = "    def _search_worker(self, query):"
old_worker_end = "    def _show_search_results(self, results, error):"
i1 = code.index(old_worker_start)
i2 = code.index(old_worker_end)

new_worker = '''    def _search_worker(self, query):
        """Фоновый поиск с выбором источника"""
        source = getattr(self, "_current_source", 0)
        results, error = [], None
        if source == 0:
            results, error = self._search_deezer(query)
        else:
            prefix = "scsearch" if source == 1 else "ytsearch"
            results, error = self._search_ytdlp(f"{prefix}8:{query}")
        GLib.idle_add(self._show_search_results, results, error)

    def _search_deezer(self, query):
        """Deezer API — без ключей, доступен из РФ"""
        import urllib.parse
        url = "https://api.deezer.com/search?q=" + urllib.parse.quote(query) + "&limit=10"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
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
        opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                "noplaylist": True, "socket_timeout": 15}
        results = []
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_query, download=False)
                for e in (info.get("entries") or []):
                    if not e:
                        continue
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

'''

code = code[:i1] + new_worker + code[i2:]

# 3. on_search_tracks: запоминаем выбранный источник, убираем жёсткую проверку yt-dlp для Deezer
old_check = '''        try:
            import yt_dlp  # noqa: F401
        except ImportError:
            self.search_status.set_label(
                "❌ Не установлен yt-dlp! Выполни: pip install yt-dlp --break-system-packages")
            return
        self.search_btn.set_sensitive(False)'''

new_check = '''        self._current_source = self.source_dropdown.get_selected()
        if self._current_source != 0:
            try:
                import yt_dlp  # noqa: F401
            except ImportError:
                self.search_status.set_label(
                    "❌ Не установлен yt-dlp! pip install yt-dlp --break-system-packages")
                return
        self.search_btn.set_sensitive(False)'''

assert old_check in code, "Не найден блок проверки yt-dlp!"
code = code.replace(old_check, new_check)

# 4. Скачивание: для Deezer качаем превью напрямую через urllib
old_dl_start = "    def _download_worker(self, item, dl_btn):"
old_dl_end = "    def _download_done(self, path, error, dl_btn, item):"
i1 = code.index(old_dl_start)
i2 = code.index(old_dl_end)

new_dl = '''    def _download_worker(self, item, dl_btn):
        os.makedirs(DOWNLOADS_DIR, exist_ok=True)
        path, error = None, None
        if item.get("kind") == "deezer":
            # Превью Deezer — обычный mp3 по прямой ссылке
            try:
                safe = "".join(c for c in item["title"] if c not in '\\\\/:*?"<>|').strip()
                path = os.path.join(DOWNLOADS_DIR, safe + " (preview).mp3")
                req = urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as resp, open(path, "wb") as f:
                    f.write(resp.read())
            except Exception as ex:
                error = str(ex)
        else:
            import yt_dlp
            opts = {
                "quiet": True, "no_warnings": True, "noplaylist": True,
                "socket_timeout": 20,
                "format": "bestaudio/best",
                "outtmpl": os.path.join(DOWNLOADS_DIR, "%(title)s.%(ext)s"),
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }],
            }
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(item["url"], download=True)
                    base = ydl.prepare_filename(info)
                    path = os.path.splitext(base)[0] + ".mp3"
                    if not os.path.exists(path):
                        path = base
            except Exception as ex:
                error = str(ex)
        GLib.idle_add(self._download_done, path, error, dl_btn, item)

'''

code = code[:i1] + new_dl + code[i2:]

with open('main.py', 'w', encoding='utf-8') as f:
    f.write(code)

print("✅ Готово! Источники: Deezer (без VPN) / SoundCloud / YouTube")