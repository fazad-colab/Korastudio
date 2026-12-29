"""Scanner fidèle KoraStudio : copie propre d'un document photographié.

Chaîne : redressement -> rognage de la page -> nettoyage en COULEUR (ombres, taches)
-> lecture du texte hors ligne (ML Kit sur Android, Tesseract sinon) -> reconstruction.

Mode « Texte retapé » : le texte d'origine est effacé de la page, puis réécrit en vrai texte
PDF à la même position, avec la couleur et la taille mesurées. Logos, images, tableaux et
mise en page restent ceux de la feuille. Les expressions mathématiques sont écrites en
symboles (jamais en LaTeX), à la main si une police manuscrite est installée.

100 % Pillow + fpdf2 : aucune dépendance supplémentaire obligatoire.
"""
import os
import re
import statistics
import tempfile
import time
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path

from PIL import (Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont,
                 ImageOps, ImageStat)

from maths_manuscrit import en_symboles, ligne_est_maths, police_couvre, police_pour_texte, trouver_police
from moteur_korastudio import (OMNIMATH_META, _diviser_par_fond, _unique, dossier_sortie, charger_ou_reparer_image, dossier_temp,
                               encoder_image, enregistrer_log, generer_signature, nom_final,
                               scanner_document_parfait)

MODES_SCAN = ["Copie fidèle (couleurs)", "Texte retapé (vrai PDF)", "Noir & blanc net", "Niveaux de gris",
              "Économie d'encre (impression)"]
SORTIES_SCAN = ["PDF", "Images PNG", "Texte (.txt)"]
PAGES_SCAN = ["A4", "Taille de la photo"]
POIDS_SCAN = ["Léger (WhatsApp)", "Normal", "Haute qualité", "Ultra léger (économie de données)"]
_POIDS = {POIDS_SCAN[0]: (1600, 68), POIDS_SCAN[1]: (2600, 88), POIDS_SCAN[2]: (3600, 93), POIDS_SCAN[3]: (1100, 52)}
POLICES_SCAN = ["Auto (sans-serif)", "Serif (Times)", "Machine à écrire"]
DESCRIPTIONS_MODES = {
    MODES_SCAN[0]: "Garde couleurs, logos et mise en page ; efface ombres et taches. Le PDF reste consultable.",
    MODES_SCAN[1]: "Réécrit le texte en vrai texte PDF, à la même place. Idéal pour réimprimer un sujet abîmé.",
    MODES_SCAN[2]: "Texte noir sur fond blanc pur : le plus économique en encre.",
    MODES_SCAN[3]: "Comme la copie fidèle, mais en niveaux de gris.",
    MODES_SCAN[4]: "Gris clair, fonds colorés effacés : le texte reste lisible et l'imprimante consomme peu d'encre.",
}


# --------------------------------------------------------------------------- utilitaires image

