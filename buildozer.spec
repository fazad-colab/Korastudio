[app]

# (str) Titre de l'application
title = KoraStudio

# (str) Nom du package
package.name = korastudio

# (str) Domaine du package (inverse, lie a Omnimath.dev)
package.domain = dev.omnimath

# (str) Repertoire contenant main.py
source.dir = .

# (list) Extensions de fichiers a inclure dans l'APK
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json

# (list) Fichiers ou dossiers a exclure du build
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__

# (str) Version de l'application (alignee sur OMNIMATH_META)
version = 1.0.0

# (list) Dependances Python requises
# Note : fpdf2 est requis pour l'onglet Notes PDF ; Pillow pour le moteur image
requirements = python3,kivy==2.3.0,pillow,fpdf2

# (str) Icone et ecran de demarrage (places dans le dossier racine)
icon.filename = %(source.dir)s/logo.png
presplash.filename = %(source.dir)s/logo.png

# (str) Orientation de l'ecran (portrait, landscape ou all)
orientation = portrait

# (bool) Mode plein ecran (0 = afficher la barre de statut Android)
fullscreen = 0

# (list) Permissions Android requises par KoraStudio
android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

# (int) API Android cible (Android 14 / API 34 requis par Google Play)
android.api = 34

# (int) API Android minimale (Android 7.0+)
android.minapi = 24

# (str) Version du NDK Android
android.ndk = 25b

# (int) Forcer le NDK à utiliser l'API 24 pour éviter les erreurs preadv/pwritev
android.ndk_api = 24

# (str) Versions SDK et Build-Tools fixes
android.sdk_tools_version = 11076708
android.build_tools_version = 34.0.0
android.add_build_tools = 34.0.0

# (bool) Accepter automatiquement les licences du SDK Android
android.accept_sdk_license = True

# (list) Architectures cibles (arm64-v8a uniquement pour un APK leger et moderne)
android.archs = arm64-v8a

# (bool) Autoriser la sauvegarde automatique Android
android.allow_backup = True

# (str) Branche python-for-android
p4a.branch = master

# (str) Format de sortie : uniquement APK (suppression du AAB)
android.release_artifact = apk
android.debug_artifact = apk

# (str) Niveau de log Buildozer (2 = detaille pour deboguer sur GitHub Actions)
log_level = 2

# (int) Afficher un avertissement si execute en root (0 = non)
warn_on_root = 0

[buildozer]

# (int) Niveau de log global
log_level = 2
warn_on_root = 0
