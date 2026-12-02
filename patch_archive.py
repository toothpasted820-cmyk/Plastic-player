#!/usr/bin/env python3
"""Добавляет Archive.org (полные треки, без VPN) и убирает нерабочий VK"""

with open('main.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Меняем список источников: Archive первым, VK убираем
old_sources = 'self.source_names = ["VK Музыка (полные треки)", "Deezer (без VPN)", "SoundCloud", "YouTube (VPN)"]'
new_sources = 'self.source_names = ["Archive.org (полные треки)", "Deezer (превью)", "SoundCloud", "YouTube (VPN)"]'
assert old_sources in code, "Не найден список источников!"
code = code.replace(old_sources, new_sources)

# 2. Роутинг поиска: 0=Archive, 1=Deezer, 2=SC, 3=YT
old_route = '''        if source == 0:
            results, error = self._search_vk(query)
        elif source == 1:
            results, error = self._search_deezer(query)'''
new_route = '''        if source == 0:
            results, error = self._search_archive(query)
        elif source == 1:
            results, error = self._search_deezer(query)'''
assert old_route in code, "Не найден роутинг источников!"
code = code.replace(old_route, new_route)

# 3. Методы Archive.org — вставляем перед _search_deezer
archive_methods = '''
    def _search_archive(self, query):
        """Archive.org advancedsearch API — без ключей, доступен из РФ"""
        import urllib.parse
        # Ищем аудио-айтемы, у которых есть VBR MP3 файлы
        q = f'({query}) AND mediatype:(audio) AND format:(VBR MP3)'
        params = {
            "q": q,
            "fl[]": "identifier,title,creator",
            "rows": "8",
            "output": "json",
        }
        url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(params)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode())
            docs = data.get("response", {}).get("docs", [])
            results = []
            for d in docs:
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
                    "duration": "альбом/сборник",
                    "url": ident,          # для archive храним identifier
                    "kind": "archive",
                })
            return results, None
        except Exception as ex:
            return [], f"Archive.org ошибка: {ex}"

    def _archive_get_tracks(self, identifier):
        """Получает список mp3-файлов айтема через metadata API"""
        url = f"https://archive.org/metadata/{identifier}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        tracks = []
        for f in data.get("files", []):
            name = f.get("name", "")
            fmt = f.get("format", "")
            if name.lower().endswith(".mp3") and fmt in ("VBR MP3", "128Kbps MP3", "MP3"):
                dur = f.get("length", "0")
                # length бывает "m:ss" или секунды
                try:
                    if ":" in str(dur):
                        parts = str(dur).split(":")
                        secs = int(parts[0]) * 60 + int(float(parts[1]))
                    else:
                        secs = int(float(dur))
                    dur_str = f"{secs // 60}:{secs % 60:02d}"
                except Exception:
                    dur_str = "?"
                tracks.append({
                    "name": name,
                    "duration": dur_str,
                    "url": f"https://archive.org/download/{identifier}/{urllib.request.quote(name)}",
                })
        return tracks

'''
marker = "    def _search_deezer(self, query):"
assert marker in code
code = code.replace(marker, archive_methods + marker)

# 4. Обработка клика "Скачать" для archive: сначала показать список треков айтема
old_dl_handler = '''    def on_download_track(self, button, item, dl_btn):
        dl_btn.set_sensitive(False)'''
new_dl_handler = '''    def on_download_track(self, button, item, dl_btn):
        if item.get("kind") == "archive":
            # Айтем archive.org — раскрываем список треков
            dl_btn.set_sensitive(False)
            dl_btn.set_label("⏳ Загружаю список...")
            threading.Thread(target=self._archive_list_worker,
                             args=(item, dl_btn), daemon=True).start()
            return
        dl_btn.set_sensitive(False)'''
assert old_dl_handler in code
code = code.replace(old_dl_handler, new_dl_handler)

# 5. Воркер списка треков + отображение — перед _download_worker
archive_list_methods = '''
    def _archive_list_worker(self, item, dl_btn):
        import urllib.request
        tracks, error = [], None
        try:
            tracks = self._archive_get_tracks(item["url"])
        except Exception as ex:
            error = str(ex)
        GLib.idle_add(self._archive_show_tracks, item, tracks, error, dl_btn)

    def _archive_show_tracks(self, item, tracks, error, dl_btn):
        if error or not tracks:
            dl_btn.set_label("❌ Нет mp3")
            dl_btn.set_sensitive(True)
            self.search_status.set_label(f"❌ {error or 'В айтеме нет mp3-файлов'}")
            return
        dl_btn.set_label(f"📂 {len(tracks)} треков")
        self.search_status.set_label(
            f"📂 {item['title'][:50]} — выбери трек ниже")
        # Добавляем под-строки с отдельными треками
        for t in tracks[:30]:
            row_box = Gtk.Box(spacing=10)
            for m in ("top", "bottom", "start", "end"):
                getattr(row_box, f"set_margin_{m}")(4)
            row_box.set_margin_start(30)  # отступ = вложенность

            lbl_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            lbl_box.set_hexpand(True)
            name_lbl = Gtk.Label(label="↳ " + t["name"], halign=Gtk.Align.START, wrap=True)
            dur_lbl = Gtk.Label(label=t["duration"], halign=Gtk.Align.START)
            dur_lbl.set_opacity(0.6)
            lbl_box.append(name_lbl)
            lbl_box.append(dur_lbl)
            row_box.append(lbl_box)

            sub_item = {
                "title": os.path.splitext(t["name"])[0],
                "url": t["url"],
                "kind": "direct_mp3",
            }
            sub_btn = Gtk.Button(label="⬇️ Скачать")
            sub_btn.connect("clicked", self.on_download_track, sub_item, sub_btn)
            row_box.append(sub_btn)

            row = Gtk.ListBoxRow()
            row.set_child(row_box)
            self.search_results_list.append(row)

'''
marker_dl = "    def _download_worker(self, item, dl_btn):"
assert marker_dl in code
code = code.replace(marker_dl, archive_list_methods + marker_dl)

# 6. Скачивание direct_mp3 — по прямой ссылке, потоково
old_branch = '''        if item.get("kind") == "vk":'''
new_branch = '''        if item.get("kind") == "direct_mp3":
            try:
                safe = "".join(c for c in item["title"] if c not in '\\\\/:*?"<>|').strip()
                path = os.path.join(DOWNLOADS_DIR, safe + ".mp3")
                req = urllib.request.Request(item["url"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=60) as resp, open(path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
            except Exception as ex:
                error = str(ex)
        elif item.get("kind") == "vk":'''
assert old_branch in code
code = code.replace(old_branch, new_branch)

with open('main.py', 'w', encoding='utf-8') as f:
    f.write(code)

print("✅ Archive.org добавлен! Источник по умолчанию теперь он.")