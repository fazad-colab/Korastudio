"""Moteur de traitement KoraStudio : 100 % Pillow, sans dépendance Kivy.

Séparé de l'interface pour être testable et pour que l'app ne plante
jamais au démarrage à cause d'un traitement d'image.
"""
import hashlib
import math
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import wave
from datetime import datetime
from io import BytesIO
from pathlib import Path

from PIL import (Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFile,
                 ImageFont, ImageOps)
from PIL.PngImagePlugin import PngInfo

from parametres_omnimath import OMNIMATH_META, dossier_donnees

# Anciens Pillow (APK) : pas de Image.Resampling ni Image.Transform (ajoutés en 9.1) -> on les recrée.
if not hasattr(Image, "Resampling"):
    class _Resampling:
        NEAREST, BOX, BILINEAR = Image.NEAREST, Image.BOX, Image.BILINEAR
        HAMMING, BICUBIC, LANCZOS = Image.HAMMING, Image.BICUBIC, Image.LANCZOS
    Image.Resampling = _Resampling
if not hasattr(Image, "Transform"):
    class _Transform:
        AFFINE, EXTENT, PERSPECTIVE = Image.AFFINE, Image.EXTENT, Image.PERSPECTIVE
        QUAD, MESH = Image.QUAD, Image.MESH
    Image.Transform = _Transform

ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = 120_000_000  # évite les bombes de décompression / crash mémoire

try:  # HEIC / AVIF (photos iPhone, Samsung récents) : optionnel
    import pillow_heif  # type: ignore
    pillow_heif.register_heif_opener()
    HEIF_OK = True
except Exception:
    HEIF_OK = False

FORMATS_20 = [
    "PNG", "JPG", "JPEG", "WEBP", "BMP", "TIFF", "GIF", "ICO",
    "PPM", "PGM", "PBM", "TGA", "PCX", "SGI", "EPS", "DIB",
    "MPO", "DDS", "CUR", "XBM",
]

if HEIF_OK:
    FORMATS_20.append("HEIC")

TAILLES_PRESET = [
    "Original", "512x512", "825x825", "1024x1024", "1280x720", "1920x1080",
    "1080x1080", "1080x1920", "413x531", "Personnalisé",
]

FILTRES = ["Aucun", "Noir & Blanc", "Sépia", "Négatif", "Vif", "Doux", "Contours", "Document"]
FORMATS_AUDIO = ["WAV", "RAW", "PCM", "MP3", "AAC", "OGG", "FLAC", "M4A"]
FORMATS_VIDEO = ["MP4", "MKV", "AVI", "MOV", "WEBM", "TS", "FLV", "3GP"]

EXT_IMAGES = ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp", "*.tif", "*.tiff",
              "*.gif", "*.ico", "*.heic", "*.avif"]
EXT_MEDIA = ["*.mp4", "*.mkv", "*.avi", "*.mov", "*.webm", "*.3gp",
             "*.mp3", "*.wav", "*.m4a", "*.ogg", "*.aac", "*.flac"]

DEFAULT_CONFIG = {
    "format_cible": "PNG", "taille_preset": "Original", "taille_custom": "825x825",
    "garder_ratio": True, "modifier_original": False, "supprimer_exif": True,
    "fond_transparence": "RGBA", "rotation": "0", "miroir_h": False, "miroir_v": False,
    "luminosite": "1.0", "contraste": "1.0", "nettete": "1.0", "niveau_gris": False,
    "bordure_px": "0", "suffixe": "_korastudio",
    "crop_gauche": "0", "crop_haut": "0", "crop_droite": "0", "crop_bas": "0",
    "filtre": "Aucun", "filigrane": "", "qualite": 90, "taille_cible_ko": "",
    "auto_rogner": False, "zone_mode": "Aucune", "zone_x": "30", "zone_y": "30", "zone_l": "40", "zone_h": "20",
    "fond_mode": "Original", "fond_couleur": "#FFFFFF", "fond_tolerance": 40,
    "format_audio_cible": "WAV", "format_video_cible": "MP4",
    "cut_debut": "", "cut_fin": "", "cut_precis": True, "morceaux_ms": "",
    "frames_mode": "Toutes les X secondes", "frames_valeur": "1", "frames_format": "JPG", "frames_largeur": "Original",
    "note_pdf_nom": "notes_korastudio", "note_pdf_titre": "", "note_pdf_texte": "",
    "note_pdf_taille": "11",
    "scan_mode": "Copie fidèle (couleurs)", "scan_sortie": "PDF", "scan_page": "A4",
    "scan_police": "Auto (sans-serif)", "scan_redresser": True, "scan_rogner": True,
    "scan_poids": "Normal", "scan_perspective": False, "scan_ombres": True, "scan_taches": True, "scan_maths": True, "scan_texte_cache": True,
}

# --------------------------------------------------------------------------- fichiers

def dossier_app():
    return Path(__file__).resolve().parent


def fichier_config():
    return dossier_donnees() / "korastudio_config.json"


def fichier_log():
    return dossier_donnees() / "historique_conversions.txt"


def dossier_temp():
    d = dossier_donnees() / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return d


def charger_config():
    import json
    cfg = DEFAULT_CONFIG.copy()
    p = fichier_config()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if k in cfg:
                        cfg[k] = v
        except Exception:
            pass
    return cfg


def sauvegarder_config(cfg):
    import json
    try:
        fichier_config().write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        return True
    except Exception:
        return False


def enregistrer_log(ligne):
    horodatage = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(fichier_log(), "a", encoding="utf-8") as f:
            f.write(f"[{horodatage}] {ligne}\n")
    except Exception:
        pass


def lire_log(n=40):
    try:
        lignes = fichier_log().read_text(encoding="utf-8").splitlines()
        return lignes[-n:]
    except Exception:
        return []


def vider_log():
    try:
        fichier_log().write_text("", encoding="utf-8")
        return True
    except Exception:
        return False


def nettoyer_temp():
    """Supprime les aperçus temporaires. Retourne le nombre de fichiers effacés."""
    n = 0
    try:
        for f in dossier_temp().glob("*"):
            try:
                f.unlink()
                n += 1
            except Exception:
                pass
    except Exception:
        pass
    return n


_DIAG_FOND = ""
_EXT_IMG = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
_MOTS_FOND = ("bg", "fond", "back", "art", "wall", "arriere", "background", "bckg")


def diagnostic_fond():
    return _DIAG_FOND


def _convertir_png(source, cible, max_px):
    cible = Path(cible)
    try:   # déjà converti et plus récent que la source : on ne refait pas ce travail (1 à 8 s à chaque lancement)
        if cible.exists() and cible.stat().st_mtime >= Path(source).stat().st_mtime and cible.stat().st_size > 0:
            return
    except Exception:
        pass
    with Image.open(source) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
        im.save(cible, format="PNG")


def definir_fond_utilisateur(chemin):
    """L'utilisateur choisit sa propre image de fond depuis son téléphone."""
    try:
        cache = dossier_donnees() / "assets_cache"
        cache.mkdir(parents=True, exist_ok=True)
        try:
            (cache / "bg_user.png").unlink()
        except Exception:
            pass
        _convertir_png(chemin, cache / "bg_user.png", 1600)
        return True
    except Exception:
        return False


def retirer_fond_utilisateur():
    try:
        (dossier_donnees() / "assets_cache" / "bg_user.png").unlink()
    except Exception:
        pass


def preparer_assets():
    """Retourne (chemin_fond, chemin_logo) en PNG.

    Ordre : image choisie par l'utilisateur, puis recherche dans assets/ (toute image
    dont le nom évoque un fond, sinon la plus grande hors logo), sinon dégradé de secours.
    """
    global _DIAG_FOND
    cache = dossier_donnees() / "assets_cache"
    cache.mkdir(parents=True, exist_ok=True)
    base = dossier_app()
    dossiers = [base / "assets", base, Path("assets"), Path("."), dossier_donnees() / "assets"]
    vus, images = set(), []
    for d in dossiers:
        try:
            if d.is_dir():
                for f in d.iterdir():
                    if f.is_file() and f.suffix.lower() in _EXT_IMG and f.resolve() not in vus:
                        vus.add(f.resolve())
                        images.append(f)
        except Exception:
            pass
    logos = [f for f in images if "logo" in f.stem.lower() or "icon" in f.stem.lower()]
    autres = [f for f in images if f not in logos and "preview" not in f.stem.lower()]
    candidats_bg = [f for f in autres if any(m in f.stem.lower() for m in _MOTS_FOND)] or \
        sorted(autres, key=lambda f: f.stat().st_size, reverse=True)

    logo_png = None
    if logos:
        try:
            _convertir_png(logos[0], cache / "logo.png", 512)
            logo_png = str(cache / "logo.png")
        except Exception:
            pass

    bg_png, erreur = None, ""
    user = cache / "bg_user.png"
    if user.exists():
        bg_png, _DIAG_FOND = str(user), "Image de fond : choisie par vous"
    else:
        for f in candidats_bg:
            try:
                _convertir_png(f, cache / "bg_art.png", 1600)
                bg_png, _DIAG_FOND = str(cache / "bg_art.png"), f"Image de fond : {f.name}"
                break
            except Exception as e:
                erreur = f" ({f.name} illisible : {e})"
    if not bg_png:
        bg_png = _fond_degrade(cache / "bg_gen.png")
        _DIAG_FOND = ("Aucune image de fond trouvée dans le dossier assets" + erreur +
                      ". Utilisez « Choisir une image de fond » ci-dessous.")
    return bg_png, logo_png


