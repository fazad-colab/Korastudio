"""Médias sans FFmpeg sur Android : durée, images d'une vidéo, découpe et extraction audio.

Utilise MediaMetadataRetriever (images), MediaExtractor + MediaMuxer (découpe / piste audio).
La découpe se fait SANS ré-encodage, donc aux images clés (rapide, sans perte).
Formats pris en charge par Android pour écrire : MP4 / M4A (H.264, AAC...).
"""
import uuid
from pathlib import Path


def disponible():
    try:
        from jnius import autoclass  # type: ignore
        autoclass("android.media.MediaMetadataRetriever")
        autoclass("android.media.MediaMuxer")
        return True
    except Exception:
        return False


def duree(chemin):
    """Durée en secondes ou None."""
    from jnius import autoclass  # type: ignore
    r = autoclass("android.media.MediaMetadataRetriever")()
    try:
        r.setDataSource(str(chemin))
        d = r.extractMetadata(9)  # METADATA_KEY_DURATION (ms)
        return float(d) / 1000.0 if d else None
    finally:
        try:
            r.release()
        except Exception:
            pass


def extraire_frames(chemin, dossier, debut, fin, pas):
    """Écrit f_00001.png, f_00002.png... (contenu JPEG, plus léger ; Pillow lit d'après le contenu)."""
    from jnius import autoclass  # type: ignore
    MMR = autoclass("android.media.MediaMetadataRetriever")
    Fmt = autoclass("android.graphics.Bitmap$CompressFormat")
    FOS = autoclass("java.io.FileOutputStream")
    r = MMR()
    r.setDataSource(str(chemin))
    try:
        if fin is None:
            fin = duree(chemin)
        i, t = 0, debut or 0.0
        while (fin is None or t < fin - 1e-9) and i < 5000:
            bmp = r.getFrameAtTime(int(t * 1_000_000), 3)  # OPTION_CLOSEST
            if bmp is None:
                break
            i += 1
            flux = FOS(str(Path(dossier) / f"f_{i:05d}.png"))
            try:
                bmp.compress(Fmt.JPEG, 95, flux)
            finally:
                flux.close()
            bmp.recycle()
            t = (debut or 0.0) + i * pas
        return i
    finally:
        try:
            r.release()
        except Exception:
            pass


def decouper(chemin_in, chemin_out, debut, fin, garder="tout"):
    """Copie [debut, fin] vers chemin_out sans ré-encoder. garder : 'tout', 'audio' ou 'video'.

    Retourne (ok, message).
    """
    from jnius import autoclass  # type: ignore
    Extractor = autoclass("android.media.MediaExtractor")
    Muxer = autoclass("android.media.MediaMuxer")
    Sortie = autoclass("android.media.MediaMuxer$OutputFormat")
    Info = autoclass("android.media.MediaCodec$BufferInfo")
    Buf = autoclass("java.nio.ByteBuffer")
    ex, mx, demarre = Extractor(), None, False
    try:
        ex.setDataSource(str(chemin_in))
        mx = Muxer(str(chemin_out), Sortie.MUXER_OUTPUT_MPEG_4)
        pistes = {}
        for i in range(ex.getTrackCount()):
            fmt = ex.getTrackFormat(i)
            mime = str(fmt.getString("mime"))
            voulu = (garder == "tout" and mime.startswith(("audio/", "video/"))) or \
                    (garder == "audio" and mime.startswith("audio/")) or \
                    (garder == "video" and mime.startswith("video/"))
            if voulu:
                ex.selectTrack(i)
                pistes[i] = mx.addTrack(fmt)
        if not pistes:
            return False, "Aucune piste " + ("audio" if garder == "audio" else "compatible") + " dans ce fichier."
        mx.start()
        demarre = True
        if debut and debut > 0:
            ex.seekTo(int((debut) * 1_000_000), Extractor.SEEK_TO_PREVIOUS_SYNC)
        tampon, info = Buf.allocate(4 * 1024 * 1024), Info()
        base, limite, n = None, (None if fin is None else int(fin * 1_000_000)), 0
        while True:
            taille = ex.readSampleData(tampon, 0)
            if taille < 0:
                break
            t = int(ex.getSampleTime())
            if limite is not None and t > limite:
                break
            if base is None:
                base = t
            info.set(0, int(taille), t - base, int(ex.getSampleFlags()))
            mx.writeSampleData(pistes[int(ex.getSampleTrackIndex())], tampon, info)
            n += 1
            ex.advance()
        if n == 0:
            return False, "Zone vide : aucune donnée entre le début et la fin."
        return True, f"{n} échantillons copiés."
    except Exception as e:
        return False, (f"Android ne sait pas traiter ce fichier ({e}). "
                       "MP3, MKV, AVI... demandent FFmpeg.")
    finally:
        try:
            if mx is not None:
                if demarre:
                    mx.stop()
                mx.release()
        except Exception:
            pass
        try:
            ex.release()
        except Exception:
            pass
