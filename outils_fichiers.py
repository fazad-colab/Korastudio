"""Réparer / convertir / alléger un fichier, par catégorie (photo, audio, vidéo, document).

Chaque fonction retourne (ok, message, chemin_sortie_ou_None) et ne modifie JAMAIS le fichier d'origine.
Rien n'est promis quand l'outil manque (FFmpeg absent, format non géré) : le message le dit clairement.
"""
import html as _html
import re
import shutil
import subprocess
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

import formats_fichiers as FF
import moteur_korastudio as M

FORMATS_SORTIE = {
    "image": ["JPG", "PNG", "WEBP", "BMP", "TIFF", "GIF", "ICO", "PDF"],
    "audio": ["MP3", "M4A", "AAC", "OGG", "FLAC", "WAV"],
    "video": ["MP4", "MKV", "AVI", "MOV", "TS", "FLV", "3GP"],
    "document": ["PDF", "TXT", "HTML"],
}
_PIL = {"JPG": ("JPEG", ".jpg"), "PNG": ("PNG", ".png"), "WEBP": ("WEBP", ".webp"), "BMP": ("BMP", ".bmp"),
        "TIFF": ("TIFF", ".tif"), "GIF": ("GIF", ".gif"), "ICO": ("ICO", ".ico"), "PDF": ("PDF", ".pdf")}


def _sortie(src, ext, params, suffixe=""):
    p = Path(src)
    return M._unique(M.dossier_sortie(p, params) / M.nom_final(p.stem + suffixe, ext))


def _ffmpeg():
    return M._programme("ffmpeg")


def _sans_ffmpeg():
    return (False, "Cet outil demande FFmpeg, absent de cet appareil (disponible dans l'application installée).", None)


# ------------------------------------------------------------------ images
def _ouvrir_image(chemin):
    im, _etat = M.charger_ou_reparer_image(chemin, True)
    return im


def convertir_image(chemin, fmt, params=None, qualite=92):
    fmt = fmt.upper()
    if fmt not in _PIL:
        return False, f"Format {fmt} non géré.", None
    if FF.extension(chemin) in ("svg", "svgz"):
        return False, "Les images SVG se lisent, mais ne se convertissent pas ici.", None
    try:
        im = _ouvrir_image(chemin)
        pil_fmt, ext = _PIL[fmt]
        if pil_fmt in ("JPEG", "BMP", "PDF") and im.mode != "RGB":
            fond = Image.new("RGB", im.size, (255, 255, 255))
            fond.paste(im.convert("RGBA"), mask=im.convert("RGBA").split()[-1])
            im = fond
        if pil_fmt == "ICO":
            im.thumbnail((256, 256))
        out = _sortie(chemin, ext, params)
        kw = {"quality": qualite} if pil_fmt in ("JPEG", "WEBP") else {}
        if pil_fmt == "PDF":
            kw["resolution"] = 150.0
        im.save(out, pil_fmt, **kw)
        return True, f"Converti en {fmt} : {out.name}", str(out)
    except Exception as e:
        return False, f"Conversion impossible : {e}", None


def alleger_image(chemin, params=None, cote_max=1920, qualite=72):
    try:
        im = _ouvrir_image(chemin)
        im.thumbnail((cote_max, cote_max))
        if im.mode != "RGB":
            im = im.convert("RGB")
        out = _sortie(chemin, ".jpg", params, "_leger")
        im.save(out, "JPEG", quality=qualite, optimize=True)
        avant, apres = Path(chemin).stat().st_size, out.stat().st_size
        if apres >= avant:
            out.unlink()
            return False, "Cette image est déjà légère : rien à gagner.", None
        return True, f"Allégée : {FF.taille_lisible(avant)} → {FF.taille_lisible(apres)}", str(out)
    except Exception as e:
        return False, f"Allègement impossible : {e}", None


def reparer_photo(chemin, params=None):
    try:
        msg, out, _sig = M.reparer_image(chemin, params or {})
        return True, msg, out
    except Exception as e:
        return False, f"Irrécupérable : {e}", None