def _fond_degrade(chemin):
    """Fond de secours (dégradé violet) si aucune image n'est fournie."""
    try:
        if not chemin.exists():
            w, h = 360, 800
            im = Image.new("RGB", (w, h))
            px = im.load()
            for y in range(h):
                t = y / (h - 1)
                col = (int(18 + 60 * t), int(10 + 20 * t), int(40 + 90 * t))
                for x in range(w):
                    px[x, y] = col
            im.save(chemin, format="PNG")
        return str(chemin)
    except Exception:
        return None

# --------------------------------------------------------------------------- images

def detecter_format_reel(chemin):
    """Détecte le vrai format binaire (l'extension peut mentir)."""
    p = Path(chemin)
    try:
        if not p.exists() or p.stat().st_size == 0:
            return "VIDE / ENDOMMAGE"
        with open(p, "rb") as f:
            e = f.read(24)
    except Exception:
        return "ILLISIBLE"
    if e.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if e.startswith(b"\xff\xd8"):
        return "JPEG"
    if len(e) >= 12 and e[:4] == b"RIFF" and e[8:12] == b"WEBP":
        return "WEBP"
    if e.startswith((b"GIF87a", b"GIF89a")):
        return "GIF"
    if e.startswith(b"BM"):
        return "BMP"
    if e.startswith((b"II*\x00", b"MM\x00*")):
        return "TIFF"
    if e.startswith((b"\x00\x00\x01\x00", b"\x00\x00\x02\x00")):
        return "ICO"
    if len(e) >= 12 and e[4:8] == b"ftyp":
        marque = e[8:12].decode("latin-1", errors="ignore").strip()
        return f"HEIF/AVIF ({marque or 'FTYP'})"
    if e.startswith((b"P1", b"P2", b"P3", b"P4", b"P5", b"P6")):
        return "PNM/PPM"
    return "AUTRE / CORROMPU"


def _decoder_natif_android(chemin):
    """Lit HEIC/HEIF/AVIF avec le décodeur d'Android (BitmapFactory), sans bibliothèque en plus.

    Retourne une image PIL ou None (hors Android, Android < 9, fichier illisible).
    """
    tmp = None
    try:
        from jnius import autoclass  # type: ignore
        BitmapFactory = autoclass("android.graphics.BitmapFactory")
        Fmt = autoclass("android.graphics.Bitmap$CompressFormat")
        FileOutputStream = autoclass("java.io.FileOutputStream")
        bmp = BitmapFactory.decodeFile(str(chemin))
        if bmp is None:
            return None
        tmp = dossier_temp() / f"natif_{uuid.uuid4().hex[:10]}.jpg"
        flux = FileOutputStream(str(tmp))
        bmp.compress(Fmt.JPEG, 95, flux)
        flux.flush()
        flux.close()
        bmp.recycle()
        orientation = 1
        try:
            ExifInterface = autoclass("android.media.ExifInterface")
            orientation = ExifInterface(str(chemin)).getAttributeInt("Orientation", 1)
        except Exception:
            pass
        with Image.open(tmp) as im:
            im.load()
            out = im.copy()
        angle = {3: 180, 6: -90, 8: 90}.get(orientation)
        return out.rotate(angle, expand=True) if angle else out
    except Exception:
        return None
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except Exception:
                pass


def charger_ou_reparer_image(chemin, reparation_auto=True):
    """Ouvre l'image ; si elle est abîmée, tente de la récupérer.

    Retourne (image, statut). Lève ValueError si le fichier est irrécupérable
    (on ne fabrique plus d'image « bruit » qui ferait croire à une réussite).
    """
    p = Path(chemin)
    try:
        with Image.open(p) as im:
            im.load()
            im = ImageOps.exif_transpose(im)  # corrige les photos prises à la verticale
            return im.copy(), "OK"
    except Exception:
        natif = _decoder_natif_android(p)
        if natif is not None:
            return natif, "OK (décodeur Android)"
        if not reparation_auto:
            raise ValueError("Image illisible (réparation automatique désactivée)")

    try:
        raw = p.read_bytes()
    except Exception:
        raise ValueError("Fichier illisible")

    for marqueur, nom in ((b"\xff\xd8\xff", "JPEG"), (b"\x89PNG\r\n\x1a\n", "PNG"),
                          (b"RIFF", "WEBP"), (b"GIF8", "GIF"), (b"BM", "BMP")):
        idx = raw.find(marqueur)
        if idx > 0 or (idx == 0 and nom):
            try:
                with Image.open(BytesIO(raw[idx:])) as im:
                    im.load()
                    return ImageOps.exif_transpose(im).copy(), f"REPARE ({nom})"
            except Exception:
                continue
    raise ValueError("Fichier irrécupérable (en-tête détruit)")


PIL_FMT = {
    "JPG": "JPEG", "JPEG": "JPEG", "PNG": "PNG", "WEBP": "WEBP", "BMP": "BMP",
    "TIFF": "TIFF", "GIF": "GIF", "ICO": "ICO", "PPM": "PPM", "PGM": "PPM",
    "PBM": "PPM", "TGA": "TGA", "PCX": "PCX", "SGI": "SGI", "EPS": "EPS",
    "DIB": "DIB", "MPO": "JPEG", "DDS": "DDS", "CUR": "ICO", "XBM": "XBM",
    "HEIC": "HEIF",
}
SANS_ALPHA = {"JPEG", "BMP", "PPM", "EPS", "DIB", "PCX", "SGI"}


def ext_pil_pour_format(fmt):
    return PIL_FMT.get(fmt.upper(), "PNG")


def parser_taille(preset, custom_str, img_size):
    if preset == "Original":
        return img_size
    cible = custom_str if preset == "Personnalisé" else preset
    try:
        w, h = [int(v) for v in cible.lower().replace(" ", "").split("x")[:2]]
        if 0 < w <= 12000 and 0 < h <= 12000:
            return (w, h)
    except Exception:
        pass
    return img_size


def _pct(cfg, cle):
    try:
        return max(0.0, min(45.0, float(cfg.get(cle, "0") or 0))) / 100.0
    except Exception:
        return 0.0


def appliquer_recadrage(im, cfg):
    w, h = im.size
    if w < 4 or h < 4:
        return im
    x1, y1 = int(w * _pct(cfg, "crop_gauche")), int(h * _pct(cfg, "crop_haut"))
    x2, y2 = int(w * (1 - _pct(cfg, "crop_droite"))), int(h * (1 - _pct(cfg, "crop_bas")))
    if x2 - x1 >= 2 and y2 - y1 >= 2 and (x1, y1, x2, y2) != (0, 0, w, h):
        return im.crop((x1, y1, x2, y2))
    return im


def appliquer_filtre(im, nom):
    if nom in (None, "", "Aucun"):
        return im
    alpha = im.getchannel("A") if im.mode in ("RGBA", "LA") else None
    rgb = im.convert("RGB")
    if nom == "Noir & Blanc":
        rgb = ImageOps.grayscale(rgb).convert("RGB")
    elif nom == "Sépia":
        g = ImageOps.grayscale(rgb)
        rgb = ImageOps.colorize(g, black=(25, 12, 0), white=(255, 236, 200), mid=(150, 100, 60))
    elif nom == "Négatif":
        rgb = ImageOps.invert(rgb)
    elif nom == "Vif":
        rgb = ImageEnhance.Contrast(ImageEnhance.Color(rgb).enhance(1.45)).enhance(1.12)
    elif nom == "Doux":
        rgb = rgb.filter(ImageFilter.GaussianBlur(1.6))
    elif nom == "Contours":
        rgb = rgb.filter(ImageFilter.FIND_EDGES)
    elif nom == "Document":  # idéal pour photographier un cahier / une feuille
        g = ImageOps.autocontrast(ImageOps.grayscale(rgb), cutoff=2)
        g = ImageEnhance.Contrast(g).enhance(1.6)
        rgb = g.convert("RGB")
    if alpha is not None:
        rgb = rgb.convert("RGBA")
        rgb.putalpha(alpha)
    return rgb


