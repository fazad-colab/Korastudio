[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath
source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.include_patterns = assets/*
source.exclude_exts = spec,md,yml
# katex / node_modules / docs : fichiers du site web, inutiles dans l'APK
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__,katex,node_modules,docs,java

version = 1.13.45

# p4a installe les paquets Python purs SANS leurs dépendances : defusedxml et fonttools
# (exigés par fpdf2) doivent donc être listés ici.
# requests/urllib3/certifi/idna/chardet retirés : l'application est 100 % hors ligne.
requirements = python3,kivy==2.3.0,pillow,fpdf2,defusedxml,fonttools,plyer,pyjnius,android

icon.filename = assets/logo.png
presplash.filename = assets/logo.png

orientation = portrait
fullscreen = 0

# Aucune permission de stockage "dangereuse" requise pour le partage : les fichiers passent par MediaStore.
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.ndk = 25b
android.ndk_api = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = True

android.release_artifact = apk

android.enable_androidx = True
# Lecture du texte hors ligne (ML Kit, modèle embarqué). WorkManager et le dossier java/ de
# l'autre application (rappels) ont été retirés : KoraStudio n'en a pas besoin et ils cassaient la compilation.
android.gradle_dependencies = com.google.mlkit:text-recognition:16.0.0

# Version stable et connue de python-for-android (l'ancienne clé android.p4a_branch n'existe pas :
# elle était ignorée et la branche instable "master" était utilisée).
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 0
