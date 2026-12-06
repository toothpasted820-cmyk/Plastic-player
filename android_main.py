#!/usr/bin/env python3
"""Plastic Player Android — Kivy интерфейс, использующий core.py."""

import os
import sys
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.utils import get_color_from_hex

# Импорт бизнес-логики
from core import (
    MusicSearcher, TrackExtractor, Downloader,
    LibraryManager, ProfileManager, SettingsManager, PlaylistManager,
    ensure_dirs, find_cover_for_track, is_audio_file, resolve_downloads_dir,
    safe_filename, AUDIO_EXTS
)

# Настройка окна
Window.clearcolor = get_color_from_hex('#1e1e2e')


class PlasticPlayerAndroid(App):
    def build(self):
        self.title = "Plastic Player"
        
        # Инициализация менеджеров
        ensure_dirs()
        self.settings_manager = SettingsManager()
        self.library_manager = LibraryManager()
        self.profile_manager = ProfileManager()
        self.playlist_manager = PlaylistManager()
        self.searcher = MusicSearcher(self.settings_manager.get("proxy_url", ""))
        self.extractor = TrackExtractor(self.settings_manager.get("proxy_url", ""))
        self.downloader = Downloader(self.settings_manager.get("proxy_url", ""))
        
        # Основной layout
        self.root_layout = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        
        # Заголовок
        header = Label(
            text="🎵 Plastic Player",
            font_size=dp(24),
            size_hint_y=None,
            height=dp(50),
            color=get_color_from_hex('#cdd6f4')
        )
        self.root_layout.add_widget(header)
        
        # Навигация
        nav_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(5))
        
        self.btn_player = Button(
            text="Плеер",
            background_color=get_color_from_hex('#89b4fa'),
            on_press=lambda x: self.show_screen('player')
        )
        self.btn_search = Button(
            text="Поиск",
            on_press=lambda x: self.show_screen('search')
        )
        self.btn_library = Button(
            text="Библиотека",
            on_press=lambda x: self.show_screen('library')
        )
        self.btn_settings = Button(
            text="Настройки",
            on_press=lambda x: self.show_screen('settings')
        )
        
        nav_layout.add_widget(self.btn_player)
        nav_layout.add_widget(self.btn_search)
        nav_layout.add_widget(self.btn_library)
        nav_layout.add_widget(self.btn_settings)
        
        self.root_layout.add_widget(nav_layout)
        
        # Контейнер для экранов
        self.screen_container = BoxLayout()
        self.root_layout.add_widget(self.screen_container)
        
        # Показываем экран плеера по умолчанию
        self.current_screen = None
        self.show_screen('player')
        
        return self.root_layout
    
    def show_screen(self, screen_name):
        """Переключение между экранами."""
        self.screen_container.clear_widgets()
        
        # Сброс цветов кнопок
        for btn in [self.btn_player, self.btn_search, self.btn_library, self.btn_settings]:
            btn.background_color = get_color_from_hex('#45475a')
        
        if screen_name == 'player':
            self.btn_player.background_color = get_color_from_hex('#89b4fa')
            self.build_player_screen()
        elif screen_name == 'search':
            self.btn_search.background_color = get_color_from_hex('#89b4fa')
            self.build_search_screen()
        elif screen_name == 'library':
            self.btn_library.background_color = get_color_from_hex('#89b4fa')
            self.build_library_screen()
        elif screen_name == 'settings':
            self.btn_settings.background_color = get_color_from_hex('#89b4fa')
            self.build_settings_screen()
        
        self.current_screen = screen_name
    
    def build_player_screen(self):
        """Экран плеера."""
        layout = BoxLayout(orientation='vertical', spacing=dp(10))
        
        # Обложка
        self.cover_label = Label(
            text="🎵",
            font_size=dp(80),
            size_hint_y=None,
            height=dp(200),
            color=get_color_from_hex('#cdd6f4')
        )
        layout.add_widget(self.cover_label)
        
        # Название трека
        self.track_label = Label(
            text="Нет выбранного трека",
            font_size=dp(16),
            size_hint_y=None,
            height=dp(40),
            color=get_color_from_hex('#cdd6f4')
        )
        layout.add_widget(self.track_label)
        
        # Прогресс
        self.progress_bar = ProgressBar(
            max=100,
            value=0,
            size_hint_y=None,
            height=dp(30)
        )
        layout.add_widget(self.progress_bar)
        
        # Время
        self.time_label = Label(
            text="0:00 / 0:00",
            font_size=dp(14),
            size_hint_y=None,
            height=dp(30),
            color=get_color_from_hex('#a6adc8')
        )
        layout.add_widget(self.time_label)
        
        # Кнопки управления
        controls = BoxLayout(size_hint_y=None, height=dp(60), spacing=dp(10))
        
        btn_prev = Button(text="⏮", on_press=self.on_prev)
        btn_play = Button(text="▶", on_press=self.on_play_pause)
        btn_stop = Button(text="⏹", on_press=self.on_stop)
        btn_next = Button(text="⏭", on_press=self.on_next)
        
        controls.add_widget(btn_prev)
        controls.add_widget(btn_play)
        controls.add_widget(btn_stop)
        controls.add_widget(btn_next)
        
        layout.add_widget(controls)
        
        # Плейлист
        playlist_header = Label(
            text="📋 Треки",
            font_size=dp(18),
            size_hint_y=None,
            height=dp(40),
            color=get_color_from_hex('#cdd6f4')
        )
        layout.add_widget(playlist_header)
        
        # Список треков
        scroll = ScrollView(size_hint=(1, 1))
        self.playlist_list = GridLayout(cols=1, spacing=dp(5), size_hint_y=None)
        self.playlist_list.bind(minimum_height=self.playlist_list.setter('height'))
        
        # Загрузка треков из активного плейлиста
        active_playlist = self.settings_manager.get("active_playlist", "")
        if active_playlist and active_playlist in self.playlist_manager.playlists:
            for track_path in self.playlist_manager.existing_tracks(active_playlist):
                self.add_track_to_list(track_path)
        
        scroll.add_widget(self.playlist_list)
        layout.add_widget(scroll)
        
        self.screen_container.add_widget(layout)
    
    def add_track_to_list(self, track_path):
        """Добавление трека в список."""
        btn = Button(
            text=os.path.basename(track_path),
            size_hint_y=None,
            height=dp(50),
            background_color=get_color_from_hex('#313244'),
            color=get_color_from_hex('#cdd6f4'),
            on_press=lambda x, p=track_path: self.play_track(p)
        )
        self.playlist_list.add_widget(btn)
    
    def play_track(self, track_path):
        """Воспроизведение трека."""
        if not os.path.exists(track_path):
            self.show_popup("Ошибка", f"Файл не найден: {os.path.basename(track_path)}")
            return
        
        self.track_label.text = os.path.basename(track_path)
        self.library_manager.register_play(track_path)
        self.profile_manager.increment_plays()
        
        # TODO: Реализовать воспроизведение через GStreamer для Android
        self.show_popup("Инфо", f"Воспроизведение: {os.path.basename(track_path)}\n(Аудио движок в разработке)")
    
    def on_play_pause(self, button):
        """Play/Pause."""
        self.show_popup("Инфо", "Управление воспроизведением в разработке")
    
    def on_stop(self, button):
        """Stop."""
        self.progress_bar.value = 0
        self.time_label.text = "0:00 / 0:00"
    
    def on_prev(self, button):
        """Предыдущий трек."""
        self.show_popup("Инфо", "Переключение треков в разработке")
    
    def on_next(self, button):
        """Следующий трек."""
        self.show_popup("Инфо", "Переключение треков в разработке")
    
    def build_search_screen(self):
        """Экран поиска."""
        layout = BoxLayout(orientation='vertical', spacing=dp(10))
        
        # Выбор источника
        source_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        source_layout.add_widget(Label(text="Источник:", size_hint_x=0.3, color=get_color_from_hex('#cdd6f4')))
        
        self.source_spinner = Spinner(
            text=MusicSearcher.SOURCES[0],
            values=MusicSearcher.SOURCES,
            size_hint_x=0.7,
            background_color=get_color_from_hex('#313244'),
            color=get_color_from_hex('#cdd6f4')
        )
        source_layout.add_widget(self.source_spinner)
        layout.add_widget(source_layout)
        
        # Поле поиска
        search_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        
        self.search_input = TextInput(
            hint_text="Название трека или исполнитель...",
            multiline=False,
            size_hint_x=0.8,
            background_color=get_color_from_hex('#313244'),
            foreground_color=get_color_from_hex('#cdd6f4')
        )
        search_layout.add_widget(self.search_input)
        
        btn_search = Button(
            text="🔍 Найти",
            size_hint_x=0.2,
            background_color=get_color_from_hex('#89b4fa'),
            on_press=self.on_search
        )
        search_layout.add_widget(btn_search)
        layout.add_widget(search_layout)
        
        # Статус
        self.search_status = Label(
            text="Введи запрос и нажми «Найти»",
            font_size=dp(14),
            size_hint_y=None,
            height=dp(30),
            color=get_color_from_hex('#a6adc8')
        )
        layout.add_widget(self.search_status)
        
        # Результаты
        scroll = ScrollView(size_hint=(1, 1))
        self.results_list = GridLayout(cols=1, spacing=dp(5), size_hint_y=None)
        self.results_list.bind(minimum_height=self.results_list.setter('height'))
        scroll.add_widget(self.results_list)
        layout.add_widget(scroll)
        
        self.screen_container.add_widget(layout)
    
    def on_search(self, button):
        """Поиск треков."""
        query = self.search_input.text.strip()
        if not query:
            self.show_popup("Ошибка", "Введите поисковый запрос")
            return
        
        source_idx = MusicSearcher.SOURCES.index(self.source_spinner.text)
        self.search_status.text = f"⏳ Ищу «{query}»..."
        
        # TODO: Реализовать асинхронный поиск
        results, error = self.searcher.search(query, source_idx)
        
        self.results_list.clear_widgets()
        
        if error:
            self.search_status.text = f"❌ Ошибка: {error[:80]}"
            return
        
        if not results:
            self.search_status.text = "Ничего не найдено 😕"
            return
        
        self.search_status.text = f"✅ Найдено: {len(results)}"
        
        for item in results:
            result_btn = Button(
                text=f"{item['title']}\n{item.get('uploader', '')} · {item.get('duration', '')}",
                size_hint_y=None,
                height=dp(70),
                background_color=get_color_from_hex('#313244'),
                color=get_color_from_hex('#cdd6f4'),
                on_press=lambda x, i=item: self.on_result_click(i)
            )
            self.results_list.add_widget(result_btn)
    
    def on_result_click(self, item):
        """Клик по результату поиска."""
        self.show_popup(
            "Треки",
            f"{item['title']}\n\n"
            f"Источник: {item.get('uploader', '')}\n"
            f"Длительность: {item.get('duration', '')}\n\n"
            f"Предпрослушивание и скачивание в разработке"
        )
    
    def build_library_screen(self):
        """Экран библиотеки."""
        layout = BoxLayout(orientation='vertical', spacing=dp(10))
        
        header = Label(
            text="📚 Моя библиотека",
            font_size=dp(20),
            size_hint_y=None,
            height=dp(40),
            color=get_color_from_hex('#cdd6f4')
        )
        layout.add_widget(header)
        
        # Поиск
        search_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        
        self.lib_search_input = TextInput(
            hint_text="Поиск треков...",
            multiline=False,
            size_hint_x=0.8,
            background_color=get_color_from_hex('#313244'),
            foreground_color=get_color_from_hex('#cdd6f4')
        )
        self.lib_search_input.bind(text=self.on_library_search)
        search_layout.add_widget(self.lib_search_input)
        
        btn_add = Button(
            text="➕",
            size_hint_x=0.2,
            background_color=get_color_from_hex('#89b4fa'),
            on_press=self.on_add_to_library
        )
        search_layout.add_widget(btn_add)
        layout.add_widget(search_layout)
        
        # Список
        scroll = ScrollView(size_hint=(1, 1))
        self.library_list = GridLayout(cols=1, spacing=dp(5), size_hint_y=None)
        self.library_list.bind(minimum_height=self.library_list.setter('height'))
        scroll.add_widget(self.library_list)
        layout.add_widget(scroll)
        
        self.refresh_library_view()
        self.screen_container.add_widget(layout)
    
    def refresh_library_view(self, query=""):
        """Обновление списка библиотеки."""
        self.library_list.clear_widgets()
        rows = self.library_manager.filtered(query)
        
        for path, info in rows:
            btn = Button(
                text=f"{os.path.basename(path)} ({info.get('plays', 0)} просл.)",
                size_hint_y=None,
                height=dp(50),
                background_color=get_color_from_hex('#313244'),
                color=get_color_from_hex('#cdd6f4'),
                on_press=lambda x, p=path: self.play_track(p)
            )
            self.library_list.add_widget(btn)
    
    def on_library_search(self, instance, value):
        """Поиск в библиотеке."""
        self.refresh_library_view(value.lower())
    
    def on_add_to_library(self, button):
        """Добавление в библиотеку."""
        self.show_popup(
            "Инфо",
            "Выбор файлов на Android требует реализации через Android Storage Access Framework.\n\n"
            "В разработке"
        )
    
    def build_settings_screen(self):
        """Экран настроек."""
        layout = BoxLayout(orientation='vertical', spacing=dp(10))
        
        header = Label(
            text="⚙️ Настройки",
            font_size=dp(20),
            size_hint_y=None,
            height=dp(40),
            color=get_color_from_hex('#cdd6f4')
        )
        layout.add_widget(header)
        
        # Прокси
        proxy_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(10))
        proxy_layout.add_widget(Label(text="Прокси:", size_hint_x=0.3, color=get_color_from_hex('#cdd6f4')))
        
        self.proxy_input = TextInput(
            text=self.settings_manager.get("proxy_url", ""),
            hint_text="socks5://ip:port (пусто = напрямую)",
            multiline=False,
            size_hint_x=0.7,
            background_color=get_color_from_hex('#313244'),
            foreground_color=get_color_from_hex('#cdd6f4')
        )
        self.proxy_input.bind(on_text_validate=self.on_proxy_changed)
        proxy_layout.add_widget(self.proxy_input)
        layout.add_widget(proxy_layout)
        
        # Информация о профиле
        profile_info = Label(
            text=f"👤 Пользователь: {self.profile_manager.get('username', 'User')}\n"
                 f"🎵 Прослушиваний: {self.profile_manager.get('total_plays', 0)}\n"
                 f"⏱️ Время: {self.profile_manager.get('listening_time', 0) // 60} мин",
            font_size=dp(14),
            size_hint_y=None,
            height=dp(100),
            color=get_color_from_hex('#a6adc8'),
            halign='left'
        )
        layout.add_widget(profile_info)
        
        # Кнопка сброса
        btn_reset = Button(
            text="🔄 Сбросить статистику",
            size_hint_y=None,
            height=dp(50),
            background_color=get_color_from_hex('#f38ba8'),
            on_press=self.on_reset_stats
        )
        layout.add_widget(btn_reset)
        
        layout.add_widget(Label(text=""))  # Spacer
        
        self.screen_container.add_widget(layout)
    
    def on_proxy_changed(self, instance):
        """Изменение прокси."""
        self.settings_manager.set("proxy_url", instance.text.strip())
        self.searcher.proxy_url = instance.text.strip()
        self.extractor.proxy_url = instance.text.strip()
        self.downloader.proxy_url = instance.text.strip()
        self.show_popup("Сохранено", "Настройки прокси обновлены")
    
    def on_reset_stats(self, button):
        """Сброс статистики."""
        self.profile_manager.reset_stats()
        self.library_manager.reset_stats()
        self.show_popup("Готово", "Статистика сброшена")
        if self.current_screen == 'settings':
            self.show_screen('settings')
    
    def show_popup(self, title, message):
        """Показ всплывающего окна."""
        content = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        content.add_widget(Label(text=message, color=get_color_from_hex('#cdd6f4')))
        
        btn_close = Button(
            text="Закрыть",
            size_hint_y=None,
            height=dp(40),
            background_color=get_color_from_hex('#89b4fa')
        )
        content.add_widget(btn_close)
        
        popup = Popup(
            title=title,
            content=content,
            size_hint=(0.8, 0.4),
            background_color=get_color_from_hex('#313244'),
            title_color=get_color_from_hex('#cdd6f4')
        )
        
        btn_close.bind(on_press=popup.dismiss)
        popup.open()


if __name__ == '__main__':
    PlasticPlayerAndroid().run()