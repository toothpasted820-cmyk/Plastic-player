[app]

# Название приложения
title = Plastic Player

# Package name
package.name = plasticplayer

# Package domain
package.domain = org.plasticplayer

# Source code
source.dir = .

# Source include
source.include_exts = py,png,jpg,kv,atlas,txt,json

# Version
version = 0.1

# Requirements
requirements = python3,kivy,pygments,docutils,certifi,chardet,idna,requests,urllib3,yt-dlp,pysocks

# Orientation
orientation = portrait

# Fullscreen
fullscreen = 0

# Android permissions
android.permissions = INTERNET,ACCESS_NETWORK_STATE,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE

# Android API
android.api = 33
android.minapi = 21
android.ndk = 25b

# Android entry point
android.entrypoint = org.renpy.android.PythonActivity

# Presplash
presplash.color = #1e1e2e

# Icon
# icon.filename = %(source.dir)s/data/icon.png

# Logging
log_level = 2

[buildozer]

# Log level
log_level = 2

# Warnings
warn_on_root = 1