def _otsu(gris):
    h = gris.histogram()
    total = sum(h)
    somme = sum(i * h[i] for i in range(256))
    sb, wb, meilleur, seuil = 0.0, 0, -1.0, 128
    for t in range(256):
        wb += h[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * h[t]
        mb, mf = sb / wb, (somme - sb) / wf
        var = wb * wf * (mb - mf) ** 2
        if var > meilleur:
            meilleur, seuil = var, t
    return seuil


def _eclairage_normalise(gris):
    """Gris normalisé (fond blanc) pour analyser : fond estimé par dilatation puis flou."""
    petit = gris.resize((max(1, gris.width // 4), max(1, gris.height // 4)), Image.Resampling.BOX)
    fond = petit.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(3))
    fond = fond.resize(gris.size, Image.Resampling.BILINEAR)
    encre = ImageChops.subtract(fond, gris).point(lambda v: min(255, int(v * 1.3)))
    return ImageChops.invert(encre)


def _couleur_papier(im):
    """Couleur médiane du pourtour (pour remplir les coins après rotation)."""
    petit = im.convert("RGB")
    petit.thumbnail((120, 120))
    px = petit.load()
    w, h = petit.size
    bord = [px[x, 0] for x in range(w)] + [px[x, h - 1] for x in range(w)] + \
           [px[0, y] for y in range(h)] + [px[w - 1, y] for y in range(h)]
    return tuple(sorted(p[i] for p in bord)[len(bord) // 2] for i in range(3))


def angle_inclinaison(im, plage=6.0, pas=0.5):
    """Angle (degrés) qui remet les lignes de texte à l'horizontale, 0 si rien de net."""
    g = ImageOps.grayscale(im)
    g.thumbnail((520, 520))
    g = _eclairage_normalise(g)
    # zone centrale seulement : les bords (table, doigts, coins sombres) faussent la mesure
    mx, my = int(g.width * 0.14), int(g.height * 0.14)
    g = g.crop((mx, my, g.width - mx, g.height - my))
    seuil = _otsu(g)
    encre = g.point(lambda v: 255 if v < seuil else 0)
    if ImageStat.Stat(encre).mean[0] < 1.0:
        return 0.0
    scores = {}
    a = -plage
    while a <= plage + 1e-9:
        r = encre.rotate(a, resample=Image.Resampling.NEAREST)
        col = r.resize((1, r.height), Image.Resampling.BOX)
        scores[round(a, 2)] = ImageStat.Stat(col).var[0]
        a += pas
    meilleur = max(scores, key=scores.get)
    if scores[meilleur] < scores.get(0.0, 0) * 1.05 or abs(meilleur) < 0.3:
        return 0.0
    return meilleur


def redresser_page(im):
    ang = angle_inclinaison(im)
    if ang == 0.0:
        return im
    return im.convert("RGB").rotate(ang, resample=Image.Resampling.BICUBIC, expand=True,
                                    fillcolor=_couleur_papier(im))


def rogner_page(im):
    """Coupe le décor autour de la feuille quand celle-ci est nettement plus claire."""
    w, h = im.size
    g = ImageOps.grayscale(im)
    g.thumbnail((400, 400))
    sw, sh = g.size
    lisse = g.filter(ImageFilter.GaussianBlur(2))
    seuil = _otsu(lisse)
    masque = lisse.point(lambda v: 255 if v > seuil else 0).filter(ImageFilter.MinFilter(7))
    boite = masque.getbbox()
    if not boite:
        return im
    x1, y1, x2, y2 = boite
    aire = (x2 - x1) * (y2 - y1) / float(sw * sh)
    if aire < 0.25 or aire > 0.97:
        return im
    fx, fy = w / sw, h / sh
    mx, my = int(w * 0.01), int(h * 0.01)
    return im.crop((max(0, int(x1 * fx) - mx + 3 * int(fx)), max(0, int(y1 * fy) - my + 3 * int(fy)),
                    min(w, int(x2 * fx) + mx - 3 * int(fx)), min(h, int(y2 * fy) + my - 3 * int(fy))))


def nettoyer_couleur(im, ombres=True, taches=True, nettete=True):
    """Copie propre EN COULEUR : fond blanc, ombres et taches effacées, encre préservée."""
    rgb = im.convert("RGB")
    if ombres:
        canaux = []
        for c in rgb.split():
            petit = c.resize((max(1, c.width // 8), max(1, c.height // 8)), Image.Resampling.BOX)
            fond = petit.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(4))
            fond = fond.resize(c.size, Image.Resampling.BILINEAR)
            canaux.append(_diviser_par_fond(c, fond))  # encre / fond : garde la vraie teinte dans l'ombre
        rgb = Image.merge("RGB", canaux)
    blanc = 215 if taches else 238
    rgb = rgb.point(lambda v, b=blanc: 255 if v >= b else int(v * 255 / b))
    rgb = ImageOps.autocontrast(rgb, cutoff=0.3)
    if nettete:
        rgb = rgb.filter(ImageFilter.UnsharpMask(radius=1.1, percent=110, threshold=2))
    return rgb


def economie_encre(im, ombres=True, taches=True):
    """Version « à imprimer pas cher » : niveaux de gris, aplats clairs effacés, traits adoucis."""
    propre = nettoyer_couleur(im, ombres, taches, nettete=False)
    g = ImageOps.grayscale(propre)
    # tout ce qui est déjà clair (fonds colorés, cadres pâles) devient blanc ; le reste est éclairci
    g = g.point(lambda v: 255 if v >= 200 else int(255 - (255 - v) * 0.78))
    return g.filter(ImageFilter.UnsharpMask(radius=1.0, percent=90, threshold=3)).convert("RGB")


# --------------------------------------------------------------------------- lecture du texte (OCR hors ligne)

_OCR_CACHE = {}


def ocr_disponible():
    """Nom du moteur de lecture utilisable, ou None (résultat mémorisé : l'import de pytesseract est lent)."""
    if "moteur" in _OCR_CACHE and _OCR_CACHE["moteur"]:
        return _OCR_CACHE["moteur"]
    _OCR_CACHE["moteur"] = _chercher_moteur()
    return _OCR_CACHE["moteur"]


def _chercher_moteur():
    try:
        import compat_android
        compat_android.precharger_classes_java()  # sans effet dans un thread : voir compat_android
    except Exception:
        pass
    try:
        from jnius import autoclass  # type: ignore
        autoclass("com.google.mlkit.vision.text.TextRecognition")
        autoclass("com.google.mlkit.vision.text.latin.TextRecognizerOptions")
        return "ML Kit"
    except Exception:
        pass
    try:
        import pytesseract  # type: ignore
        pytesseract.get_tesseract_version()
        return "Tesseract"
    except Exception:
        return None


def _ocr_mlkit(im):
    try:
        return _ocr_mlkit_interne(im)
    except Exception as e:
        if "ClassNotFound" in str(e) or "NoClassDef" in str(e):
            raise RuntimeError("le module de lecture ML Kit n'est pas accessible depuis ce traitement "
                               "(mettez l'application à jour)") from e
        raise


def _extraire_lignes(res):
    lignes = []
    blocs = res.getTextBlocks()
    for i in range(blocs.size()):
        lg = blocs.get(i).getLines()
        for j in range(lg.size()):
            ligne = lg.get(j)
            r = ligne.getBoundingBox()
            texte = str(ligne.getText()).strip()
            if r is not None and texte and any(c.isalnum() for c in texte):
                lignes.append({"texte": texte, "boite": (int(r.left), int(r.top), int(r.right), int(r.bottom))})
    return lignes


def _ocr_mlkit_principal(chemin_jpg, fin):
    """TOUT l'accès Java se fait ici, dans le thread principal de Python.

    Dans un thread secondaire, Android ne retrouve pas les classes ML Kit de l'application
    (« Unable to found the class for ...TextRecognizerOptionsInterface »). On lance donc la lecture
    depuis le thread principal, puis on SURVEILLE la tâche sans l'attendre (l'écran reste fluide).
    fin(lignes, erreur) est appelée à la fin.
    """
    from jnius import autoclass  # type: ignore
    from kivy.clock import Clock
    bmp = reco = None

    def nettoyer():
        for obj, nom in ((bmp, "recycle"), (reco, "close")):
            if obj is not None:
                try:
                    getattr(obj, nom)()
                except Exception:
                    pass

    try:
        TextRecognition = autoclass("com.google.mlkit.vision.text.TextRecognition")
        Options = autoclass("com.google.mlkit.vision.text.latin.TextRecognizerOptions")
        InputImage = autoclass("com.google.mlkit.vision.common.InputImage")
        BitmapFactory = autoclass("android.graphics.BitmapFactory")
        bmp = BitmapFactory.decodeFile(str(chemin_jpg))
        if bmp is None:
            raise RuntimeError("image illisible")
        reco = TextRecognition.getClient(Options.DEFAULT_OPTIONS)
        tache = reco.process(InputImage.fromBitmap(bmp, 0))
    except Exception as e:
        nettoyer()
        fin(None, e)
        return
    debut = time.time()

    def surveiller(_dt):
        try:
            if tache.isComplete():
                if tache.isSuccessful():
                    lignes = _extraire_lignes(tache.getResult())
                    nettoyer()
                    fin(lignes, None)
                else:
                    err = tache.getException()
                    nettoyer()
                    fin(None, RuntimeError(str(err) if err is not None else "lecture refusée"))
                return False
            if time.time() - debut > 90:
                nettoyer()
                fin(None, TimeoutError("la lecture du texte a pris trop de temps"))
                return False
        except Exception as e:
            nettoyer()
            fin(None, e)
            return False
        return True
    Clock.schedule_interval(surveiller, 0.05)


def _ocr_mlkit_interne(im):
    import threading
    tmp = dossier_temp() / f"ocr_{uuid.uuid4().hex[:10]}.jpg"
    im.convert("RGB").save(tmp, format="JPEG", quality=92)
    resultat, termine = {}, threading.Event()

    def fin(lignes, erreur):
        resultat["lignes"], resultat["erreur"] = lignes, erreur
        termine.set()
    try:
        from kivy.clock import Clock
        if threading.current_thread() is threading.main_thread():   # appel direct depuis l'écran : on attend sur place
            from jnius import autoclass  # type: ignore
            TextRecognition = autoclass("com.google.mlkit.vision.text.TextRecognition")
            Options = autoclass("com.google.mlkit.vision.text.latin.TextRecognizerOptions")
            InputImage = autoclass("com.google.mlkit.vision.common.InputImage")
            Tasks = autoclass("com.google.android.gms.tasks.Tasks")
            bmp = autoclass("android.graphics.BitmapFactory").decodeFile(str(tmp))
            reco = TextRecognition.getClient(Options.DEFAULT_OPTIONS)
            try:
                return _extraire_lignes(getattr(Tasks, "await")(reco.process(InputImage.fromBitmap(bmp, 0))))
            finally:
                bmp.recycle()
                reco.close()
        Clock.schedule_once(lambda _dt: _ocr_mlkit_principal(tmp, fin), 0)
        if not termine.wait(120):
            raise TimeoutError("la lecture du texte n'a pas répondu")
        if resultat.get("erreur") is not None:
            raise resultat["erreur"]
        return resultat["lignes"]
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass


def _ocr_tesseract(im):
    import pytesseract  # type: ignore
    d = pytesseract.image_to_data(im.convert("RGB"), lang="fra+eng", output_type=pytesseract.Output.DICT)
    groupes = {}
    for i, mot in enumerate(d["text"]):
        mot = (mot or "").strip()
        if not mot:
            continue
        conf = float(d["conf"][i])
        # un mot peu sûr est gardé s'il contient de vraies lettres (mieux vaut un mot douteux qu'un mot perdu) ;
        # les symboles isolés (« @ | ») viennent presque toujours d'un logo ou d'un trait : on n'y touche pas
        if conf < 0 or (conf < 40 and sum(c.isalnum() for c in mot) < 3):
            continue
        cle = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        x, y, w, h = d["left"][i], d["top"][i], d["width"][i], d["height"][i]
        g = groupes.setdefault(cle, {"mots": [], "b": [x, y, x + w, y + h]})
        g["mots"].append(mot)
        g["b"] = [min(g["b"][0], x), min(g["b"][1], y), max(g["b"][2], x + w), max(g["b"][3], y + h)]
    return [{"texte": " ".join(g["mots"]), "boite": tuple(g["b"])} for g in groupes.values()
            if any(c.isalnum() for c in " ".join(g["mots"]))]


def lire_lignes(im, moteur=None):
    """Lignes de texte [{texte, boite=(g,h,d,b)}] triées de haut en bas. [] si aucun moteur."""
    moteur = moteur or ocr_disponible()
    if moteur == "ML Kit":
        lignes = _ocr_mlkit(im)
    elif moteur == "Tesseract":
        lignes = _ocr_tesseract(im)
    else:
        return []
    return sorted(lignes, key=lambda l: (l["boite"][1], l["boite"][0]))


# --------------------------------------------------------------------------- reconstruction

def _luminance(c):
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def _mesurer_ligne(im, boite):
    """(couleur_fond, couleur_encre) mesurées dans la boîte de la ligne."""
    x1, y1, x2, y2 = boite
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(im.width, x2), min(im.height, y2)
    if x2 - x1 < 2 or y2 - y1 < 2:
        return (255, 255, 255), (20, 20, 25)
    zone = im.crop((x1, y1, x2, y2)).convert("RGB")
    if zone.width * zone.height > 90_000:  # on ne réduit qu'en cas de très grande zone (les traits fins se diluent)
        zone.thumbnail((900, 100))
    px = sorted(zone.get_flattened_data() if hasattr(zone, "get_flattened_data") else zone.getdata(),
                key=_luminance)
    n = len(px)
    if n == 0:
        return (255, 255, 255), (0, 0, 0)
    clair = px[int(n * 0.4):]
    fond = tuple(sorted(p[i] for p in clair)[len(clair) // 2] for i in range(3))
    sombre = px[:max(1, int(n * 0.04))]
    encre = tuple(sorted(p[i] for p in sombre)[len(sombre) // 2] for i in range(3))
    if _luminance(fond) - _luminance(encre) < 40:  # trop peu de contraste : encre foncée par défaut
        encre = (20, 20, 25)
    return fond, encre


def _effacer_texte(im, lignes):
    """Efface l'encre dans chaque ligne en gardant le fond local (logos et cadres restent)."""
    out = im.convert("RGB").copy()
    for l in lignes:
        x1, y1, x2, y2 = l["boite"]
        p = max(2, (y2 - y1) // 8)
        b = (max(0, x1 - p), max(0, y1 - p), min(out.width, x2 + p), min(out.height, y2 + p))
        if b[2] - b[0] < 2 or b[3] - b[1] < 2:
            continue
        zone = out.crop(b)
        fond = l["fond"]
        diff = ImageChops.difference(zone, Image.new("RGB", zone.size, fond))
        r, g, bl = diff.split()
        masque = ImageChops.lighter(ImageChops.lighter(r, g), bl).point(lambda v: 255 if v > 38 else 0)
        masque = masque.filter(ImageFilter.MaxFilter(5))
        out.paste(Image.new("RGB", zone.size, fond), b[:2], masque)
    return out


def analyser_lignes(im, lignes, maths_manuscrit=True, im_mesure=None):
    """Ajoute à chaque ligne : fond, couleur, gras, maths, texte final."""
    if not lignes:
        return []
    hauteurs = [l["boite"][3] - l["boite"][1] for l in lignes]
    mediane = statistics.median(hauteurs)
    res = []
    for l in lignes:
        x1, y1, x2, y2 = l["boite"]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(im.width, x2), min(im.height, y2)
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        l = dict(l, boite=(x1, y1, x2, y2))
        fond, encre = _mesurer_ligne(im_mesure or im, l["boite"])
        h = y2 - y1
        maths = ligne_est_maths(l["texte"])
        texte_final = en_symboles(l["texte"]) if maths else l["texte"]
        res.append(dict(l, fond=fond, couleur=encre, gras=h > mediane * 1.3 and not maths,
                        maths=maths, manuscrit=bool(maths and maths_manuscrit),
                        texte_final=texte_final, fiable=_ligne_fiable(texte_final, x2 - x1, h)))
    _calculer_tailles(res)
    return res


def _ligne_fiable(texte, largeur, hauteur):
    """Vrai si le texte lu a une longueur plausible pour la boîte (≈ 0,5 hauteur par caractère).

    Une écriture à la main ou une photo floue donne des boîtes énormes pour quelques lettres : on ne retape pas
    ces lignes (l'image d'origine est conservée) plutôt que d'écrire de gros caractères illisibles."""
    n = len(texte.strip())
    if n < 4:
        return True
    attendu = n * 0.5 * max(hauteur, 1)
    return 0.6 <= attendu / max(largeur, 1) <= 1.7


def _calculer_tailles(lignes):
    """taille_px : hauteur de caractère maximale de chaque ligne, jamais plus que la hauteur typique de la page ni que
    l'interligne avec la ligne du dessus (sinon les lignes se chevauchent)."""
    if not lignes:
        return
    ref = statistics.median(l["boite"][3] - l["boite"][1] for l in lignes)
    for i, l in enumerate(lignes):
        x1, y1, x2, y2 = l["boite"]
        taille = min(0.9 * (y2 - y1), 0.9 * 1.25 * ref)
        for autre in lignes:
            if autre is l:
                continue
            ax1, ay1, ax2, ay2 = autre["boite"]
            recouvrement = min(x2, ax2) - max(x1, ax1)
            if ay2 < y2 and recouvrement > 0.3 * min(x2 - x1, ax2 - ax1):
                pas = y2 - ay2                      # distance entre les lignes de base
                if pas > 0:
                    taille = min(taille, 0.95 * pas)
        l["taille_px"] = max(6.0, taille)


_RE_JAMBAGES = re.compile(r"[gjpqyQ,;()\[\]{}/|√∫∑]")


def _decalage_base(texte, em):
    """Distance entre le bas de la boîte et la ligne de base (jambages : g, p, q, y...)."""
    return 0.2 * em if _RE_JAMBAGES.search(texte) else 0.0


def _chemin_police(genre_base, gras, police_choisie):
    famille = {"Serif (Times)": "serif", "Machine à écrire": "machine"}.get(police_choisie, "sans")
    if famille == "machine":
        return trouver_police("machine") or trouver_police("sans")
    if gras:
        return trouver_police(famille + "_gras") or trouver_police(famille)
    return trouver_police(famille)


def _tailles_finales(lignes, echelle, largeur_a, plafond_abs):
    """Taille de caractère de chaque ligne retapée, dans l'unité de sortie (points du PDF ou pixels de l'aperçu).

    • estimée d'après la LARGEUR du texte lu (fiable), bornée par la hauteur de la boîte ;
    • ramenée à ±12 % de la taille habituelle de la page (le texte d'une page est homogène ; titres en gras jusqu'à ×1,6) ;
    • jamais au-dessus de plafond_abs (une fraction de la hauteur de la page) : plus de caractères géants.
    largeur_a(ligne, taille) = largeur du texte à cette taille.
    """
    cand = {}
    for l in lignes:
        if not l.get("fiable", True):
            continue
        x1, y1, x2, y2 = l["boite"]
        th = min(l.get("taille_px", max(6, (y2 - y1) * 0.9)) * echelle, plafond_abs)
        w = largeur_a(l, th)
        ajuste = th * ((x2 - x1) * echelle) / w if w > 0 else th
        cand[id(l)] = (min(max(ajuste, 0.55 * th), 1.5 * th), th)
    if not cand:
        return {}
    mediane = statistics.median(v[0] for v in cand.values())
    out = {}
    for l in lignes:
        if id(l) not in cand:
            continue
        ajuste, th = cand[id(l)]
        haut = 1.6 if l.get("gras") else 1.12
        t = min(max(ajuste, 0.88 * mediane), haut * mediane, th * 1.5, plafond_abs)
        out[id(l)] = max(t, 4.0)
    return out


def rendre_apercu(fond, lignes, police_choisie="Auto (sans-serif)"):
    """Image de la page retapée (pour l'aperçu à l'écran). Les lignes douteuses gardent l'image d'origine."""
    out = fond.convert("RGB").copy()
    d = ImageDraw.Draw(out)
    cache = {}

    def chemin_de(l):
        chemin = None
        if l["manuscrit"]:
            man = trouver_police("manuscrit")
            chemin = man if man and police_couvre(man, l["texte_final"]) else None  # sinon carrés « □ »
        return chemin or _chemin_police("", l["gras"], police_choisie)

    def police_de(chemin, t):
        t = max(8, int(t))
        cle = (chemin, t)
        if cle not in cache:
            cache[cle] = ImageFont.truetype(chemin, t) if chemin else ImageFont.load_default(size=t)
        return cache[cle]

    def largeur_a(l, taille):
        return d.textlength(l["texte_final"], font=police_de(chemin_de(l), taille))

    tailles = _tailles_finales(lignes, 1.0, largeur_a, 0.03 * out.height)
    for l in lignes:
        if id(l) not in tailles:
            continue
        x1, y1, x2, y2 = l["boite"]
        try:
            chemin = chemin_de(l)
            taille = tailles[id(l)]
            largeur = d.textlength(l["texte_final"], font=police_de(chemin, taille))
            if largeur > (x2 - x1) > 0:        # trop large pour la ligne : on réduit, on ne déborde jamais
                taille = max(8, taille * (x2 - x1) / largeur)
            d.text((x1, y2 - _decalage_base(l["texte_final"], taille)), l["texte_final"],
                   font=police_de(chemin, taille), fill=l["couleur"], anchor="ls")
        except Exception:
            continue
    return out


def trouver_coins(im):
    """Coins de la feuille [(x,y)]x4 en proportions 0..1 (haut-gauche, haut-droite, bas-droite, bas-gauche).

    Retourne None si la feuille ne se distingue pas du décor.
    """
    g = ImageOps.grayscale(im)
    g.thumbnail((300, 300))
    sw, sh = g.size
    lisse = g.filter(ImageFilter.GaussianBlur(2))
    seuil = _otsu(lisse)
    masque = lisse.point(lambda v: 255 if v > seuil else 0).filter(ImageFilter.MinFilter(5))
    px = masque.load()
    pts = [(x, y) for y in range(0, sh, 2) for x in range(0, sw, 2) if px[x, y]]
    if len(pts) < 0.12 * (sw * sh) / 4:
        return None
    hg = min(pts, key=lambda p: p[0] + p[1])
    hd = max(pts, key=lambda p: p[0] - p[1])
    bd = max(pts, key=lambda p: p[0] + p[1])
    bg = min(pts, key=lambda p: p[0] - p[1])
    coins = [(hg[0] / sw, hg[1] / sh), (hd[0] / sw, hd[1] / sh), (bd[0] / sw, bd[1] / sh), (bg[0] / sw, bg[1] / sh)]
    # aire du quadrilatère (formule du lacet) : on refuse un cadrage absurde
    aire = abs(sum(coins[i][0] * coins[(i + 1) % 4][1] - coins[(i + 1) % 4][0] * coins[i][1] for i in range(4))) / 2
    return coins if 0.2 <= aire <= 0.995 else None


def _coefficients_perspective(sortie, entree):
    """Coefficients PIL (8) pour passer des points de sortie à ceux d'entrée (élimination de Gauss)."""
    a, b = [], []
    for (x, y), (u, v) in zip(sortie, entree):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    n = 8
    m = [a[i] + [b[i]] for i in range(n)]
    for i in range(n):
        piv = max(range(i, n), key=lambda r: abs(m[r][i]))
        if abs(m[piv][i]) < 1e-12:
            raise ValueError("coins alignés : cadrage impossible")
        m[i], m[piv] = m[piv], m[i]
        for r in range(n):
            if r != i:
                f = m[r][i] / m[i][i]
                m[r] = [m[r][c] - f * m[i][c] for c in range(n + 1)]
    return [m[i][n] / m[i][i] for i in range(n)]


def corriger_perspective(im, coins):
    """Remet la feuille à plat : coins en proportions 0..1, ordre HG, HD, BD, BG."""
    w, h = im.size
    c = [(x * w, y * h) for x, y in coins]
    dist = lambda p, q: ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) ** 0.5
    lw = int(max(dist(c[0], c[1]), dist(c[3], c[2])))
    lh = int(max(dist(c[0], c[3]), dist(c[1], c[2])))
    if lw < 50 or lh < 50:
        return im
    coef = _coefficients_perspective([(0, 0), (lw, 0), (lw, lh), (0, lh)], c)
    return im.convert("RGB").transform((lw, lh), Image.Transform.PERSPECTIVE, coef, Image.Resampling.BICUBIC,
                                       fillcolor=_couleur_papier(im))


def _tourner(im, opts, chemin):
    """Applique la rotation choisie page par page (0, 90, 180, 270 degrés dans le sens horaire)."""
    angle = int((opts.get("rotations") or {}).get(str(chemin), 0)) % 360
    if angle:
        im = im.rotate(-angle, expand=True)
    # perspective : coins choisis à la main pour cette page, sinon détection automatique si demandée
    coins = (opts.get("coins") or {}).get(str(chemin))
    if coins is None and opts.get("perspective"):
        coins = trouver_coins(im)
        if coins is not None:  # on ne touche pas une page déjà quasi droite
            ecart = max(abs(coins[0][0] - coins[3][0]), abs(coins[1][0] - coins[2][0]),
                        abs(coins[0][1] - coins[1][1]), abs(coins[3][1] - coins[2][1]))
            coins = coins if ecart > 0.03 else None
    if coins:
        try:
            im = corriger_perspective(im, coins)
        except Exception:
            pass
    return im


def preparer_page(im, opts, retour_mesure=False):
    """Redresse, rogne et nettoie une photo. Retourne l'image propre (mode selon opts).

    retour_mesure=True : retourne (image nette, image sans netteté) ; la 2e sert à mesurer les couleurs.
    """
    if im.width * im.height > 8_000_000:
        im = im.copy()
        im.thumbnail((3200, 3200), Image.Resampling.LANCZOS)
    im = im.convert("RGB")
    if opts.get("redresser", True):
        im = redresser_page(im)
    if opts.get("rogner", True):
        im = rogner_page(im)
    mode = opts.get("mode", MODES_SCAN[0])
    if mode == MODES_SCAN[2]:
        nb = scanner_document_parfait(im, True, opts.get("ombres", True), opts.get("taches", True))
        return (nb, nb) if retour_mesure else nb
    if mode == MODES_SCAN[4]:
        eco = economie_encre(im, opts.get("ombres", True), opts.get("taches", True))
        return (eco, eco) if retour_mesure else eco
    propre = nettoyer_couleur(im, opts.get("ombres", True), opts.get("taches", True), nettete=False)
    if mode == MODES_SCAN[3]:
        propre = ImageOps.grayscale(propre).convert("RGB")
    net = propre.filter(ImageFilter.UnsharpMask(radius=1.1, percent=110, threshold=2))
    return (net, propre) if retour_mesure else net


def apercu_scan(chemin, opts, params=None):
    """Aperçu de la première page (réduite pour rester rapide). Retourne une image PIL."""
    params = params or {}
    im, _ = charger_ou_reparer_image(chemin, params.get("reparation_auto_images", True))
    im = _tourner(im, opts, chemin).copy()
    im.thumbnail((1500, 1500), Image.Resampling.LANCZOS)
    page, mesure = preparer_page(im, opts, True)
    if opts.get("mode") == MODES_SCAN[1]:
        lignes = analyser_lignes(page, lire_lignes(page), opts.get("maths", True), mesure)
        if lignes:
            return rendre_apercu(_effacer_texte(page, [l for l in lignes if l.get("fiable", True)]), lignes,
                                 opts.get("police", POLICES_SCAN[0]))
    return page


# --------------------------------------------------------------------------- PDF

def _ajouter_polices(pdf, police_choisie):
    """Enregistre les polices dans le PDF. Retourne {clé: nom_de_famille}."""
    noms = {}
    for cle, chemin in (("n", _chemin_police("", False, police_choisie)),
                        ("g", _chemin_police("", True, police_choisie)),
                        ("m", trouver_police("manuscrit"))):
        if not chemin:
            continue
        try:
            fam = f"ks_{cle}"
            pdf.add_font(fam, "", chemin)
            noms[cle] = fam
        except Exception:
            pass
    return noms


def _jpeg(im, maxi=2600, q=88):
    """JPEG en mémoire pour le PDF (maxi = plus grand côté en pixels)."""
    im = im.convert("RGB")
    if max(im.size) > maxi:
        im = im.copy()
        im.thumbnail((maxi, maxi), Image.Resampling.LANCZOS)
    t = BytesIO()
    im.save(t, format="JPEG", quality=q, optimize=True)
    t.seek(0)
    return t


def _dimension_page(im, format_page):
    if format_page == "A4":
        return 595.28, 841.89
    return 595.28, 595.28 * im.height / im.width


def _poser_page(pdf, page_im, lignes, noms, format_page, retaper, texte_cache, poids=None):
    pw, ph = _dimension_page(page_im, format_page)
    pdf.add_page(format=(pw, ph))
    w, h = page_im.size
    s = min(pw / w, ph / h)
    ox, oy = (pw - w * s) / 2, (ph - h * s) / 2
    maxi, qualite = _POIDS.get(poids, _POIDS[POIDS_SCAN[1]])
    pdf.image(_jpeg(page_im, maxi, qualite), x=ox, y=oy, w=w * s, h=h * s, type="JPEG")
    if not lignes or "n" not in noms:
        return
    def largeur_a(l, taille):
        genre = "g" if (l["gras"] and "g" in noms) else "n"
        pdf.set_font(noms[genre], size=taille)
        return pdf.get_string_width(l["texte_final"])

    tailles = {}
    if retaper:
        try:
            tailles = _tailles_finales(lignes, s, largeur_a, 0.028 * ph)
        except Exception:
            tailles = {}
    for l in lignes:
        x1, y1, x2, y2 = l["boite"]
        visible = retaper and id(l) in tailles          # ligne douteuse : image d'origine + texte invisible
        texte = l["texte_final"] if visible else l["texte"]
        man_ok = "m" in noms and police_couvre(trouver_police("manuscrit"), texte)
        genre = "m" if (visible and l["manuscrit"] and man_ok) else ("g" if (l["gras"] and "g" in noms) else "n")
        taille_h = tailles.get(id(l)) or max(4.0, min(l.get("taille_px", (y2 - y1) * 0.9) * s, 0.028 * ph))
        try:
            pdf.set_font(noms[genre], size=taille_h)
            largeur = pdf.get_string_width(texte)
            cible = (x2 - x1) * s
            taille, etire = taille_h, 100.0
            if largeur > cible > 0:                         # jamais plus large que la ligne d'origine
                taille = max(taille_h * 0.5, taille_h * cible / largeur)
                pdf.set_font(noms[genre], size=taille)
                largeur = pdf.get_string_width(texte)
                if largeur > cible:
                    etire = max(70.0, cible / largeur * 100.0)
            largeur_finale = largeur * etire / 100.0
            x = ox + x1 * s
            marge = 12.0
            if x + largeur_finale > pw - marge:             # jamais en dehors de la feuille
                x = max(marge, pw - marge - largeur_finale)
                if x + largeur_finale > pw - marge:
                    etire = max(50.0, (pw - 2 * marge) / max(largeur, 1) * 100.0)
            try:
                pdf.set_stretching(etire)
            except Exception:
                pass
            y = oy + y2 * s - _decalage_base(texte, taille)
            pdf.set_text_color(*(l["couleur"] if visible else (0, 0, 0)))
            if visible:
                pdf.text(x, y, texte)
            else:
                with pdf.local_context(text_mode="INVISIBLE"):
                    pdf.text(x, y, texte)
        except Exception:
            continue
        finally:
            try:
                pdf.set_stretching(100)
            except Exception:
                pass


def scanner_document(fichiers, opts, params, nom="document_scanne", progres=None):
    """Crée le document en utilisant le stockage privé pour les pages PDF intermédiaires."""
    opts = opts or {}
    if opts.get("sortie", "PDF") == "PDF":
        with tempfile.TemporaryDirectory(prefix="korastudio_scan_", dir=str(dossier_temp())) as temporaire:
            return _scanner_document(fichiers, opts, params, nom, progres, Path(temporaire))
    return _scanner_document(fichiers, opts, params, nom, progres)


def _scanner_document(fichiers, opts, params, nom="document_scanne", progres=None, stockage_pages=None):
    """Traite les photos et écrit PDF, images ou texte.

    opts : mode, sortie, page, redresser, rogner, ombres, taches, maths, texte_cache, police.
    Retourne (chemins_créés, signature, résumé).
    """
    from fpdf import FPDF  # fpdf2

    params = params or {}
    signature = generer_signature("SCAN")
    mode = opts.get("mode", MODES_SCAN[0])
    sortie = opts.get("sortie", "PDF")
    retaper = mode == MODES_SCAN[1]
    moteur = ocr_disponible() if (retaper or sortie.startswith("Texte") or
                                  (opts.get("texte_cache", True) and sortie == "PDF")) else None
    notes = []
    if retaper and not moteur:
        notes.append("lecture du texte indisponible sur cet appareil : copie fidèle créée à la place")
        retaper = False

    dossier = dossier_sortie(Path(fichiers[0]), params)

    pages, textes = [], []
    nombre_pages = 0
    for i, chemin in enumerate(fichiers):
        try:
            im, _ = charger_ou_reparer_image(chemin, True)
            im = _tourner(im, opts, chemin)
            page, mesure = preparer_page(im, opts, True)
            lignes = []
            if moteur:
                try:
                    lignes = analyser_lignes(page, lire_lignes(page, moteur), opts.get("maths", True), mesure)
                except Exception as e:
                    notes.append(f"{Path(chemin).name} : lecture du texte échouée ({e})")
            if retaper and lignes:
                fond = _effacer_texte(page, [l for l in lignes if l.get("fiable", True)])
            else:
                fond = page
            if stockage_pages is not None:
                chemin_page = stockage_pages / f"page_{nombre_pages + 1:04d}.jpg"
                fond.convert("RGB").save(chemin_page, format="JPEG", quality=95)
                pages.append((str(chemin_page), lignes))
                del im, page, mesure, fond
            elif sortie.startswith("Images"):
                pages.append((fond, lignes))
            nombre_pages += 1
            textes.append("\n".join(l["texte_final"] for l in lignes))
        except Exception as e:
            enregistrer_log(f"SCAN ECHEC {Path(chemin).name} : {e}")
            notes.append(f"{Path(chemin).name} ignorée ({e})")
        if progres:
            progres(0.9 * (i + 1) / len(fichiers))
    if not nombre_pages:
        raise ValueError("Aucune image valide à traiter")

    sorties = []
    if sortie.startswith("Texte"):
        if not moteur:
            raise ValueError("Lecture du texte indisponible sur cet appareil (ML Kit ou Tesseract requis).")
        out = _unique(dossier / nom_final(nom, ".txt"))
        out.write_text("\n\n--- page suivante ---\n\n".join(textes) + f"\n\n{signature}\n", encoding="utf-8")
        sorties.append(str(out))
    elif sortie.startswith("Images"):
        for k, (fond, _l) in enumerate(pages):
            octets, _s = encoder_image(fond, "PNG", {}, signature, None)
            out = _unique(dossier / nom_final(nom, ".png", k + 1, len(pages) + 1))
            out.write_bytes(octets)
            sorties.append(str(out))
    else:
        pdf = FPDF(unit="pt", format="A4")
        pdf.set_auto_page_break(False)
        pdf.set_creator(f"KoraStudio v{OMNIMATH_META['version']} (OmniMath)")
        pdf.set_producer(f"KoraStudio v{OMNIMATH_META['version']}")
        pdf.set_subject(signature)
        pdf.set_keywords(f"KoraStudio,{signature}")
        pdf.set_title(nom)
        noms = _ajouter_polices(pdf, opts.get("police", POLICES_SCAN[0]))
        for chemin_page, lignes in pages:
            with Image.open(chemin_page) as fond:
                _poser_page(pdf, fond, lignes, noms, opts.get("page", "A4"), retaper,
                            bool(opts.get("texte_cache", True)), opts.get("poids"))
        out = _unique(dossier / nom_final(nom, ".pdf"))
        pdf.output(str(out))
        sorties.append(str(out))
    if progres:
        progres(1.0)
    scanner_document.derniers_textes = list(textes)  # lu par le classeur « Mes documents »
    scanner_document.dernieres_pages = [Path(c).name for c in fichiers]
    resume = f"{nombre_pages} page(s) • {mode}" + (f" • lecture : {moteur}" if moteur else "")
    if notes:
        resume += "\n" + "\n".join(notes[:4])
    enregistrer_log(f"SCAN {resume.splitlines()[0]} -> {sorties[0]} | {signature}")
    return sorties, signature, resume


scanner_document.derniers_textes = []
scanner_document.dernieres_pages = []
