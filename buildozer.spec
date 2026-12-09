[app]
title = KoraStudio
package.name = korastudio
package.domain = dev.omnimath
source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,kv,atlas,ttf,json
source.include_patterns = assets/*
source.exclude_exts = spec,md,yml,txt
source.exclude_dirs = tests,bin,.buildozer,.github,__pycache__

version = 1.0.0
requirements = python3,pillow,fpdf2,kivy,plyer@https://github.com/kivy/plyer/archive/master.zip,pillow,android,pyjnius,requests,urllib3,certifi,idna,chardet

icon.filename = assets/logo.png
presplash.filename = assets/logo.png

orientation = portrait
fullscreen = 0

android.permissions = READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_IMAGES,READ_MEDIA_VIDEO,READ_MEDIA_AUDIO

android.api = 34
android.minapi = 24
android.archs = arm64-v8a
android.ndk = 25b
android.ndk_api = 24
android.sdk = 34
android.build_tools_version = 34.0.0
android.accept_sdk_license = True


android.release_artifact = apk
android.sign = True
android.debug = False
android.filename = Korastudio-arm64-v8a.apk

android.use_androidx = True
android.enable_androidx = True
android.gradle_dependencies = androidx.core:core:1.12.0,androidx.work:work-runtime:2.9.0,com.google.mlkit:text-recognition:16.0.1,com.google.android.gms:play-services-tasks:18.2.0
# (str) Code Java ajouté à l'application : notifications en arrière-plan (WorkManager), voir java/org/fazad/rappels/
android.add_src = java

# CORRIGÉ: accolade fermée
#android.add_gradle_configuration = configurations.all { resolutionStrategy { force 'androidx.core:core:1.12.0' } }

android.p4a_branch = master

[buildozer]
log_level = 2
warn_on_root = 0
