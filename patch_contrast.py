#!/usr/bin/env python3
"""Добавляет настройку прозрачности панелей и повышает контрастность текста"""

with open('main.py', 'r', encoding='utf-8') as f:
    code = f.read()

# 1. Добавляем поле прозрачности в __init__
code = code.replace(
    'self.bg_image = None',
    'self.bg_image = None\n        self.panel_opacity = 0.85  # Прозрачность панелей (0.0 - 1.0)'
)

# 2. Загружаем/сохраняем прозрачность
code = code.replace(
    'self.bg_image = settings.get("bg_image", None)',
    'self.bg_image = settings.get("bg_image", None)\n                    self.panel_opacity = settings.get("panel_opacity", 0.85)'
)

code = code.replace(
    '"bg_image": self.bg_image',
    '"bg_image": self.bg_image,\n                "panel_opacity": self.panel_opacity'
)

# 3. Передаём прозрачность в генератор CSS
code = code.replace(
    'def generate_theme_css(base_color, theme_type="dark"):',
    'def generate_theme_css(base_color, theme_type="dark", panel_opacity=0.85):'
)

# 4. Обновляем вызов генератора
code = code.replace(
    'css_string = generate_theme_css(self.accent_color, self.current_theme)',
    'css_string = generate_theme_css(self.accent_color, self.current_theme, self.panel_opacity)'
)

# 5. Меняем CSS внутри функции generate_theme_css
# Neon
code = code.replace(
    'background-color: rgba(18, 18, 20, 0.85);',
    'background-color: rgba(18, 18, 20, {panel_opacity});'
)
code = code.replace(
    'background-color: rgba(18, 18, 20, 0.8);',
    'background-color: rgba(18, 18, 20, {panel_opacity});'
)

# Dark
code = code.replace(
    'background-color: rgba(30, 30, 46, 0.95);',
    'background-color: rgba(30, 30, 46, {panel_opacity});'
)
code = code.replace(
    'background-color: rgba(30, 30, 46, 0.9);',
    'background-color: rgba(30, 30, 46, {panel_opacity});'
)

# Retro
code = code.replace(
    'background-color: rgba(244, 236, 216, 0.95);',
    'background-color: rgba(244, 236, 216, {panel_opacity});'
)
code = code.replace(
    'background-color: rgba(244, 236, 216, 0.9);',
    'background-color: rgba(244, 236, 216, {panel_opacity});'
)

# 6. Добавляем ползунок в интерфейс настроек
slider_code = '''
        # Ползунок прозрачности панелей
        opacity_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        opacity_box.append(Gtk.Label(label="🌫️ Прозрачность панелей:"))
        self.opacity_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 1.0, 0.05)
        self.opacity_scale.set_value(self.panel_opacity)
        self.opacity_scale.set_hexpand(True)
        self.opacity_scale.connect("value-changed", self.on_opacity_changed)
        opacity_box.append(self.opacity_scale)
        settings_box.append(opacity_box)
'''

# Вставляем перед кнопкой сброса фона
code = code.replace(
    '        # Кнопка сброса фона\n        reset_bg_btn = Gtk.Button(label="🗑️ Убрать фон")',
    slider_code + '\n        # Кнопка сброса фона\n        reset_bg_btn = Gtk.Button(label="🗑️ Убрать фон")'
)

# 7. Метод обработки изменения прозрачности
handler_code = '''
    def on_opacity_changed(self, scale):
        self.panel_opacity = scale.get_value()
        self.apply_dynamic_theme()
        self.save_settings()

'''
code = code.replace(
    '    def on_reset_bg(self, button):',
    handler_code + '    def on_reset_bg(self, button):'
)

# 8. Исправляем цвет текста для лучшей читаемости (делаем его ярче в neon/dark)
# В neon теме text = light_hex, но если фон светлый, может быть плохо. 
# Добавим тень для текста в списке треков для контраста
code = code.replace(
    'label {{ text-shadow: none; color: {text}; }}',
    'label {{ text-shadow: 0 1px 2px rgba(0,0,0,0.8); color: {text}; }}'
)
code = code.replace(
    'label {{ color: {text}; }}',
    'label {{ text-shadow: 0 1px 2px rgba(0,0,0,0.8); color: {text}; }}'
)

with open('main.py', 'w', encoding='utf-8') as f:
    f.write(code)

print("✅ Патч применён! Теперь в настройках есть ползунок прозрачности.")