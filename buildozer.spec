[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath

# Inclut tout le dossier courant, y compris votre dossier 'assets'
source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__

version = 1.0.0

# Vos dépendances
requirements = python3,kivy==2.3.0,pillow,fpdf2

# On pointe vers le dossier assets (assurez-vous que logo.png y est)
icon.filename = %(source.dir)s/assets/logo.png
presplash.filename = %(source.dir)s/assets/logo.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

# Configuration Android stricte pour éviter les erreurs de compilation
android.api = 34
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

p4a.branch = master

# On ne génère que l'APK
android.release_artifact = apk
android.debug_artifact = apk

log_level = 2
warn_on_root = 0

[buildozer]
log_level = 2
warn_on_root = 0
