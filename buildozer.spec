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

icon.filename = %(source.dir)s/logo.png
presplash.filename = %(source.dir)s/logo.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

# ✅ CORRECTION 1 : Passer l'API minimale à 24 (Android 7.0) pour supporter preadv/pwritev
android.minapi = 24

# ✅ CORRECTION 2 : Forcer le NDK à utiliser l'API 24
android.ndk_api = 24

# ✅ CORRECTION 3 : Demander au compilateur de ne pas bloquer sur les déclarations implicites
android.extra_cflags = -Wno-error=implicit-function-declaration

android.api = 34
android.ndk = 25b
android.sdk_tools_version = 11076708
android.build_tools_version = 34.0.0
android.add_build_tools = 34.0.0
android.accept_sdk_license = True
android.archs = arm64-v8a
android.allow_backup = True

p4a.branch = master

android.release_artifact = aab
android.debug_artifact = apk

log_level = 2
warn_on_root = 0

[buildozer]
log_level = 2
warn_on_root = 0