def appliquer_filigrane(im, texte):
    texte = (texte or "").strip()
    if not texte:
        return im
    base = im.convert("RGBA")
    calque = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    taille = max(14, base.width // 18)
    try:
        police = ImageFont.load_default(size=taille)
    except Exception:
        police = ImageFont.load_default()
    boite = d.textbbox((0, 0), texte, font=police)
    tw, th = boite[2] - boite[0], boite[3] - boite[1]
    marge = max(8, base.width // 60)
    x, y = base.width - tw - marge, base.height - th - marge
    d.text((x + 2, y + 2), texte, font=police, fill=(0, 0, 0, 140))
    d.text((x, y), texte, font=police, fill=(255, 255, 255, 215))
    return Image.alpha_composite(base, calque)



# --------------------------------------------------------------------------- noms, signature, fond

MARQUE = "_korastudio"
SIGN_SECRET = "OmniMath|KoraStudio|fazad-colab|2026"
FONDS_MODES = ["Original", "Supprimer le fond", "Fond de couleur"]
COULEURS_RAPIDES = [("Blanc", "#FFFFFF"), ("Noir", "#000000"), ("Rouge", "#E53935"), ("Vert", "#2E7D32"),
                    ("Bleu", "#1E66F5"), ("Jaune", "#FDD835"), ("Violet", "#6A3FC4"), ("Gris", "#9E9E9E")]


def hex_vers_rgb(s, defaut=(255, 255, 255)):
    s = (s or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    try:
        if len(s) == 6:
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        pass
    return defaut


def nettoyer_nom(nom):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(nom or "")).strip().strip(".")


def nom_final(base, ext, index=None, total=1):
    """Nom de sortie : « _korastudio » est toujours présent."""
    base = nettoyer_nom(base)
    base = re.sub(r"(?i)(_?korastudio)+$", "", base).rstrip("_ -") or "fichier"
    if index is not None and total > 1:
        base = f"{base}_{index}"
    return f"{base}{MARQUE}{ext}"


def _unique(p):
    cand, n = p, 1
    while cand.exists() and n < 1000:
        cand = p.with_name(f"{p.stem}_{n}{p.suffix}")
        n += 1
    return cand


def generer_signature(operation="CONVERT"):
    uid = uuid.uuid4().hex[:10].upper()
    ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    corps = f"KORASTUDIO|v{OMNIMATH_META['version']}|OmniMath|fazad-colab|{operation}|{uid}|{ts}"
    ctrl = hashlib.sha256((corps + SIGN_SECRET).encode()).hexdigest()[:10].upper()
    sig = f"{corps}|{ctrl}"
    try:                                   # compte en ligne facultatif : mémorise la signature si connecté
        from serveur_en_ligne import mettre_en_file
        mettre_en_file(sig)
    except Exception:
        pass
    return sig


_RE_SIG = re.compile(rb"KORASTUDIO\|v[\d.]+\|OmniMath\|fazad-colab\|[A-Z_]+\|[0-9A-F]{10}\|"
                     rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\|[0-9A-F]{10}")


def lire_signature(chemin):
    """Cherche la signature KoraStudio dans n'importe quel fichier (PNG, JPG, WEBP, PDF, MP4...)."""
    try:
        p = Path(chemin)
        taille = p.stat().st_size
        with open(p, "rb") as f:
            data = f.read(262144)
            if taille > 262144:
                f.seek(max(262144, taille - 262144))
                data += f.read()
    except Exception:
        return None
    m = _RE_SIG.search(data) or _RE_SIG.search(data.replace(b"\x00", b""))  # PDF : texte en UTF-16
    if not m:
        return None
    sig = m.group().decode()
    corps, ctrl = sig.rsplit("|", 1)
    valide = hashlib.sha256((corps + SIGN_SECRET).encode()).hexdigest()[:10].upper() == ctrl
    parts = corps.split("|")
    return {"signature": sig, "valide": valide, "operation": parts[4], "id": parts[5], "date": parts[6]}


def fmt_octets(n):
    if n is None:
        return "?"
    if n < 1024:
        return f"{n} o"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} Ko"
    return f"{n / 1024 / 1024:.2f} Mo".replace(".", ",")


def infos_fichier(chemin):
    """Format réel, dimensions et poids d'un fichier image (sans le charger entièrement)."""
    p = Path(chemin)
    try:
        octets = p.stat().st_size
    except Exception:
        octets = None
    try:
        with Image.open(p) as im:
            return {"format": im.format or detecter_format_reel(p), "taille": im.size, "octets": octets}
    except Exception:
        fmt_reel = detecter_format_reel(p)
        taille = None
        if fmt_reel.startswith("HEIF"):
            natif = _decoder_natif_android(p)
            taille = natif.size if natif is not None else None
        return {"format": fmt_reel, "taille": taille, "octets": octets}


# --- suppression / remplacement du fond (sans IA : fond uni ou presque uni)

def supprimer_fond(im, tolerance=40):
    """Rend transparent le fond relié aux bords de l'image.

    Estime la couleur du fond sur les bords, marque les pixels qui lui ressemblent
    (tolérance) puis ne garde que la zone reliée aux bords : un habit blanc sur
    fond blanc n'est donc pas effacé. Fonctionne mieux avec un fond uni.
    """
    rgba = im.convert("RGBA")
    rgb = rgba.convert("RGB")
    w, h = rgb.size
    petit = rgb.copy()
    petit.thumbnail((400, 400))
    pw, ph = petit.size
    px = petit.load()
    bord = ([px[x, 0] for x in range(pw)] + [px[x, ph - 1] for x in range(pw)]
            + [px[0, y] for y in range(ph)] + [px[pw - 1, y] for y in range(ph)])

    def mediane(i):
        v = sorted(p[i] for p in bord)
        return v[len(v) // 2]

    fond = (mediane(0), mediane(1), mediane(2))
    diff = ImageChops.difference(rgb, Image.new("RGB", (w, h), fond))
    r, g, b = diff.split()
    dmax = ImageChops.lighter(ImageChops.lighter(r, g), b)
    tol = max(0, min(255, int(tolerance)))
    sim = dmax.point(lambda v: 255 if v <= tol else 0)

    sim_p = sim.copy()
    sim_p.thumbnail((400, 400))
    sim_p = sim_p.point(lambda v: 255 if v >= 128 else 0)
    sw, sh = sim_p.size
    graines = ([(x, 0) for x in range(sw)] + [(x, sh - 1) for x in range(sw)]
               + [(0, y) for y in range(sh)] + [(sw - 1, y) for y in range(sh)])
    for g_ in graines:
        if sim_p.getpixel(g_) == 255:
            ImageDraw.floodfill(sim_p, g_, 128)
    conn = sim_p.point(lambda v: 255 if v == 128 else 0).resize((w, h), Image.Resampling.BILINEAR)
    conn = conn.point(lambda v: 255 if v >= 128 else 0)
    masque_fond = ImageChops.multiply(sim, conn)
    alpha = ImageChops.invert(masque_fond).filter(ImageFilter.GaussianBlur(max(0.8, min(w, h) / 700)))
    rgba.putalpha(ImageChops.multiply(alpha, rgba.getchannel("A")))
    return rgba


def sur_damier(im, case=12):
    """Pose l'image sur un damier gris pour rendre la transparence visible dans l'aperçu."""
    rgba = im.convert("RGBA")
    w, h = rgba.size
    petit = Image.new("RGB", (w // case + 1, h // case + 1))
    petit.putdata([(205, 205, 205) if (x + y) % 2 == 0 else (150, 150, 150)
                   for y in range(petit.height) for x in range(petit.width)])
    damier = petit.resize((petit.width * case, petit.height * case), Image.Resampling.NEAREST).crop((0, 0, w, h))
    damier = damier.convert("RGBA")
    return Image.alpha_composite(damier, rgba)

# --------------------------------------------------------------------------- pipeline image

def _int(valeur, defaut):
    try:
        return int(float(valeur))
    except Exception:
        return defaut


def couleur_aplat(cfg):
    if cfg.get("fond_mode") == "Fond de couleur":
        return hex_vers_rgb(cfg.get("fond_couleur")) + (255,)
    return (0, 0, 0, 255) if cfg.get("fond_transparence") == "Noir" else (255, 255, 255, 255)


def _enhance(im, cls, v):
    """Luminosité / contraste / netteté sans abîmer la transparence."""
    if im.mode in ("RGBA", "LA"):
        alpha = im.getchannel("A")
        base_mode = "RGB" if im.mode == "RGBA" else "L"
        out = cls(im.convert(base_mode)).enhance(v).convert(im.mode)
        out.putalpha(alpha)
        return out
    return cls(im).enhance(v)


def transformer_image(im, cfg):
    """Pipeline complet de transformation (sans écriture disque)."""
    im = appliquer_recadrage(im, cfg)
    if cfg.get("auto_rogner"):
        im = rogner_marges(im)
    im = appliquer_zone(im, cfg)
    rot = _int(cfg.get("rotation", "0"), 0)
    if rot in (90, 180, 270):
        im = im.rotate(-rot, expand=True)
    if cfg.get("miroir_h"):
        im = ImageOps.mirror(im)
    if cfg.get("miroir_v"):
        im = ImageOps.flip(im)
    mode_fond = cfg.get("fond_mode", "Original")
    if mode_fond in ("Supprimer le fond", "Fond de couleur"):
        im = supprimer_fond(im, _int(cfg.get("fond_tolerance", 40), 40))
        if mode_fond == "Fond de couleur":
            im = Image.alpha_composite(Image.new("RGBA", im.size, couleur_aplat(cfg)), im)
    im = appliquer_filtre(im, cfg.get("filtre"))
    if cfg.get("niveau_gris"):
        alpha = im.getchannel("A") if im.mode in ("RGBA", "LA") else None
        im = im.convert("L")
        if alpha is not None:
            im = im.convert("RGBA")
            im.putalpha(alpha)
    if im.mode in ("P", "1", "CMYK", "I;16", "I", "F"):
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    for cle, cls in (("luminosite", ImageEnhance.Brightness), ("contraste", ImageEnhance.Contrast),
                     ("nettete", ImageEnhance.Sharpness)):
        try:
            v = max(0.0, min(5.0, float(cfg.get(cle, "1.0"))))
            if abs(v - 1.0) > 1e-3:
                im = _enhance(im, cls, v)
        except Exception:
            pass
    cible = parser_taille(cfg.get("taille_preset", "Original"), cfg.get("taille_custom", ""), im.size)
    if cible != im.size:
        if cfg.get("garder_ratio", True):
            im = ImageOps.contain(im, cible, Image.Resampling.LANCZOS)
        else:
            im = im.resize(cible, Image.Resampling.LANCZOS)
    return appliquer_filigrane(im, cfg.get("filigrane"))


def _vers_mode_pour_format(im, pil_fmt, fmt_cible, cfg):
    """Adapte le mode couleur au format cible (alpha, niveaux de gris, 1 bit...)."""
    if fmt_cible in ("PBM", "XBM"):
        return im.convert("L").convert("1")
    if fmt_cible == "PGM":
        return im.convert("L")
    garder_alpha = cfg.get("fond_transparence") == "RGBA" or cfg.get("fond_mode") == "Supprimer le fond"
    if pil_fmt in SANS_ALPHA or (not garder_alpha and im.mode in ("RGBA", "LA", "P")):
        if im.mode in ("RGBA", "LA", "P") or "transparency" in im.info:
            rgba = im.convert("RGBA")
            fond = Image.new("RGBA", rgba.size, couleur_aplat(cfg))
            fond.alpha_composite(rgba)
            return fond.convert("RGB")
        return im.convert("RGB") if im.mode != "RGB" else im
    if pil_fmt == "GIF":
        return im.convert("RGBA") if im.mode == "RGBA" else im.convert("RGB")
    return im.convert("RGBA") if (garder_alpha and im.mode != "RGBA") else im


def construire_resultat(im, cfg):
    """Image finale exactement telle qu'elle sera enregistrée. Retourne (image, format_PIL, format_cible)."""
    im = transformer_image(im, cfg)
    fmt_cible = cfg.get("format_cible", "PNG").upper()
    pil_fmt = ext_pil_pour_format(fmt_cible)
    im = _vers_mode_pour_format(im, pil_fmt, fmt_cible, cfg)
    bord = max(0, min(500, _int(cfg.get("bordure_px", "0"), 0)))
    if bord > 0:
        fill = {"RGBA": (0, 0, 0, 255), "RGB": (0, 0, 0), "L": 0, "1": 0}.get(im.mode, 0)
        im = ImageOps.expand(im, border=bord, fill=fill)
    if pil_fmt == "ICO" and max(im.size) > 256:
        im = ImageOps.contain(im, (256, 256), Image.Resampling.LANCZOS)
    return im, pil_fmt, fmt_cible


def dimensions_finales(taille, cfg):
    """Dimensions du résultat, calculées sans traiter les pixels (affichage immédiat)."""
    w, h = taille
    x1, y1 = int(w * _pct(cfg, "crop_gauche")), int(h * _pct(cfg, "crop_haut"))
    x2, y2 = int(w * (1 - _pct(cfg, "crop_droite"))), int(h * (1 - _pct(cfg, "crop_bas")))
    if w >= 4 and h >= 4 and x2 - x1 >= 2 and y2 - y1 >= 2:
        w, h = x2 - x1, y2 - y1
    if _int(cfg.get("rotation", "0"), 0) in (90, 270):
        w, h = h, w
    cw, ch = parser_taille(cfg.get("taille_preset", "Original"), cfg.get("taille_custom", ""), (w, h))
    if (cw, ch) != (w, h):
        if cfg.get("garder_ratio", True):
            s = min(cw / w, ch / h)
            w, h = max(1, round(w * s)), max(1, round(h * s))
        else:
            w, h = cw, ch
    b = max(0, min(500, _int(cfg.get("bordure_px", "0"), 0)))
    w, h = w + 2 * b, h + 2 * b
    if ext_pil_pour_format(cfg.get("format_cible", "PNG")) == "ICO" and max(w, h) > 256:
        s = 256 / max(w, h)
        w, h = max(1, round(w * s)), max(1, round(h * s))
    return (w, h)


def _meta_kwargs(pil_fmt, sig, exif_orig, garder_exif):
    """Paramètres de sauvegarde qui embarquent la signature. Retourne (kwargs, signé?)."""
    kw, signe = {}, False
    if pil_fmt == "PNG":
        meta = PngInfo()
        meta.add_text("korastudio", sig)
        meta.add_text("Software", "KoraStudio / OmniMath")
        kw["pnginfo"], signe = meta, True
    elif pil_fmt in ("JPEG", "WEBP", "TIFF"):
        ex = Image.Exif()
        if garder_exif and exif_orig:
            try:
                ex.load(exif_orig)
            except Exception:
                pass
        ex[0x0131] = "KoraStudio / OmniMath"
        ex[0x010E] = sig
        kw["exif"], signe = ex.tobytes(), True
        if pil_fmt == "JPEG":
            kw["comment"] = sig.encode()
    elif pil_fmt == "GIF":
        kw["comment"], signe = sig.encode(), True
    return kw, signe


def encoder_image(im, pil_fmt, cfg, signature=None, exif_orig=None):
    """Encode l'image en mémoire. Retourne (octets, signature_embarquée?)."""
    qualite = max(10, min(100, _int(cfg.get("qualite", 90), 90)))
    kw = {}
    if pil_fmt == "PNG":
        kw["optimize"] = True
    elif pil_fmt == "JPEG":
        kw.update(quality=qualite, optimize=True)
    elif pil_fmt in ("WEBP", "HEIF"):
        kw["quality"] = qualite
    signe = False
    if signature:
        meta, signe = _meta_kwargs(pil_fmt, signature, exif_orig, not cfg.get("supprimer_exif", True))
        kw.update(meta)
    buf = BytesIO()
    try:
        im.save(buf, format=pil_fmt, **kw)
    except Exception:
        if not signe:
            raise
        buf = BytesIO()  # repli sans signature intégrée plutôt qu'un échec
        for k in ("exif", "comment", "pnginfo"):
            kw.pop(k, None)
        im.save(buf, format=pil_fmt, **kw)
        signe = False
    return buf.getvalue(), signe


def compresser_vers_taille(im, pil_fmt, octets_max, extra=None):
    """Recherche dichotomique de la meilleure qualité qui tient sous octets_max."""
    extra = extra or {}
    if pil_fmt == "JPEG" and im.mode != "RGB":
        im = im.convert("RGB")
    opt = {"optimize": True} if pil_fmt == "JPEG" else {}
    bas, haut, meilleur = 5, 95, None
    while bas <= haut:
        q = (bas + haut) // 2
        buf = BytesIO()
        im.save(buf, format=pil_fmt, quality=q, **opt, **extra)
        if buf.tell() <= octets_max:
            meilleur, bas = buf.getvalue(), q + 1
        else:
            haut = q - 1
    if meilleur is None:
        cur = im
        for _ in range(12):
            cur = cur.resize((max(16, int(cur.width * 0.9)), max(16, int(cur.height * 0.9))))
            buf = BytesIO()
            cur.save(buf, format=pil_fmt, quality=30, **extra)
            if buf.tell() <= octets_max:
                return buf.getvalue()
        return buf.getvalue()
    return meilleur


def dossier_ecrivable(dp):
    """Vrai si l'on peut vraiment créer un fichier ici (os.access ment sous Android 11+)."""
    try:
        dp = Path(dp)
        if not dp.is_dir():
            return False
        test = dp / f".ks_test_{uuid.uuid4().hex[:6]}"
        test.write_bytes(b"1")
        test.unlink()
        return True
    except Exception:
        return False


def dossier_sortie(p_in, params):
    """Dossier d'export choisi, sinon dossier de la photo, sinon dossier privé de l'application."""
    d = (params or {}).get("dossier_export", "")
    if d and dossier_ecrivable(d):
        return Path(d)
    if dossier_ecrivable(p_in.parent):
        return p_in.parent
    repli = dossier_donnees() / "exports"
    repli.mkdir(parents=True, exist_ok=True)
    return repli


def chemin_sortie(p_in, ext, params, nom_base=None, index=None, total=1):
    return _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, ext, index, total))


def _ext_pour(fmt_cible):
    return ".jpg" if fmt_cible == "JPG" else "." + fmt_cible.lower()


def traiter_image(chemin_entree, cfg, params=None, nom_base=None, index=None, total=1):
    """Convertit une image. Retourne (info, chemin_sortie, texte_signature)."""
    params = params or {}
    p_in = Path(chemin_entree)
    format_detecte = detecter_format_reel(p_in)
    im, etat_rep = charger_ou_reparer_image(p_in, params.get("reparation_auto_images", True))
    exif_orig = im.info.get("exif")
    res, pil_fmt, fmt_cible = construire_resultat(im, cfg)
    p_out = chemin_sortie(p_in, _ext_pour(fmt_cible), params, nom_base, index, total)
    sig = generer_signature("CONVERT")
    cible_ko = _int(cfg.get("taille_cible_ko", ""), 0)
    if cible_ko > 0 and pil_fmt in ("JPEG", "WEBP"):
        meta, signe = _meta_kwargs(pil_fmt, sig, exif_orig, not cfg.get("supprimer_exif", True))
        try:
            octets = compresser_vers_taille(res, pil_fmt, cible_ko * 1024, meta)
        except Exception:
            octets, signe = compresser_vers_taille(res, pil_fmt, cible_ko * 1024), False
    else:
        octets, signe = encoder_image(res, pil_fmt, cfg, sig, exif_orig)
    p_out.write_bytes(octets)
    if cfg.get("modifier_original") and p_out != p_in and p_in.exists():
        try:
            p_in.unlink()
        except Exception:
            pass
    return (f"{format_detecte} -> {fmt_cible} {res.size[0]}x{res.size[1]} [{etat_rep}]", str(p_out),
            sig if signe else f"{sig} (format sans métadonnées : signature dans l'historique)")


FORMAT_REEL_EXT = {"JPEG": ("JPEG", ".jpg"), "PNG": ("PNG", ".png"), "WEBP": ("WEBP", ".webp"),
                   "GIF": ("GIF", ".gif"), "BMP": ("BMP", ".bmp"), "TIFF": ("TIFF", ".tif"), "ICO": ("ICO", ".ico")}


def reparer_image(chemin, params=None, nom_base=None, index=None, total=1):
    """Répare une image abîmée / mal étiquetée SANS la transformer. Retourne (message, sortie, signature)."""
    params = params or {}
    p_in = Path(chemin)
    reel = detecter_format_reel(p_in)
    im, etat = charger_ou_reparer_image(p_in, True)
    exif_orig = im.info.get("exif")
    cle = reel if reel in FORMAT_REEL_EXT else "PNG"
    pil_fmt, ext = FORMAT_REEL_EXT[cle]
    if im.mode not in ("RGB", "RGBA", "L", "LA") and pil_fmt != "GIF":
        im = im.convert("RGBA" if "transparency" in im.info else "RGB")
    if pil_fmt == "JPEG" and im.mode != "RGB":
        im = im.convert("RGB")
    sig = generer_signature("REPAIR")
    octets, signe = encoder_image(im, pil_fmt, {"qualite": 95, "supprimer_exif": False}, sig, exif_orig)
    p_out = chemin_sortie(p_in, ext, params, nom_base, index, total)
    p_out.write_bytes(octets)
    notes = []
    if etat != "OK":
        notes.append(etat)
    if p_in.suffix.lower().lstrip(".") not in (ext.lstrip("."), "jpeg", "tiff") and reel in FORMAT_REEL_EXT:
        notes.append(f"extension corrigée en {ext}")
    if not notes:
        notes.append("aucun défaut détecté, fichier ré-enregistré proprement")
    return f"{reel} : " + ", ".join(notes), str(p_out), sig


def photos_vers_pdf(chemins, cfg, params=None, nom_base=None):
    """Assemble plusieurs photos en un PDF (une photo par page), 100 % hors ligne."""
    params = params or {}
    pages = []
    for c in chemins:
        im, _ = charger_ou_reparer_image(c, params.get("reparation_auto_images", True))
        im = transformer_image(im, cfg)
        if im.mode != "RGB":
            rgba = im.convert("RGBA")
            fond = Image.new("RGBA", rgba.size, couleur_aplat(cfg))
            fond.alpha_composite(rgba)
            im = fond.convert("RGB")
        pages.append(im)
    if not pages:
        raise ValueError("Aucune photo")
    sig = generer_signature("PHOTOS_PDF")
    out = _unique(dossier_sortie(Path(chemins[0]), params) / nom_final(nom_base or "photos", ".pdf"))
    pages[0].save(out, format="PDF", save_all=True, append_images=pages[1:], resolution=150.0,
                  title=out.stem, producer="KoraStudio / OmniMath", creator="KoraStudio", keywords=sig)
    return str(out), sig

# --------------------------------------------------------------------------- audio / vidéo

def _programme(nom):
    """ffmpeg / ffprobe : version embarquée dans l'APK, sinon celle du système, sinon None."""
    try:
        import ffmpeg_android
        return ffmpeg_android.trouver(nom)
    except Exception:
        return shutil.which(nom)


def ffmpeg_disponible():
    return _programme("ffmpeg") is not None


def parse_temps(texte):
    """« 1:23.456 », « 83,456 », « 00:01:23.456 », « 1500ms » -> secondes. Vide -> None."""
    s = (texte or "").strip().lower().replace(",", ".").replace(" ", "")
    if not s:
        return None
    if s.endswith("ms"):
        return float(s[:-2]) / 1000.0
    if s.endswith("s") and ":" not in s:
        s = s[:-1]
    parts = s.split(":")
    if len(parts) > 3:
        raise ValueError(f"Temps invalide : {texte}")
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    if total < 0:
        raise ValueError("Le temps ne peut pas être négatif")
    return total


def fmt_temps(sec):
    if sec is None:
        return "?"
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def duree_media(chemin):
    """Durée en secondes (ffprobe, sinon WAV natif, sinon PyAV) ou None."""
    fp = _programme("ffprobe")
    if fp:
        try:
            r = subprocess.run([fp, "-v", "error", "-show_entries", "format=duration", "-of",
                                "default=nw=1:nk=1", str(chemin)], capture_output=True, text=True, timeout=30)
            return float(r.stdout.strip())
        except Exception:
            pass
    try:
        with wave.open(str(chemin), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except Exception:
        pass
    try:
        import av  # type: ignore
        with av.open(str(chemin)) as c:
            if c.duration:
                return c.duration / 1_000_000.0
    except Exception:
        pass
    natif = _media_natif()
    if natif is not None:
        try:
            return natif.duree(chemin)
        except Exception:
            pass
    return None


def _media_natif():
    """Module d'accès aux médias d'Android (sans FFmpeg), ou None hors Android."""
    try:
        import media_android
        return media_android if media_android.disponible() else None
    except Exception:
        return None


def _meta_ffmpeg(sig):
    return ["-metadata", f"comment={sig}", "-metadata", "encoded_by=KoraStudio / OmniMath"]


def _env_programme():
    """Environnement sain pour lancer FFmpeg (voir ffmpeg_android.env_propre) ; None = environnement normal."""
    try:
        import ffmpeg_android
        return ffmpeg_android.env_propre()
    except Exception:
        return None


def _lancer_ffmpeg(cmd, timeout=3600):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=_env_programme())
        return r.returncode == 0, (r.stderr or "")[-300:]
    except Exception as e:
        return False, str(e)


def _couper_wav(p_in, p_out, debut, fin):
    with wave.open(str(p_in), "rb") as w:
        sr, n = w.getframerate(), w.getnframes()
        i0 = max(0, int(round(debut * sr)))
        i1 = n if fin is None else min(n, int(round(fin * sr)))
        if i1 <= i0:
            raise ValueError("Zone de découpe vide")
        w.setpos(i0)
        frames = w.readframes(i1 - i0)
        pars = (w.getnchannels(), w.getsampwidth(), sr)
    with wave.open(str(p_out), "wb") as o:
        o.setnchannels(pars[0])
        o.setsampwidth(pars[1])
        o.setframerate(pars[2])
        o.writeframes(frames)


def couper_media(chemin, debut, fin, params=None, nom_base=None, precis=True, index=None, total=1, dossier=None):
    """Découpe [debut, fin] (secondes, précision milliseconde). Retourne (ok, message, sortie)."""
    p_in = Path(chemin)
    debut = debut or 0.0
    if fin is not None and fin <= debut:
        return False, "La fin doit être après le début.", None
    ext = p_in.suffix or ".mp4"
    nom = nom_final(nom_base or p_in.stem, ext, index, total)
    p_out = _unique((dossier or dossier_sortie(p_in, params)) / nom)
    sig = generer_signature("CUT")
    ff = _programme("ffmpeg")
    if ff:
        cmd = [ff, "-y", "-ss", f"{debut:.3f}", "-i", str(p_in)]
        if fin is not None:
            cmd += ["-t", f"{fin - debut:.3f}"]
        cmd += ["-c", "copy"] if not precis else []
        cmd += _meta_ffmpeg(sig) + [str(p_out)]
        ok, err = _lancer_ffmpeg(cmd)
        if ok and p_out.exists():
            mode = "précis (ré-encodé)" if precis else "rapide (aux images clés)"
            return True, f"Découpé {fmt_temps(debut)} -> {fmt_temps(fin)} [{mode}] : {p_out.name}", str(p_out)
        return False, f"FFmpeg a échoué : {err}", None
    if p_in.suffix.lower() == ".wav":
        try:
            _couper_wav(p_in, p_out, debut, fin)
            return True, f"WAV découpé à l'échantillon près : {p_out.name}", str(p_out)
        except Exception as e:
            return False, f"Erreur découpe WAV : {e}", None
    natif = _media_natif()
    if natif is not None and p_in.suffix.lower() in (".mp4", ".m4a", ".m4v", ".mov", ".3gp"):
        ext_sortie = ".m4a" if p_in.suffix.lower() == ".m4a" else ".mp4"
        p_out = _unique((dossier or dossier_sortie(p_in, params)) / nom_final(nom_base or p_in.stem, ext_sortie, index, total))
        ok, msg = natif.decouper(p_in, p_out, debut, fin, "tout")
        return (True, f"Découpé {fmt_temps(debut)} -> {fmt_temps(fin)} (Android, aux images clés) : {p_out.name}", str(p_out)) if ok else (False, msg, None)
    return False, ("Découper ce format nécessite FFmpeg. Sans lui : WAV (précis), MP4 / M4A / 3GP (via Android, "
                   "aux images clés)."), None


def decouper_en_morceaux(chemin, duree_ms, debut=None, fin=None, params=None, nom_base=None, precis=True, progres=None):
    """Découpe en morceaux de duree_ms millisecondes chacun, dans un dossier dédié."""
    p_in = Path(chemin)
    total_s = duree_media(p_in)
    debut = debut or 0.0
    fin = fin if fin is not None else total_s
    if fin is None:
        return False, "Durée inconnue : indiquez une fin.", None
    pas = duree_ms / 1000.0
    if pas < 0.01:
        return False, "Durée de morceau trop courte (minimum 10 ms).", None
    n = int(math.ceil((fin - debut) / pas - 1e-9))
    if n <= 0:
        return False, "Zone vide.", None
    if n > 500:
        return False, f"{n} morceaux : maximum 500. Augmentez la durée des morceaux.", None
    dossier = _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, ""))
    dossier.mkdir(parents=True, exist_ok=True)
    largeur, faits = len(str(n)), 0
    for i in range(n):
        t0 = debut + i * pas
        t1 = min(fin, t0 + pas)
        ok, msg, _ = couper_media(p_in, t0, t1, params, nom_base, precis, str(i + 1).zfill(largeur), n + 1, dossier)
        if not ok:
            return False, f"Morceau {i + 1}/{n} : {msg}", str(dossier)
        faits += 1
        if progres:
            progres((i + 1) / n)
    return True, f"{faits} morceaux de {duree_ms} ms créés dans {dossier.name}", str(dossier)


def convertir_media_hors_ligne(chemin_entree, mode_media, format_cible, params=None, nom_base=None):
    """Retourne (succès, message). Honnête : pas de faux fichier quand FFmpeg manque."""
    p_in = Path(chemin_entree)
    fmt = format_cible.lower().lstrip(".")
    p_out = _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, "." + fmt))
    sig = generer_signature(mode_media)
    ff = _programme("ffmpeg")
    if ff:
        cmd = [ff, "-y", "-i", str(p_in)]
        if mode_media == "VIDEO_TO_AUDIO":
            cmd.append("-vn")
        try:
            import ffmpeg_android
            if ffmpeg_android.embarque():  # notre build : codecs choisis explicitement
                opts, erreur = ffmpeg_android.options_sortie(mode_media, fmt)
                if erreur:
                    return False, erreur
                cmd += opts
        except Exception:
            pass
        cmd += _meta_ffmpeg(sig) + [str(p_out)]
        ok, err = _lancer_ffmpeg(cmd, 1800)
        if ok and p_out.exists():
            return True, f"Converti via FFmpeg : {p_out.name}"
        try:
            p_out.unlink()  # pas de fichier vide ou à moitié écrit
        except Exception:
            pass
        detail = (err or "").strip().splitlines()[-1:] or [""]
        return False, "FFmpeg a refusé ce fichier (format non pris en charge ou fichier abîmé). " + detail[0][:160]
    natif = _media_natif()
    if natif is not None and mode_media == "VIDEO_TO_AUDIO":
        p_audio = _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, ".m4a"))
        ok, msg = natif.decouper(p_in, p_audio, 0.0, None, "audio")
        if ok:
            return True, (f"Piste audio extraite (M4A) : {p_audio.name}. "
                          "Le MP3 et les autres formats demandent FFmpeg.")
        return False, msg
    if p_in.suffix.lower() == ".wav" and fmt in ("wav", "raw", "pcm") and mode_media == "AUDIO_TO_AUDIO":
        try:
            with wave.open(str(p_in), "rb") as w_in:
                n_ch, sw, sr = w_in.getnchannels(), w_in.getsampwidth(), w_in.getframerate()
                frames = w_in.readframes(w_in.getnframes())
            if fmt == "wav":
                with wave.open(str(p_out), "wb") as w_out:
                    w_out.setnchannels(n_ch)
                    w_out.setsampwidth(sw)
                    w_out.setframerate(sr)
                    w_out.writeframes(frames)
            else:
                p_out.write_bytes(frames)
            return True, f"Audio {fmt.upper()} enregistré : {p_out.name}"
        except Exception as e:
            return False, f"Erreur conversion WAV : {e}"
    raison = ""
    try:
        import ffmpeg_android
        raison = ffmpeg_android.diagnostic()  # FFmpeg présent dans l'APK mais qui ne démarre pas
    except Exception:
        pass
    if raison:
        return False, ("Le FFmpeg de l'application ne démarre pas sur cet appareil (" + raison[-220:].strip() +
                       "). Sans FFmpeg : WAV vers WAV/RAW/PCM, et vidéo vers audio M4A.")
    return False, ("Cette conversion nécessite FFmpeg, absent de cet appareil. "
                   "Sans FFmpeg : WAV vers WAV/RAW/PCM, et vidéo vers audio M4A.")


