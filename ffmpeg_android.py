"""FFmpeg embarqué dans l'APK (compilé par GitHub Actions, voir .github/workflows/build_apk.yml).

Le programme est livré sous le nom « libffmpeg.so » dans le dossier des bibliothèques natives de
l'application : c'est le seul endroit d'où Android 10+ autorise à lancer un exécutable.
Hors téléphone (ordinateur, Pydroid), on utilise l'ffmpeg du système s'il existe.

Encodeurs disponibles (build LGPL, sans GPL) :
  audio  : MP3 (LAME), AAC/M4A, FLAC, WAV/PCM, OGG (Vorbis natif)
  vidéo  : MP4, MOV, MKV, AVI, TS, FLV, 3GP en MPEG-4 ; WEBM indisponible (VP8/VP9 demandent libvpx).
"""
import os
import shutil
import subprocess

_CACHE = {}


def _dossier_natif():
    """Dossier des bibliothèques natives de l'application (Android) ou None."""
    if "natif" in _CACHE:
        return _CACHE["natif"]
    d = None
    try:
        from jnius import autoclass  # type: ignore
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        d = str(act.getApplicationInfo().nativeLibraryDir)
    except Exception:
        d = None
    _CACHE["natif"] = d
    return d


def env_propre():
    """Environnement pour lancer FFmpeg : sans les variables du chargeur de bibliothèques de Python.

    Python-for-Android définit LD_LIBRARY_PATH / LD_PRELOAD pour l'application. Un programme natif lancé
    depuis Python les hérite et peut alors charger les mauvaises bibliothèques (« CANNOT LINK EXECUTABLE »).
    """
    env = dict(os.environ)
    for cle in ("LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PYTHONPATH"):
        env.pop(cle, None)
    return env


def _sonde(chemin):
    """Lance « ffmpeg -version » une fois. Retourne (ok, message). Résultat gardé en mémoire."""
    cle = ("sonde", chemin)
    if cle not in _CACHE:
        try:
            r = subprocess.run([chemin, "-hide_banner", "-version"], capture_output=True, text=True,
                               timeout=20, env=env_propre())
            sortie = ((r.stdout or "") + (r.stderr or "")).strip()
            ok = r.returncode == 0 and "ffmpeg version" in sortie.lower()
            _CACHE[cle] = (ok, "" if ok else sortie[:600])
        except Exception as e:
            _CACHE[cle] = (False, str(e)[:600])
    return _CACHE[cle]


def diagnostic():
    """Raison pour laquelle le FFmpeg embarqué ne démarre pas (texte complet), ou ''."""
    d = _dossier_natif()
    if not d:
        return ""
    p = os.path.join(d, "libffmpeg.so")
    if not os.path.isfile(p):
        return ""
    ok, msg = _sonde(p)
    return "" if ok else msg


def trouver(nom="ffmpeg"):
    """Chemin du programme (ffmpeg embarqué qui démarre vraiment, sinon celui du système), ou None."""
    d = _dossier_natif()
    if d:
        p = os.path.join(d, f"lib{nom}.so")
        if os.path.isfile(p):
            if nom != "ffmpeg" or _sonde(p)[0]:  # un FFmpeg qui ne démarre pas ne doit pas être proposé
                return p
    return shutil.which(nom)


def embarque():
    """Vrai si le FFmpeg de l'APK est présent ET démarre."""
    d = _dossier_natif()
    if not (d and os.path.isfile(os.path.join(d, "libffmpeg.so"))):
        return False
    return _sonde(os.path.join(d, "libffmpeg.so"))[0]


def _sortie(args, timeout=20):
    ff = trouver("ffmpeg")
    if not ff:
        return ""
    try:
        r = subprocess.run([ff, "-hide_banner"] + args, capture_output=True, text=True, timeout=timeout,
                           env=env_propre())
        return (r.stdout or "") + (r.stderr or "")
    except Exception:
        return ""


def version():
    """Première ligne de « ffmpeg -version », ou '' si indisponible."""
    if "version" not in _CACHE:
        txt = _sortie(["-version"])
        _CACHE["version"] = txt.splitlines()[0].strip() if txt else ""
    return _CACHE["version"]


def encodeurs():
    """Ensemble des noms d'encodeurs disponibles."""
    if "encodeurs" not in _CACHE:
        noms = set()
        for lg in _sortie(["-encoders"]).splitlines():
            parts = lg.split()
            if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
                noms.add(parts[1])
        _CACHE["encodeurs"] = noms
    return _CACHE["encodeurs"]


def options_sortie(mode_media, fmt):
    """Options FFmpeg adaptées au format voulu. Retourne (liste_options, message_erreur_ou_None)."""
    fmt = str(fmt).lower().lstrip(".")
    enc = encodeurs()
    audio = {
        "mp3": ["-c:a", "libmp3lame", "-q:a", "3"],
        "aac": ["-c:a", "aac", "-b:a", "128k"],
        "m4a": ["-c:a", "aac", "-b:a", "128k"],
        "ogg": ["-c:a", "vorbis", "-strict", "-2", "-ac", "2"],
        "flac": ["-c:a", "flac"],
        "wav": ["-c:a", "pcm_s16le"],
        "raw": ["-f", "s16le", "-c:a", "pcm_s16le"],
        "pcm": ["-f", "s16le", "-c:a", "pcm_s16le"],
    }
    video = {
        "mp4": ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "mov": ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "mkv": ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "avi": ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "ts": ["-c:v", "mpeg2video", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "flv": ["-c:v", "flv", "-q:v", "4", "-c:a", "aac", "-b:a", "128k"],
        "3gp": ["-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-b:a", "96k"],
    }
    if mode_media in ("VIDEO_TO_AUDIO", "AUDIO_TO_AUDIO"):
        if fmt not in audio:
            return [], f"Format audio {fmt.upper()} non pris en charge."
        opts = audio[fmt]
    else:
        if fmt == "webm":
            return [], ("WEBM demande l'encodeur VP9, absent de ce FFmpeg (licence). "
                        "Choisissez MP4, MKV, MOV, AVI, TS ou FLV.")
        if fmt in audio and fmt not in video:  # vidéo vers un format audio : on garde l'audio seulement
            opts = ["-vn"] + audio[fmt]
        elif fmt not in video:
            return [], f"Format vidéo {fmt.upper()} non pris en charge."
        else:
            opts = video[fmt]
    # on ne promet pas un encodeur absent du binaire
    for i, o in enumerate(opts):
        if o in ("-c:a", "-c:v") and i + 1 < len(opts) and enc and opts[i + 1] not in enc:
            return [], f"Cet FFmpeg ne contient pas l'encodeur « {opts[i + 1]} »."
    return opts, None
