[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath

source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__

version = 1.0.0
requirements = python3,kivy==2.3.0,pillow,fpdf2

icon.filename = %(source.dir)s/assets/logo.png
presplash.filename = %(source.dir)s/assets/logo.png

orientation = portrait
fullscreen = 0
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

android.api = 34
android.minapi = 24
android.ndk = 25b
android.ndk_api = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
android.allow_backup = True

# On force la version stable des build-tools
android.build_tools_version = 34.0.0 
# On garde le saut de mise à jour pour éviter les versions instables
android.skip_update = True

# On épingle une version stable de p4a pour éviter les surprises
p4a.branch = v2024.01.21

android.release_artifact = apk
android.debug_artifact = apk

log_level = 2
warn_on_root = 0

[buildozer]
log_level = 2
warn_on_root = 0