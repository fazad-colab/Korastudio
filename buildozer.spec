[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath
source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,assets,.github,__pycache__
version = 1.0.0
requirements = python3,kivy==2.3.0,pillow,fpdf2
icon.filename = %(source.dir)s/logo.png
presplash.filename = %(source.dir)s/logo.png
orientation = portrait
fullscreen = 0
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO
android.api = 34
android.minapi = 24
android.ndk = 28c
android.arch = arm64-v8a
android.allow_backup = True
p4a.branch = master
android.release_artifact = apk
android.debug_artifact = apk
log_level = 2
warn_on_root = 0
[buildozer]
log_level = 2
warn_on_root = 0