# ------------------------------------------------------------------ audio / vidéo
def _lancer(cmd):
    ok, err = M._lancer_ffmpeg(cmd)
    return ok, err


def convertir_media(chemin, fmt, params=None):
    type_ = FF.type_de(chemin)
    audio_cible = fmt.upper() in M.FORMATS_AUDIO
    if type_ == "audio" and not audio_cible:
        return False, "Un fichier audio ne peut pas devenir une vidéo.", None
    mode = "AUDIO_TO_AUDIO" if type_ == "audio" else ("VIDEO_TO_AUDIO" if audio_cible else "VIDEO_TO_VIDEO")
    dossier = M.dossier_sortie(Path(chemin), params)
    avant = {f.name for f in dossier.iterdir()} if dossier.is_dir() else set()
    try:
        ok, msg = M.convertir_media_hors_ligne(chemin, mode, fmt, params)
    except Exception as e:
        return False, f"Conversion impossible : {e}", None
    out = None
    if ok:
        nouveaux = [f for f in dossier.iterdir() if f.name not in avant]
        out = str(max(nouveaux, key=lambda f: f.stat().st_mtime)) if nouveaux else None
    return ok, msg, out


def alleger_media(chemin, params=None):
    ff = _ffmpeg()
    if not ff:
        return _sans_ffmpeg()
    type_ = FF.type_de(chemin)
    if type_ == "audio":
        out = _sortie(chemin, ".m4a", params, "_leger")
        cmd = [ff, "-y", "-i", str(chemin), "-vn", "-c:a", "aac", "-b:a", "64k", str(out)]
    else:
        out = _sortie(chemin, ".mp4", params, "_leger")
        cmd = [ff, "-y", "-i", str(chemin), "-vf", "scale='min(854,iw)':-2", "-c:v", "mpeg4", "-q:v", "7",
               "-c:a", "aac", "-b:a", "64k", str(out)]
    ok, err = _lancer(cmd)
    if not ok or not out.exists():
        return False, "Allègement refusé : " + (err.strip().splitlines() or ["format non géré"])[-1][:160], None
    avant, apres = Path(chemin).stat().st_size, out.stat().st_size
    return True, f"Allégé : {FF.taille_lisible(avant)} → {FF.taille_lisible(apres)}", str(out)


def reparer_media(chemin, params=None):
    ff = _ffmpeg()
    if not ff:
        return _sans_ffmpeg()
    p = Path(chemin)
    ext = p.suffix or (".m4a" if FF.type_de(p) == "audio" else ".mp4")
    out = _sortie(chemin, ext, params, "_repare")
    essais = [
        [ff, "-y", "-err_detect", "ignore_err", "-fflags", "+genpts+discardcorrupt", "-i", str(p), "-c", "copy", str(out)],
        [ff, "-y", "-err_detect", "ignore_err", "-i", str(p)] + (["-vn"] if FF.type_de(p) == "audio" else []) + [str(out)],
    ]
    for cmd in essais:
        ok, _err = _lancer(cmd)
        if ok and out.exists() and out.stat().st_size > 0:
            return True, "Fichier reconstruit (parties illisibles ignorées).", str(out)
        out.unlink(missing_ok=True)
    return False, "Irrécupérable : FFmpeg ne trouve aucune donnée lisible.", None


# ------------------------------------------------------------------ documents
def _xml_vers_texte(xml):
    xml = re.sub(r"</(w:p|text:p|text:h|a:p|p|div|row|si|c)>", "\n", xml)
    xml = re.sub(r"<(w:tab|text:tab)[^>]*/>", "\t", xml)
    xml = re.sub(r"<[^>]+>", "", xml)
    return _html.unescape(xml)


