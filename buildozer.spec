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
# segno = QR code ; fonttools + defusedxml = dépendances de fpdf2 (p4a n'installe pas toujours les dépendances)
requirements = python3,pillow,fpdf2,fonttools,defusedxml,segno,kivy,plyer@https://github.com/kivy/plyer/archive/master.zip,android,pyjnius,requests,urllib3,certifi,idna,chardet

icon.filename = assets/logo.png
presplash.filename = assets/presplash.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO,INTERNET

android.api = 34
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
# (WorkManager et le dossier java/ de l'autre application ont été retirés : KoraStudio ne les utilise pas.)
android.gradle_dependencies = androidx.core:core:1.12.0,com.google.mlkit:text-recognition:16.0.1,com.google.mlkit:vision-common:17.3.0,com.google.android.gms:play-services-tasks:18.2.0,org.jetbrains.kotlin:kotlin-bom:1.8.22

# Force toutes les bibliothèques Kotlin (stdlib, jdk7, jdk8) à la version 1.8.22.
# Cela élimine les erreurs "Duplicate class kotlin.text.jdk8.*" causées par une ancienne
# version transitive de kotlin-stdlib-jdk8 (1.6.0) tirée par ML Kit / Play Services.
android.extra_gradle = configurations.all { resolutionStrategy.force 'org.jetbrains.kotlin:kotlin-stdlib:1.8.22', 'org.jetbrains.kotlin:kotlin-stdlib-jdk7:1.8.22', 'org.jetbrains.kotlin:kotlin-stdlib-jdk8:1.8.22' }

# FFmpeg compilé par GitHub Actions (scripts/build_ffmpeg_android.sh) : livré sous le nom libffmpeg.so
android.add_libs_arm64_v8a = libs/arm64-v8a/*.so

android.p4a_branch = master

[buildozer]
log_level = 2
warn_on_root = 0