FREQUENCES = ["Toutes les X secondes", "Toutes les X millisecondes", "X images par seconde", "Nombre total d'images"]


def extraire_images_video(chemin, mode, valeur, debut=None, fin=None, fmt="JPG", largeur=0, qualite=90,
                          params=None, nom_base=None, progres=None):
    """Découpe une vidéo en images selon une fréquence. Retourne (ok, message, dossier)."""
    p_in = Path(chemin)
    try:
        valeur = float(str(valeur).replace(",", "."))
    except ValueError:
        return False, "Valeur de fréquence invalide.", None
    if valeur <= 0:
        return False, "La valeur doit être supérieure à 0.", None
    debut = debut or 0.0
    total_s = duree_media(p_in)
    fin_eff = fin if fin is not None else total_s
    if mode == FREQUENCES[3]:
        if fin_eff is None:
            return False, "Durée inconnue : indiquez une fin pour fixer le nombre d'images.", None
        pas = (fin_eff - debut) / max(1.0, valeur)
    elif mode == FREQUENCES[0]:
        pas = valeur
    elif mode == FREQUENCES[1]:
        pas = valeur / 1000.0
    else:
        pas = 1.0 / valeur
    if pas < 0.001:
        return False, "Intervalle trop court (minimum 1 ms).", None
    if fin_eff is not None:
        if fin_eff <= debut:
            return False, "La fin doit être après le début.", None
        if (fin_eff - debut) / pas > 5000:
            return False, "Plus de 5000 images demandées : augmentez l'intervalle.", None
    tmp = Path(tempfile.mkdtemp(prefix="frames_", dir=str(dossier_temp())))
    try:
        ff = _programme("ffmpeg")
        if ff:
            vf = f"fps=1/{pas:.6f}" + (f",scale={int(largeur)}:-2" if largeur else "")
            cmd = [ff, "-y", "-ss", f"{debut:.3f}", "-i", str(p_in)]
            if fin is not None:
                cmd += ["-t", f"{fin - debut:.3f}"]
            cmd += ["-vf", vf, "-frames:v", "5000", str(tmp / "f_%05d.png")]
            ok, err = _lancer_ffmpeg(cmd)
            if not ok:
                return False, f"FFmpeg a échoué : {err}", None
        elif _media_natif() is not None:
            _media_natif().extraire_frames(p_in, tmp, debut, fin_eff, pas)
        else:
            try:
                import av  # type: ignore
            except ImportError:
                return False, "Cette fonction nécessite FFmpeg, PyAV ou Android (non disponibles ici).", None
            fin_av = fin_eff if fin_eff is not None else debut + pas * 2000
            with av.open(str(p_in)) as c:
                flux, i, t = c.streams.video[0], 0, debut
                while t < fin_av - 1e-9:
                    c.seek(int(t * av.time_base), backward=True)
                    for frame in c.decode(flux):
                        if frame.time is None or frame.time + 0.001 >= t:
                            frame.to_image().save(tmp / f"f_{i + 1:05d}.png")
                            break
                    else:
                        break
                    i, t = i + 1, debut + (i + 1) * pas
        images = sorted(tmp.glob("f_*.png"))
        if not images:
            return False, "Aucune image extraite (vidéo illisible ou zone vide).", None
        fmt = fmt.upper()
        pil_fmt = ext_pil_pour_format(fmt)
        dossier = _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, ""))
        dossier.mkdir(parents=True, exist_ok=True)
        cfg = {"qualite": qualite, "supprimer_exif": True, "fond_transparence": "Blanc", "format_cible": fmt}
        n, signees = len(images), 0
        largeur_num = len(str(n))
        for k, f in enumerate(images):
            with Image.open(f) as im0:
                im = im0.convert("RGB")
            if largeur and im.width != int(largeur):
                im = im.resize((int(largeur), max(1, round(im.height * int(largeur) / im.width))), Image.Resampling.LANCZOS)
            im = _vers_mode_pour_format(im, pil_fmt, fmt, cfg)
            if pil_fmt == "ICO" and max(im.size) > 256:
                im = ImageOps.contain(im, (256, 256))
            octets, signe = encoder_image(im, pil_fmt, cfg, generer_signature("VIDEO_FRAME"))
            signees += 1 if signe else 0
            (dossier / nom_final(nom_base or p_in.stem, _ext_pour(fmt), str(k + 1).zfill(largeur_num), n + 1)).write_bytes(octets)
            if progres:
                progres((k + 1) / n)
        return True, f"{n} images {fmt} (toutes les {pas * 1000:.0f} ms) dans {dossier.name}", str(dossier)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# --------------------------------------------------------------------------- notes PDF