def texte_du_document(chemin, max_car=60000):
    """Texte lisible d'un document (txt, code, html, rtf, docx, odt, pptx, xlsx, epub...) ou None."""
    ext, p = FF.extension(chemin), Path(chemin)
    try:
        if ext in FF.TEXTE_LISIBLE:
            brut = p.read_bytes()[: max_car * 4]
            for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
                try:
                    t = brut.decode(enc)
                    break
                except Exception:
                    continue
            if ext in ("html", "htm", "xhtml"):
                t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
                t = _html.unescape(re.sub(r"<[^>]+>", " ", t))
                t = re.sub(r"[ \t]+", " ", t)
            return t[:max_car]
        if ext == "rtf":
            t = p.read_bytes().decode("latin-1")
            t = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", "replace"), t)
            t = re.sub(r"\\par[d]?", "\n", t)
            t = re.sub(r"\{\\\*[^{}]*\}|\\[a-z]+-?\d* ?|[{}]", "", t)
            return t.strip()[:max_car]
        if zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                noms = z.namelist()
                if ext in ("docx", "docm", "dotx", "dotm"):
                    cibles = ["word/document.xml"]
                elif ext in ("odt", "ott", "ods", "odp", "odg", "ots", "otp"):
                    cibles = ["content.xml"]
                elif ext in ("pptx", "pptm", "ppsx", "potx"):
                    cibles = sorted((n for n in noms if re.match(r"ppt/slides/slide\d+\.xml", n)),
                                    key=lambda n: int(re.findall(r"\d+", n)[0]))
                elif ext in ("xlsx", "xlsm", "xltx"):
                    cibles = [n for n in ("xl/sharedStrings.xml",) if n in noms]
                elif ext in ("epub", "fb2", "xps", "oxps", "cbz"):
                    cibles = [n for n in noms if n.lower().endswith((".xhtml", ".html", ".htm"))]
                else:
                    return None
                t = "\n".join(_xml_vers_texte(z.read(n).decode("utf-8", "replace")) for n in cibles if n in noms)
                return t.strip()[:max_car] or None
        if ext == "fb2":
            return _xml_vers_texte(p.read_text(encoding="utf-8", errors="replace"))[:max_car]
    except Exception:
        return None
    return None


def convertir_document(chemin, fmt, params=None):
    fmt = fmt.upper()
    texte = texte_du_document(chemin, max_car=400000)
    if texte is None:
        return False, f"Le contenu de .{FF.extension(chemin)} ne peut pas être lu ici (PDF, images, formats fermés).", None
    p = Path(chemin)
    try:
        if fmt == "TXT":
            out = _sortie(chemin, ".txt", params)
            out.write_text(texte, encoding="utf-8")
        elif fmt == "HTML":
            out = _sortie(chemin, ".html", params)
            out.write_text("<!doctype html><meta charset='utf-8'><title>" + _html.escape(p.stem) + "</title><pre>" +
                           _html.escape(texte) + "</pre>", encoding="utf-8")
        elif fmt == "PDF":
            from maths_manuscrit import trouver_police
            police = trouver_police("sans")
            nom = M.nettoyer_nom(p.stem)
            chemin_pdf, _sig = M.exporter_pdf_notes(p.stem, texte, nom, 12, params, police, False, None)
            out = Path(chemin_pdf)
        else:
            return False, f"Format {fmt} non géré.", None
        return True, f"Converti en {fmt} : {out.name}", str(out)
    except Exception as e:
        return False, f"Conversion impossible : {e}", None


