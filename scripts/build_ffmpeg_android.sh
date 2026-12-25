#!/usr/bin/env bash
# Compile FFmpeg (licence LGPL, sans composant GPL) pour Android arm64-v8a et le dépose dans
# libs/arm64-v8a/libffmpeg.so (Android n'exécute que les fichiers du dossier des bibliothèques natives).
# Usage : scripts/build_ffmpeg_android.sh <dossier_NDK>
set -euo pipefail
NDK="${1:?dossier du NDK requis}"
FFMPEG_VERSION="${FFMPEG_VERSION:-7.1.1}"
LAME_VERSION="3.100"
API=24
HOST_TAG="linux-x86_64"
TC="$NDK/toolchains/llvm/prebuilt/$HOST_TAG"
CC="$TC/bin/aarch64-linux-android${API}-clang"
WORK="$(pwd)/ffmpeg_build"; PREFIX="$WORK/prefix"; OUT="$(pwd)/libs/arm64-v8a"
mkdir -p "$WORK" "$PREFIX" "$OUT"; cd "$WORK"
export PATH="$TC/bin:$PATH"
LAME_OPT=""

echo "== LAME (MP3) =="
if curl -fsSL --retry 5 --retry-delay 3 -o lame.tgz \
     "https://downloads.sourceforge.net/project/lame/lame/${LAME_VERSION}/lame-${LAME_VERSION}.tar.gz"; then
  tar xzf lame.tgz && cd "lame-${LAME_VERSION}"
  if ./configure --host=aarch64-linux-android --prefix="$PREFIX" --disable-shared --enable-static \
       --disable-frontend --disable-decoder CC="$CC" AR="$TC/bin/llvm-ar" RANLIB="$TC/bin/llvm-ranlib" \
       CFLAGS="-O2 -fPIC" >/dev/null && make -j"$(nproc)" >/dev/null && make install >/dev/null; then
    LAME_OPT="--enable-libmp3lame"; echo "LAME : OK"
  else echo "LAME : échec de compilation, MP3 désactivé"; fi
  cd "$WORK"
else echo "LAME : téléchargement impossible, MP3 désactivé"; fi

echo "== FFmpeg ${FFMPEG_VERSION} =="
curl -fsSL --retry 5 -o ffmpeg.tgz "https://github.com/FFmpeg/FFmpeg/archive/refs/tags/n${FFMPEG_VERSION}.tar.gz"
tar xzf ffmpeg.tgz && cd "FFmpeg-n${FFMPEG_VERSION}"
./configure \
  --prefix="$WORK/out" --enable-cross-compile --target-os=android --arch=aarch64 --cpu=armv8-a \
  --cc="$CC" --cxx="$TC/bin/aarch64-linux-android${API}-clang++" --ar="$TC/bin/llvm-ar" \
  --nm="$TC/bin/llvm-nm" --ranlib="$TC/bin/llvm-ranlib" --strip="$TC/bin/llvm-strip" \
  --sysroot="$TC/sysroot" --enable-pic --disable-shared --enable-static \
  --disable-doc --disable-debug --disable-ffplay --disable-ffprobe --disable-network \
  --disable-autodetect --enable-small --enable-version3 $LAME_OPT \
  --extra-cflags="-I$PREFIX/include -O2" \
  --extra-ldflags="-L$PREFIX/lib -Wl,-z,max-page-size=16384" \
  || { tail -40 ffbuild/config.log; exit 1; }
make -j"$(nproc)" >/dev/null
"$TC/bin/llvm-strip" ffmpeg

# Contrôle (informatif, ne bloque pas) : bibliothèques exigées et symboles introuvables sur Android.
# Un symbole listé ici provoque « CANNOT LINK EXECUTABLE ... cannot locate symbol » sur le téléphone.
echo "== Contrôle du binaire =="
"$TC/bin/llvm-readelf" -d ffmpeg | grep -E "NEEDED|SONAME" || true
LIBDIR="$TC/sysroot/usr/lib/aarch64-linux-android/$API"
"$TC/bin/llvm-nm" -D --undefined-only ffmpeg | awk '$1=="U"{print $2}' | sed 's/@.*//' | sort -u > undef.txt || true
: > dispo.txt
for l in libc.so libm.so libdl.so liblog.so; do
  [ -f "$LIBDIR/$l" ] && "$TC/bin/llvm-nm" -D --defined-only "$LIBDIR/$l" | awk '{print $NF}' | sed 's/@.*//' >> dispo.txt || true
done
sort -u dispo.txt -o dispo.txt
MANQUE="$(comm -23 undef.txt dispo.txt || true)"
if [ -n "$MANQUE" ]; then
  echo "::warning::FFmpeg : symboles introuvables sur Android : $(echo "$MANQUE" | head -20 | tr '\n' ' ')"
else
  echo "Symboles : OK"
fi

cp ffmpeg "$OUT/libffmpeg.so"
ls -la "$OUT/libffmpeg.so"
file "$OUT/libffmpeg.so" || true