MODELES_PDF = {
    "Fiche de cours": "Chapitre : \n\nDéfinitions\n- \n\nPropriétés\n- \n\nExemples\n- \n\nÀ retenir\n- ",
    "Exercice corrigé": "Énoncé\n\n\nSolution\n1) \n2) \n\nConclusion : ",
    "Formulaire": "Formules essentielles\n\na² + b² = c²\nAire du disque = π × r²\n(a + b)² = a² + 2ab + b²",
}
SYMBOLES_MATHS = ["²", "³", "√", "π", "∑", "∫", "∞", "±", "≤", "≥", "≠", "≈", "×", "÷", "α", "β", "θ", "Δ", "→", "∈", "∪", "∩", "°", "½"]

_REMPLACEMENTS_LATIN1 = {"√": "V", "∑": "Somme", "∫": "Int", "∞": "inf", "≤": "<=", "≥": ">=",
                         "≠": "!=", "≈": "~", "→": "->", "α": "alpha", "β": "beta", "θ": "theta",
                         "Δ": "Delta", "π": "pi", "∈": "in", "∪": "U", "∩": "n"}


def _latin1(texte):
    for k, v in _REMPLACEMENTS_LATIN1.items():
        texte = texte.replace(k, v)
    return texte.encode("latin-1", errors="replace").decode("latin-1")