def reparer_document(chemin, params=None):
    p = Path(chemin)
    ext = FF.extension(p)
    try:
        brut = p.read_bytes()
        if ext == "pdf":
            debut = brut.find(b"%PDF-")
            fin = brut.rfind(b"%%EOF")
            if debut < 0:
                return False, "Aucun en-tête PDF : fichier irrécupérable.", None
            if fin < 0:
                return False, "Fin du PDF absente : le fichier est tronqué, la suite est perdue.", None
            propre = brut[debut: fin + 5] + b"\n"
            if propre == brut:
                return False, "Aucun défaut simple détecté dans ce PDF.", None
            out = _sortie(chemin, ".pdf", params, "_repare")
            out.write_bytes(propre)
            return True, "Octets parasites retirés avant/après le PDF.", str(out)
        if ext in ("docx", "xlsx", "pptx", "odt", "ods", "odp", "epub", "zip", "docm", "xlsm", "pptm", "cbz"):
            sauves, perdus = 0, 0
            out = _sortie(chemin, p.suffix, params, "_repare")
            with zipfile.ZipFile(BytesIO(brut)) if zipfile.is_zipfile(BytesIO(brut)) else _ZipMaison(brut) as zin, \
                    zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    try:
                        zout.writestr(info.filename, zin.read(info.filename))
                        sauves += 1
                    except Exception:
                        perdus += 1
            if not sauves:
                out.unlink(missing_ok=True)
                return False, "Aucune partie lisible dans l'archive.", None
            return True, f"{sauves} partie(s) récupérée(s), {perdus} perdue(s).", str(out)
        if ext in FF.TEXTE_LISIBLE or ext == "rtf":
            t = texte_du_document(chemin, max_car=10 ** 7) or ""
            out = _sortie(chemin, p.suffix, params, "_repare")
            out.write_text(t.replace("\x00", ""), encoding="utf-8")
            return True, "Texte ré-encodé en UTF-8, caractères nuls retirés.", str(out)
        return False, "Pas de réparation possible pour ce format.", None
    except Exception as e:
        return False, f"Réparation impossible : {e}", None


class _ZipMaison:
    """Lecture tolérante d'un zip abîmé : parcourt les en-têtes locaux sans lire l'annuaire final."""

    def __init__(self, brut):
        self.parts = []
        i = 0
        import struct
        import zlib
        while True:
            i = brut.find(b"PK\x03\x04", i)
            if i < 0 or i + 30 > len(brut):
                break
            try:
                _v, _f, meth, _t, _d, _crc, csize, _usize, nl, el = struct.unpack("<HHHHHIIIHH", brut[i + 4:i + 30])
                nom = brut[i + 30:i + 30 + nl].decode("utf-8", "replace")
                debut = i + 30 + nl + el
                data = brut[debut:debut + csize]
                if meth == 8:
                    data = zlib.decompressobj(-15).decompress(data)
                elif meth != 0:
                    raise ValueError
                self.parts.append((nom, data))
                i = debut + max(csize, 1)
            except Exception:
                i += 4

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def infolist(self):
        return [type("I", (), {"filename": n})() for n, _ in self.parts if not n.endswith("/")]

    def read(self, nom):
        return next(d for n, d in self.parts if n == nom)


def alleger_document(chemin, params=None):
    p = Path(chemin)
    ext = FF.extension(p)
    if ext not in ("docx", "xlsx", "pptx", "odt", "ods", "odp", "epub", "docm", "xlsm", "pptm", "zip"):
        return False, "L'allègement des documents marche pour Word, Excel, PowerPoint, OpenDocument et EPUB.", None
    try:
        out = _sortie(chemin, p.suffix, params, "_leger")
        with zipfile.ZipFile(p) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename.lower().endswith((".jpg", ".jpeg", ".png")) and len(data) > 60000:
                    try:
                        im = Image.open(BytesIO(data))
                        im.load()
                        im.thumbnail((1600, 1600))
                        tampon = BytesIO()
                        if info.filename.lower().endswith(".png"):
                            im.save(tampon, "PNG", optimize=True)
                        else:
                            im.convert("RGB").save(tampon, "JPEG", quality=72, optimize=True)
                        if len(tampon.getvalue()) < len(data):
                            data = tampon.getvalue()
                    except Exception:
                        pass
                zout.writestr(info.filename, data)
        avant, apres = p.stat().st_size, out.stat().st_size
        if apres >= avant * 0.98:
            out.unlink()
            return False, "Ce document est déjà compact : rien à gagner.", None
        return True, f"Allégé : {FF.taille_lisible(avant)} → {FF.taille_lisible(apres)}", str(out)
    except Exception as e:
        return False, f"Allègement impossible : {e}", None


