[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath
source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.include_patterns = assets/*
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__,libs,scripts,ffmpeg_build,site_omnimath

# Gardez ce numéro identique à OMNIMATH_META["version"] (parametres_omnimath.py) et à version.json
version = 1.13.45
# VERSIONS FIGÉES (identiques au build 80 qui a réussi). Ne les changer qu'un par un, en testant.
# Recettes p4a (python3 3.14.2, kivy 2.3.1, pyjnius 1.7.0, Pillow 11.3.0, SDL2 2.30.11...) : figées par android.p4a_branch plus bas.
# Paquets pip purs : versions exactes (p4a les installe avec --no-deps, donc on liste aussi les dépendances).
# plyer 2.1.0 (version publiée) remplace l'archive "master" qui changeait à chaque build.
requirements = python3,kivy,pillow,android,pyjnius,plyer==2.1.0,fpdf2==2.9.0,fonttools==4.69.1,defusedxml==0.7.1,segno==1.6.6,requests==2.34.2,urllib3==2.8.1,certifi==2026.11.20,idna==3.22,chardet==7.7.0,six==1.17.0,filetype==1.2.0

icon.filename = assets/logo.png
presplash.filename = assets/presplash.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO,MANAGE_EXTERNAL_STORAGE,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK,POST_NOTIFICATIONS,INTERNET

android.api = 34

# Lecteur de musique en arrière-plan (service Python) + lecteur vidéo plein écran (activité Java)
services = lecteur:service_lecteur.py:foregroundServiceType=mediaPlayback
android.add_src = src
android.add_activities = org.korastudio.VideoActivity
android.minapi = 24
android.archs = arm64-v8a
android.ndk = 25b
android.ndk_api = 24
android.build_tools_version = 34.0.0
android.accept_sdk_license = True

android.release_artifact = apk
android.debug = False
android.filename = Korastudio-arm64-v8a.apk

android.use_androidx = True
android.enable_androidx = True

# ML Kit (lecture du texte hors ligne). vision-common est listé explicitement : c'est lui qui contient InputImage.
# kotlin-stdlib-jdk7 et jdk8 en 1.8.22 sont ajoutés explicitement pour remplacer les versions 1.6.0
# tirées transitivement par ML Kit / AndroidX (évite les "Duplicate class kotlin.*.jdk8.*").
android.gradle_dependencies = androidx.core:core:1.12.0,com.google.mlkit:text-recognition:16.0.1,com.google.android.gms:play-services-mlkit-text-recognition-common:19.0.0,com.google.mlkit:vision-common:17.3.0,com.google.android.gms:play-services-tasks:18.2.0,org.jetbrains.kotlin:kotlin-stdlib:1.8.22,org.jetbrains.kotlin:kotlin-stdlib-jdk7:1.8.22,org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.8.22

# FFmpeg compilé par GitHub Actions (scripts/build_ffmpeg_android.sh) : livré sous le nom libffmpeg.so
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

# Étiquette (tag) de python-for-android : jamais « master », qui change sans prévenir.
# v2026.05.09 = Python 3.14.2, Kivy 2.3.1, pyjnius 1.7.0, NDK 25 obligatoire.
android.p4a_branch = v2026.05.09

[buildozer]
log_level = 2
warn_on_root = 0