def exporter_pdf_notes(titre, texte, nom, taille, params=None, police_ttf=None,
                       maths=True, police_manuscrit=None):
    """Crée un PDF A4 signé. Retourne (chemin, signature)."""
    from fpdf import FPDF  # fpdf2

    params = params or {}
    unicode_ok = bool(police_ttf) and Path(police_ttf).exists()

    class _PDF(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font(self.nom_police, size=8)
            self.cell(0, 8, f"{self.page_no()}  -  KoraStudio / OmniMath", align="C")

    pdf = _PDF(format="A4")
    pdf.nom_police = "Helvetica"
    main_ok = False
    if unicode_ok:
        try:
            pdf.add_font("KS", "", str(police_ttf))
            pdf.nom_police = "KS"
            main_ok = True
        except Exception:
            unicode_ok = False
    if maths and police_manuscrit and Path(police_manuscrit).exists() and main_ok:
        try:
            pdf.add_font("KSH", "", str(police_manuscrit))
        except Exception:
            police_manuscrit = None
    else:
        police_manuscrit = None
    sig = generer_signature("NOTES_PDF")
    try:
        pdf.set_creator("KoraStudio")
        pdf.set_producer("KoraStudio / OmniMath")
        pdf.set_keywords(sig)
        pdf.set_title((titre or nom or "Notes").strip())
    except Exception:
        pass
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    def prep(t):
        return t if unicode_ok else _latin1(t)

    taille = max(8, min(24, _int(taille, 11)))
    if (titre or "").strip():
        pdf.set_font(pdf.nom_police, size=taille + 7)
        pdf.multi_cell(0, taille * 0.7 + 4, prep(titre.strip()), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(4)
    pdf.set_font(pdf.nom_police, size=taille)
    from maths_manuscrit import en_symboles, ligne_est_maths
    for ligne in (texte or "").splitlines():
        if not ligne.strip():
            pdf.ln(taille * 0.5)
            continue
        est_maths = maths and ligne_est_maths(ligne)
        if est_maths:
            ligne = en_symboles(ligne)
        if est_maths and police_manuscrit:
            from maths_manuscrit import police_couvre
            manuscrit_ok = police_couvre(police_manuscrit, ligne)  # sinon carrés « □ » (∈, ∪, →...)
        else:
            manuscrit_ok = False
        if est_maths and police_manuscrit and manuscrit_ok:
            pdf.set_font("KSH", size=taille + 2)
        else:
            pdf.set_font(pdf.nom_police, size=taille)
        pdf.multi_cell(0, taille * 0.6 + 1.5, prep(ligne), new_x="LMARGIN", new_y="NEXT")

    d = Path(params.get("dossier_export", ""))
    if not (d.is_dir() and os.access(d, os.W_OK)):
        d = dossier_donnees()
    out = _unique(d / nom_final(nom or "notes", ".pdf"))
    pdf.output(str(out))
    return str(out), sig


# --------------------------------------------------------------------------- outils supplémentaires

def rogner_marges(im, tolerance=14):
    """Supprime les marges unies autour du sujet (scans, captures, photos de feuilles)."""
    w, h = im.size
    if w < 8 or h < 8:
        return im
    if im.mode in ("RGBA", "LA"):
        masque = im.getchannel("A").point(lambda v: 255 if v > 10 else 0)
    else:
        rgb = im.convert("RGB")
        coins = [rgb.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
        fond = tuple(sorted(c[i] for c in coins)[2] for i in range(3))
        r, g, b = ImageChops.difference(rgb, Image.new("RGB", (w, h), fond)).split()
        masque = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > tolerance else 0)
    boite = masque.getbbox()
    if not boite:
        return im
    x1, y1, x2, y2 = boite
    m = 2
    return im.crop((max(0, x1 - m), max(0, y1 - m), min(w, x2 + m), min(h, y2 + m)))


def _pct_zone(cfg, cle, defaut):
    try:
        return max(0.0, min(100.0, float(cfg.get(cle, defaut)))) / 100.0
    except Exception:
        return defaut / 100.0


def appliquer_zone(im, cfg):
    """Floute ou pixelise un rectangle (visage, plaque, numéro de carte...). Valeurs en % de l'image."""
    mode = cfg.get("zone_mode", "Aucune")
    if mode not in ("Flou", "Pixeliser"):
        return im
    w, h = im.size
    x1 = int(w * _pct_zone(cfg, "zone_x", 30))
    y1 = int(h * _pct_zone(cfg, "zone_y", 30))
    x2 = min(w, x1 + max(2, int(w * _pct_zone(cfg, "zone_l", 40))))
    y2 = min(h, y1 + max(2, int(h * _pct_zone(cfg, "zone_h", 20))))
    if x2 - x1 < 2 or y2 - y1 < 2:
        return im
    zone = im.crop((x1, y1, x2, y2))
    zw, zh = zone.size
    if mode == "Flou":
        zone = zone.filter(ImageFilter.GaussianBlur(max(6, min(zw, zh) / 5)))
    else:
        bloc = max(8, min(zw, zh) // 8)
        zone = zone.resize((max(1, zw // bloc), max(1, zh // bloc)), Image.Resampling.BILINEAR).resize(
            (zw, zh), Image.Resampling.NEAREST)
    out = im.copy()
    out.paste(zone, (x1, y1))
    return out


ANDROID_DENSITES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


def _png_signe(im, chemin, op):
    octets, _s = encoder_image(im, "PNG", {}, generer_signature(op), None)
    Path(chemin).write_bytes(octets)


def generer_pack_icones(chemin, params=None, nom_base=None):
    """Pack complet pour Android / Play Store à partir d'une seule image. Retourne (ok, message, dossier)."""
    params = params or {}
    p_in = Path(chemin)
    im, _ = charger_ou_reparer_image(p_in, True)
    carre = ImageOps.fit(im.convert("RGBA"), (1024, 1024), Image.Resampling.LANCZOS)
    dossier = _unique(dossier_sortie(p_in, params) / nom_final(nom_base or p_in.stem, ""))
    dossier.mkdir(parents=True, exist_ok=True)
    n = 0
    for densite, px in ANDROID_DENSITES.items():
        sous = dossier / f"mipmap-{densite}"
        sous.mkdir(exist_ok=True)
        icone = carre.resize((px, px), Image.Resampling.LANCZOS)
        _png_signe(icone, sous / "ic_launcher.png", "ICONE")
        rond = Image.new("L", (px * 4, px * 4), 0)
        ImageDraw.Draw(rond).ellipse((0, 0, px * 4 - 1, px * 4 - 1), fill=255)
        rond = rond.resize((px, px), Image.Resampling.LANCZOS)
        icone_ronde = icone.copy()
        icone_ronde.putalpha(ImageChops.multiply(icone.getchannel("A"), rond))
        _png_signe(icone_ronde, sous / "ic_launcher_round.png", "ICONE")
        n += 2
    base = nom_base or p_in.stem
    _png_signe(carre.resize((512, 512), Image.Resampling.LANCZOS), dossier / nom_final("play_store_512", ".png"), "ICONE")
    # visuel de présentation 1024x500 : fond flou + icône centrée
    fond = ImageOps.fit(carre, (1024, 500), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(28))
    fond.alpha_composite(carre.resize((400, 400), Image.Resampling.LANCZOS), (312, 50))
    _png_signe(fond.convert("RGB"), dossier / nom_final("feature_graphic_1024x500", ".png"), "ICONE")
    # icône App Store : 1024 sans transparence
    plat = Image.new("RGBA", carre.size, (255, 255, 255, 255))
    plat.alpha_composite(carre)
    _png_signe(plat.convert("RGB"), dossier / nom_final("app_store_1024", ".png"), "ICONE")
    n += 3
    return True, f"{n} icônes créées dans {dossier.name} (mipmap-*, Play Store 512, visuel 1024x500, App Store 1024)", str(dossier)


def images_vers_anime(chemins, duree_ms=200, fmt="GIF", largeur=480, boucle=0, params=None, nom_base=None):
    """Assemble des images en GIF ou WEBP animé. Retourne (ok, message, sortie)."""
    params = params or {}
    chemins = list(chemins)
    if len(chemins) < 2:
        return False, "Importez au moins 2 images.", None
    if len(chemins) > 300:
        return False, "Maximum 300 images.", None
    fmt = fmt.upper()
    duree_ms = max(20, min(10000, _int(duree_ms, 200)))
    largeur = max(32, min(1920, _int(largeur, 480)))
    frames, taille = [], None
    for c in chemins:
        im, _ = charger_ou_reparer_image(c, params.get("reparation_auto_images", True))
        im = im.convert("RGBA")
        if taille is None:
            r = largeur / im.width
            taille = (largeur, max(1, round(im.height * r)))
        im = ImageOps.contain(im, taille, Image.Resampling.LANCZOS)
        toile = Image.new("RGBA", taille, (255, 255, 255, 255) if fmt == "GIF" else (0, 0, 0, 0))
        toile.alpha_composite(im, ((taille[0] - im.width) // 2, (taille[1] - im.height) // 2))
        frames.append(toile.convert("RGB") if fmt == "GIF" else toile)
    sig = generer_signature("ANIMATION")
    pil_fmt = "GIF" if fmt == "GIF" else "WEBP"
    meta, _signe = _meta_kwargs(pil_fmt, sig, None, False)
    out = _unique(dossier_sortie(Path(chemins[0]), params) / nom_final(nom_base or "animation", "." + pil_fmt.lower()))
    frames[0].save(out, format=pil_fmt, save_all=True, append_images=frames[1:], duration=duree_ms,
                   loop=max(0, _int(boucle, 0)), **meta)
    return True, f"{len(frames)} images, {duree_ms} ms chacune : {out.name}", str(out)


def creer_collage(chemins, colonnes=2, espace=8, couleur="#FFFFFF", cellule=600, fmt="JPG", qualite=90,
                  params=None, nom_base=None):
    """Grille de photos en une seule image. Retourne (ok, message, sortie)."""
    params = params or {}
    chemins = list(chemins)
    if len(chemins) < 2:
        return False, "Importez au moins 2 photos.", None
    if len(chemins) > 36:
        return False, "Maximum 36 photos.", None
    cols = max(1, min(_int(colonnes, 2), len(chemins)))
    rows = int(math.ceil(len(chemins) / cols))
    cell = max(100, min(1200, _int(cellule, 600)))
    esp = max(0, min(100, _int(espace, 8)))
    toile = Image.new("RGB", (cols * cell + (cols + 1) * esp, rows * cell + (rows + 1) * esp), hex_vers_rgb(couleur))
    for i, c in enumerate(chemins):
        im, _ = charger_ou_reparer_image(c, params.get("reparation_auto_images", True))
        im = ImageOps.fit(im.convert("RGB"), (cell, cell), Image.Resampling.LANCZOS)
        toile.paste(im, (esp + (i % cols) * (cell + esp), esp + (i // cols) * (cell + esp)))
    fmt = fmt.upper()
    pil_fmt = ext_pil_pour_format(fmt)
    cfg = {"qualite": qualite, "supprimer_exif": True}
    octets, signe = encoder_image(toile, pil_fmt, cfg, generer_signature("COLLAGE"), None)
    out = _unique(dossier_sortie(Path(chemins[0]), params) / nom_final(nom_base or "collage", _ext_pour(fmt)))
    out.write_bytes(octets)
    return True, f"Collage {cols}x{rows} ({toile.width}x{toile.height} px) : {out.name}", str(out)

# --------------------------------------------------------------------------- mode scanner

def _diviser_par_fond(gris, fond):
    """gris * 255 / fond, sans ImageMath (absent des Pillow récents)."""
    try:
        from PIL import ImageMath
        evaluer = getattr(ImageMath, "unsafe_eval", None) or ImageMath.eval
        return evaluer("convert(min(255, a * 255 / (b + 1)), 'L')", a=gris, b=fond)
    except Exception:
        # repli : soustraction (fond - gris) = quantité d'encre, puis inversion
        encre = ImageChops.subtract(fond, gris).point(lambda v: min(255, int(v * 1.15)))
        return ImageChops.invert(encre)


def _normaliser_eclairage(gris):
    """Retire les ombres en divisant l'image par une estimation floue du fond."""
    try:
        from PIL import ImageMath
        rayon = max(15, min(gris.size) // 40)
        fond = gris.filter(ImageFilter.GaussianBlur(radius=rayon))
        # min(255, ...) évite les pixels brûlés ; +1 évite la division par zéro
        return _diviser_par_fond(gris, fond)
    except Exception:
        return gris


def ameliorer_document(im, niveaux_gris=True, contraste=1.4,
                       retirer_ombres=True, nettete=True):
    """Effet scanner : blanchit le fond, renforce le texte, retire les ombres.

    - niveaux_gris : texte noir sur fond blanc (idéal pour un document imprimé)
    - contraste : facteur 1.0 = neutre, 2.5 = très contrasté
    - retirer_ombres : normalise l'éclairage inégal d'une photo prise à la main
    - nettete : accentue les contours du texte
    """
    rgb = im.convert("RGB")

    # 1) Correction de la dominante de couleur canal par canal
    r, g, b = rgb.split()
    rgb = Image.merge("RGB", (
        ImageOps.autocontrast(r, cutoff=1),
        ImageOps.autocontrast(g, cutoff=1),
        ImageOps.autocontrast(b, cutoff=1),
    ))

    gris = ImageOps.grayscale(rgb)

    # 2) Suppression des ombres / éclairage inégal
    if retirer_ombres:
        gris = _normaliser_eclairage(gris)

    # 3) Choix du rendu final
    if niveaux_gris:
        resultat = gris
    else:
        # Garde un peu de couleur (15 % de l'original mélangé au gris)
        resultat = Image.blend(gris.convert("RGB"), rgb, 0.15)

    # 4) Contraste et netteté
    if contraste and abs(contraste - 1.0) > 0.01:
        resultat = ImageEnhance.Contrast(resultat).enhance(contraste)
    if nettete:
        resultat = resultat.filter(ImageFilter.UnsharpMask(radius=1.2, percent=140, threshold=2))

    return resultat


# --------------------------------------------------------------------------- Scanner Pro

def scanner_document_parfait(im, mode_noir_blanc=True, retirer_ombres=True, supprimer_taches=True):
    """
    Transforme une photo de document en une copie parfaite (effet scanner professionnel).
    - mode_noir_blanc : Force le texte en noir pur et le fond en blanc pur.
    - retirer_ombres : Divise l'image par une version floue d'elle-même pour annuler l'éclairage inégal.
    - supprimer_taches : Applique un filtre médian pour enlever les petits points noirs (poussière, encre).
    """
    rgb = im.convert("RGB")
    gris = ImageOps.grayscale(rgb)
    
    # 1. Correction de l'éclairage (Retirer les ombres de la main / du téléphone)
    if retirer_ombres:
        fond = gris.filter(ImageFilter.GaussianBlur(radius=40))
        try:
            # pixel_original / fond_flou * 255 (normalise le blanc)
            gris = _diviser_par_fond(gris, fond)
        except Exception:
            pass # on continue avec l'image d'origine

    # 2. Binarisation (Rendre le fond 100% blanc et le texte 100% noir)
    if mode_noir_blanc:
        # On augmente fortement le contraste avant de trancher
        gris = ImageEnhance.Contrast(gris).enhance(1.8)
        # Seuil : tout ce qui est plus sombre que 140 devient noir (0), le reste blanc (255)
        gris = gris.point(lambda x: 255 if x > 140 else 0)

    # 3. Suppression des taches / bruits
    if supprimer_taches:
        gris = gris.filter(ImageFilter.MedianFilter(size=3))

    # 4. Netteté du texte
    gris = gris.filter(ImageFilter.UnsharpMask(radius=1.5, percent=150, threshold=2))

    return gris.convert("RGB")


def photos_scannees_vers_pdf(fichiers, options_scan, params, nom="document_scanne"):
    """Crée un PDF propre et signé KoraStudio à partir de photos scannées."""
    try:
        from fpdf import FPDF
    except ImportError:
        raise ImportError("Module fpdf2 requis pour créer un PDF (pip install fpdf2)")

    signature = generer_signature("SCAN")
    
    # Dossier de destination
    dossier = Path(params.get("dossier_export") or "")
    if not (dossier.is_dir() and os.access(dossier, os.W_OK)):
        dossier = Path(fichiers[0]).parent
    sortie = _unique(dossier / nom_final(nom, ".pdf"))

    # Initialisation du PDF avec signature
    pdf = FPDF(unit="pt", format="A4")
    pdf.set_auto_page_break(False)
    pdf.set_creator(f"KoraStudio v{OMNIMATH_META['version']} (OmniMath)")
    pdf.set_producer(f"KoraStudio v{OMNIMATH_META['version']}")
    pdf.set_subject(signature)
    pdf.set_keywords(f"KoraStudio,{signature}")
    pdf.set_title(nom)

    pages = 0
    for chemin in fichiers:
        try:
            # Charge et corrige l'orientation EXIF
            im, _ = charger_ou_reparer_image(chemin, True)
        except Exception as e:
            enregistrer_log(f"SCAN PDF ECHEC {Path(chemin).name} : {e}")
            continue

        # Application du traitement Scanner
        if options_scan.get("actif"):
            im = scanner_document_parfait(
                im,
                mode_noir_blanc=options_scan.get("noir_blanc", True),
                retirer_ombres=options_scan.get("ombres", True),
                supprimer_taches=options_scan.get("taches", True)
            )

        # Conversion en JPEG pour le PDF
        tampon = BytesIO()
        im.save(tampon, format="JPEG", quality=90, optimize=True)
        tampon.seek(0)

        # Centrage sur page A4
        pdf.add_page()
        page_w, page_h = 595, 842  # A4 en points
        img_w, img_h = im.size
        ratio = min(page_w / img_w, page_h / img_h) * 0.95 # 95% pour laisser une marge
        w, h = img_w * ratio, img_h * ratio
        pdf.image(tampon, x=(page_w - w) / 2, y=(page_h - h) / 2, w=w, h=h, type="JPEG")
        pages += 1

    if pages == 0:
        raise ValueError("Aucune image valide à inclure dans le PDF")

    pdf.output(str(sortie))
    enregistrer_log(f"SCAN->PDF {pages} page(s) -> {sortie} | {signature}")
    return str(sortie), signature