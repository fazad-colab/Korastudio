name: construire

on:
  push:
    branches: [ principal, main, master ]
  pull_request:
    branches: [ principal, main, master ]
  workflow_dispatch:

jobs:
  build:
    name: Compilation de l'APK avec Buildozer
    runs-on: ubuntu-22.04
    timeout-minutes: 120

    steps:
      - name: Récupération du code source
        uses: actions/checkout@v4

      - name: Configuration de Java 17
        uses: actions/setup-java@v5
        with:
          distribution: 'temurin'
          java-version: '17'

      - name: Configuration de Python 3.10
        uses: actions/setup-python@v5
        with:
          python-version: '3.10'

      - name: Installation des dépendances système
        run: |
          sudo apt-get update
          sudo apt-get install -y \
            build-essential git zip unzip wget \
            autoconf libtool pkg-config zlib1g-dev \
            libncurses5-dev libncursesw5-dev libtinfo6 \
            cmake libffi-dev libssl-dev automake gettext

      - name: Installation de Buildozer et Cython
        run: |
          pip install --upgrade pip
          pip install buildozer cython==0.29.33

      - name: Cache Buildozer
        uses: actions/cache@v4
        with:
          path: |
            ~/.buildozer
            .buildozer
          key: buildozer-korastudio-arm64-v4-${{ runner.os }}-${{ hashFiles('buildozer.spec') }}
          restore-keys: |
            buildozer-korastudio-arm64-v4-${{ runner.os }}-

      - name: Préparation du SDK Android (cmdline-tools & build-tools 34.0.0)
        run: |
          SDK_DIR="$HOME/.buildozer/android/platform/android-sdk"
          mkdir -p "$SDK_DIR/cmdline-tools"
          if [ ! -x "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" ]; then
            wget -q https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip -O /tmp/cmdtools.zip
            unzip -qo /tmp/cmdtools.zip -d /tmp/cmdtools
            rm -rf "$SDK_DIR/cmdline-tools/latest"
            mv /tmp/cmdtools/cmdline-tools "$SDK_DIR/cmdline-tools/latest"
          fi
          # Création du lien symbolique pour que Buildozer trouve sdkmanager dans tools/bin
          if [ ! -e "$SDK_DIR/tools" ]; then
            ln -s "$SDK_DIR/cmdline-tools/latest" "$SDK_DIR/tools"
          fi
          yes | "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$SDK_DIR" --licenses > /dev/null || true
          yes | "$SDK_DIR/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$SDK_DIR" "platform-tools" "platforms;android-34" "build-tools;34.0.0"

      - name: Compilation de l'APK avec Buildozer
        run: buildozer -v android debug

      - name: Téléversement de l'APK dans les artefacts
        uses: actions/upload-artifact@v4
        with:
          name: KoraStudio-v2.0.0-arm64-v8a-APK
          path: bin/*.apk
          retention-days: 30