# ------------------------------------------------------------------ point d'entrée unique
def action(type_, nom_action, chemin, fmt=None, params=None):
    """nom_action : 'reparer' | 'convertir' | 'alleger'."""
    if type_ == "image":
        return {"reparer": lambda: reparer_photo(chemin, params), "alleger": lambda: alleger_image(chemin, params),
                "convertir": lambda: convertir_image(chemin, fmt or "JPG", params)}[nom_action]()
    if type_ in ("audio", "video"):
        return {"reparer": lambda: reparer_media(chemin, params), "alleger": lambda: alleger_media(chemin, params),
                "convertir": lambda: convertir_media(chemin, fmt or "MP4", params)}[nom_action]()
    return {"reparer": lambda: reparer_document(chemin, params), "alleger": lambda: alleger_document(chemin, params),
            "convertir": lambda: convertir_document(chemin, fmt or "PDF", params)}[nom_action]()


# ------------------------------------------------------------------ convertisseur (comme SHAREit)
def images_vers_pdf(chemins, params=None, nom=None):
    """Plusieurs images -> UN PDF (une image par page). Retourne (ok, message, chemin)."""
    pages = []
    try:
        for c in chemins:
            im = _ouvrir_image(c)
            if im.mode != "RGB":
                fond = Image.new("RGB", im.size, (255, 255, 255))
                rgba = im.convert("RGBA")
                fond.paste(rgba, mask=rgba.split()[-1])
                im = fond
            pages.append(im)
        if not pages:
            return False, "Aucune image choisie.", None
        base = nom or (Path(chemins[0]).stem + ("_et_autres" if len(chemins) > 1 else ""))
        out = _sortie(chemins[0], ".pdf", params, "")
        out = M._unique(out.with_name(M.nom_final(base, ".pdf")))
        pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=150.0)
        return True, f"PDF créé ({len(pages)} page(s)) : {out.name}", str(out)
    except Exception as e:
        return False, f"Création du PDF impossible : {e}", None


def pdf_vers_images(chemin, params=None, progres=None, largeur=1600, format_="JPG"):
    """Chaque page d'un PDF -> une image, rangées dans un dossier « <nom du pdf> ». Retourne (ok, message, dossier)."""
    p = Path(chemin)
    rendre = None
    try:
        from ui_apercu import _rendre_pdf_android
        _rendre_pdf_android(str(p), 0, 200)                      # test : le moteur d'Android est-il disponible ?
        rendre = lambda i: _rendre_pdf_android(str(p), i, largeur)  # noqa: E731
    except Exception:
        try:
            import pymupdf as fitz  # type: ignore
        except Exception:
            try:
                import fitz  # type: ignore
            except Exception:
                return False, "La conversion de PDF en images est disponible sur le téléphone Android.", None
        doc = fitz.open(str(p))

        def rendre(i):
            pix = doc[i].get_pixmap(dpi=150)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples), len(doc)
    try:
        _im, total = rendre(0)
        dossier = M._unique(M.dossier_sortie(p, params) / M.nettoyer_nom(p.stem))
        dossier.mkdir(parents=True, exist_ok=True)
        ext, fmt = (".png", "PNG") if format_.upper() == "PNG" else (".jpg", "JPEG")
        for i in range(total):
            im, _n = rendre(i)
            im.save(dossier / f"page_{i + 1:03d}{ext}", fmt, **({"quality": 90} if fmt == "JPEG" else {}))
            if progres:
                progres(i + 1, total)
        return True, f"{total} image(s) enregistrée(s) dans {dossier.name}", str(dossier)
    except Exception as e:
        return False, f"Conversion impossible : {e}", None


# ------------------------------------------------------------------ lecture de tout document
def _decoder(brut):
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return brut.decode(enc)
        except Exception:
            continue
    return brut.decode("utf-8", "replace")


def _ressemble_a_du_texte(brut):
    """Un fichier de format inconnu est du texte s'il ne contient pas d'octet nul et presque que des caractères imprimables."""
    if not brut:
        return True
    if b"\x00" in brut[:8192]:
        return False
    echantillon = _decoder(brut[:8192])
    imprimables = sum(c.isprintable() or c in "\n\r\t" for c in echantillon)
    return imprimables / max(len(echantillon), 1) > 0.92


def lire_pour_affichage(chemin, max_octets=1_500_000):
    """Contenu d'un fichier prêt à être affiché : {"genre", "texte", "format", "info"}.

    genre : « code » (police fixe, numéros de ligne), « texte », « tableau », « archive », « pdf », « binaire »."""
    p = Path(chemin)
    ext = FF.extension(p)
    try:
        taille = p.stat().st_size
    except OSError as e:
        return {"genre": "binaire", "texte": "", "format": ext, "info": f"Fichier illisible : {e}"}
    suite = f"\n\n… fichier tronqué : {FF.taille_lisible(max_octets)} affichés sur {FF.taille_lisible(taille)}." \
        if taille > max_octets else ""
    try:
        if ext == "pdf":
            return {"genre": "pdf", "texte": "", "format": "pdf", "info": ""}
        if ext in ("zip", "apk", "jar", "cbz") and zipfile.is_zipfile(p):
            with zipfile.ZipFile(p) as z:
                lignes = [f"{i.file_size:>12,d}  {i.filename}".replace(",", " ") for i in z.infolist()[:2000]]
            return {"genre": "archive", "texte": f"{len(lignes)} élément(s)\n\n" + "\n".join(lignes), "format": ext,
                    "info": ""}
        import lecteur_office
        if ext in lecteur_office.EXTENSIONS:
            t = lecteur_office.lire(p, ext)
            if t:
                return {"genre": "texte", "texte": t[:400000], "format": ext, "info": ""}
            if ext in ("doc", "wps", "wpt", "xls", "et", "ppt", "pps", "dps"):
                return {"genre": "binaire", "texte": "", "format": ext,
                        "info": f"Ancien format .{ext} : ouvrez-le avec une autre application."}
        if ext in ("odt", "ods", "odp", "epub", "rtf", "fb2"):
            t = texte_du_document(chemin, max_car=400000)
            if t:
                return {"genre": "texte", "texte": t, "format": ext, "info": ""}
        brut = p.read_bytes() if taille <= max_octets else p.open("rb").read(max_octets)
        if ext in FF.TEXTE_LISIBLE or ext in ("md", "markdown", "csv", "tsv") or _ressemble_a_du_texte(brut):
            t = _decoder(brut).replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
            genre = "code"
            if ext in ("json", "geojson", "jsonl") and taille <= max_octets:
                try:
                    import json
                    t = json.dumps(json.loads(t), ensure_ascii=False, indent=2)
                except Exception:
                    pass
            elif ext in ("xml", "xsl", "xslt", "svg", "kml", "gpx", "rss", "atom", "opml") and taille <= 600_000:
                try:
                    from xml.dom import minidom
                    t = "\n".join(l for l in minidom.parseString(t.encode("utf-8")).toprettyxml(indent="  ").split("\n")
                                  if l.strip())
                except Exception:
                    pass
            elif ext in ("csv", "tsv"):
                import csv
                import io
                sep = "\t" if ext == "tsv" else (";" if t.count(";") > t.count(",") else ",")
                lignes = list(csv.reader(io.StringIO(t), delimiter=sep))[:3000]
                if lignes:
                    n = max(len(l) for l in lignes)
                    largeurs = [min(28, max((len(l[i]) if i < len(l) else 0) for l in lignes[:300])) for i in range(n)]
                    t = "\n".join("  ".join((l[i] if i < len(l) else "")[:28].ljust(largeurs[i]) for i in range(n)).rstrip()
                                  for l in lignes)
                    genre = "tableau"
            elif ext in ("html", "htm", "xhtml", "mhtml", "mht"):
                genre = "html"
            elif ext in ("txt", "text", "md", "markdown", "log", "nfo", "diz", "rst", "srt", "vtt", "lrc"):
                genre = "texte"
            return {"genre": genre, "texte": t + suite, "format": ext, "info": ""}
    except Exception as e:
        return {"genre": "binaire", "texte": "", "format": ext, "info": f"Lecture impossible : {e}"}
    return {"genre": "binaire", "texte": "", "format": ext,
            "info": f"Format .{ext or '?'} non lisible ici ({FF.taille_lisible(taille)})."}
