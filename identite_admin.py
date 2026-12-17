"""Dossiers administratifs : recto-verso sur une page A4, photo d'identité, signature dessinée.

100 % Pillow, hors ligne. Les images HEIC/JPG/PNG passent par charger_ou_reparer_image.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from moteur_korastudio import (_unique, charger_ou_reparer_image, couleur_aplat, dossier_sortie,
                               encoder_image, generer_signature, hex_vers_rgb, nom_final,
                               supprimer_fond)
from parametres_omnimath import dossier_donnees

A4_PX = (2480, 3508)  # A4 à 300 dpi
MM = 300 / 25.4

TAILLES_CARTE = {
    "Taille réelle (85,6 x 54 mm)": 85.6,
    "Agrandie (120 mm de large)": 120.0,
    "Grande (150 mm de large)": 150.0,
}
FORMATS_PHOTO_ID = {
    "35 x 45 mm (Europe, Comores)": (35, 45),
    "40 x 50 mm": (40, 50),
    "51 x 51 mm (USA)": (51, 51),
    "30 x 40 mm": (30, 40),
}


def _carte(chemin, largeur_mm, params):
    """Recadre la carte (auto), la met au format carte bancaire et à la bonne taille en pixels."""
    im, _ = charger_ou_reparer_image(chemin, (params or {}).get("reparation_auto_images", True))
    try:
        from scanner_fidele import nettoyer_couleur, rogner_page
        im = rogner_page(im.convert("RGB"))
        im = nettoyer_couleur(im, ombres=True, taches=False, nettete=True)
    except Exception:
        im = im.convert("RGB")
    if im.height > im.width:  # carte photographiée à la verticale
        im = im.rotate(90, expand=True)
    w_px = int(largeur_mm * MM)
    h_px = int(w_px * 53.98 / 85.6)
    return ImageOps.fit(im, (w_px, h_px), Image.Resampling.LANCZOS)


def recto_verso_a4(chemin_recto, chemin_verso, params=None, nom_base=None, taille="Taille réelle (85,6 x 54 mm)",
                   en_pdf=True):
    """Recto au-dessus du verso, centrés sur une page A4 blanche. Retourne (chemin, signature)."""
    params = params or {}
    largeur = TAILLES_CARTE.get(taille, 85.6)
    page = Image.new("RGB", A4_PX, (255, 255, 255))
    d = ImageDraw.Draw(page)
    cartes = [_carte(chemin_recto, largeur, params), _carte(chemin_verso, largeur, params)]
    ecart = int(14 * MM)
    total_h = sum(c.height for c in cartes) + ecart
    y = max(int(25 * MM), (A4_PX[1] - total_h) // 3)  # un peu au-dessus du centre, comme une photocopie
    for c in cartes:
        x = (A4_PX[0] - c.width) // 2
        page.paste(c, (x, y))
        d.rectangle((x - 2, y - 2, x + c.width + 1, y + c.height + 1), outline=(150, 150, 150), width=2)
        y += c.height + ecart
    sig = generer_signature("IDENTITE_RV")
    sortie_dir = dossier_sortie(Path(chemin_recto), params)
    if en_pdf:
        out = _unique(sortie_dir / nom_final(nom_base or "piece_identite", ".pdf"))
        page.save(out, format="PDF", resolution=300.0, title=out.stem, producer="KoraStudio / OmniMath",
                  creator="KoraStudio", keywords=sig)
    else:
        out = _unique(sortie_dir / nom_final(nom_base or "piece_identite", ".jpg"))
        octets, _ = encoder_image(page, "JPEG", {"qualite": 92}, sig, None)
        out.write_bytes(octets)
    return str(out), sig


def photo_identite(chemin, params=None, nom_base=None, format_mm=(35, 45), fond="#FFFFFF",
                   tolerance=45, planche=True):
    """Photo d'identité sur fond uni (fond blanc par défaut) + planche 10 x 15 cm prête à imprimer.

    Le fond est remplacé par détection du fond uni (comme « Supprimer le fond ») : photographiez-vous
    devant un mur clair et uni. Retourne ([chemins], signature).
    """
    params = params or {}
    im, _ = charger_ou_reparer_image(chemin, params.get("reparation_auto_images", True))
    im = im.convert("RGB")
    if max(im.size) > 3000:
        im = im.copy()
        im.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
    detoure = supprimer_fond(im, tolerance)
    plat = Image.alpha_composite(Image.new("RGBA", detoure.size, hex_vers_rgb(fond) + (255,)), detoure).convert("RGB")
    wmm, hmm = format_mm
    w_px, h_px = int(wmm * MM), int(hmm * MM)
    # visage en haut de la photo : on garde un peu plus de ciel que de buste (centrage 0.5 / 0.3)
    portrait = ImageOps.fit(plat, (w_px, h_px), Image.Resampling.LANCZOS, centering=(0.5, 0.3))
    sig = generer_signature("PHOTO_ID")
    dossier = dossier_sortie(Path(chemin), params)
    sorties = []
    octets, _ = encoder_image(portrait, "JPEG", {"qualite": 95}, sig, None)
    p1 = _unique(dossier / nom_final(nom_base or "photo_identite", ".jpg"))
    p1.write_bytes(octets)
    sorties.append(str(p1))
    if planche:
        feuille = Image.new("RGB", (int(152.4 * MM), int(101.6 * MM)), (255, 255, 255))  # 4 x 6 pouces, paysage
        marge = int(4 * MM)
        cols = max(1, (feuille.width - marge) // (w_px + marge))
        rows = max(1, (feuille.height - marge) // (h_px + marge))
        x0 = (feuille.width - (cols * w_px + (cols - 1) * marge)) // 2
        y0 = (feuille.height - (rows * h_px + (rows - 1) * marge)) // 2
        d = ImageDraw.Draw(feuille)
        for r in range(rows):
            for c in range(cols):
                x, y = x0 + c * (w_px + marge), y0 + r * (h_px + marge)
                feuille.paste(portrait, (x, y))
                d.rectangle((x, y, x + w_px - 1, y + h_px - 1), outline=(190, 190, 190), width=1)
        octets, _ = encoder_image(feuille, "JPEG", {"qualite": 95}, sig, None)
        p2 = _unique(dossier / nom_final((nom_base or "photo_identite") + "_planche", ".jpg"))
        p2.write_bytes(octets)
        sorties.append(str(p2))
    return sorties, sig


# --------------------------------------------------------------------------- signature dessinée

def chemin_signature():
    return dossier_donnees() / "signature.png"


def signature_existe():
    return chemin_signature().is_file()


def effacer_signature():
    try:
        chemin_signature().unlink()
    except Exception:
        pass


def enregistrer_signature(traits, epaisseur=0.012, taille=(900, 360)):
    """traits : liste de traits, chacun une liste de points (x, y) entre 0 et 1 (y vers le HAUT, comme Kivy).

    Crée un PNG transparent, rogné autour du tracé. Retourne le chemin ou None si le dessin est vide.
    """
    pts = [t for t in traits if len(t) >= 2]
    if not pts:
        return None
    w, h = taille
    echelle = 3  # dessin 3 fois plus grand puis réduit : traits lisses
    toile = Image.new("L", (w * echelle, h * echelle), 0)
    d = ImageDraw.Draw(toile)
    ep = max(2, int(epaisseur * w * echelle))
    for t in pts:
        xy = [(x * w * echelle, (1 - y) * h * echelle) for x, y in t]
        d.line(xy, fill=255, width=ep, joint="curve")
        for x, y in (xy[0], xy[-1]):
            d.ellipse((x - ep / 2, y - ep / 2, x + ep / 2, y + ep / 2), fill=255)
    masque = toile.resize((w, h), Image.Resampling.LANCZOS)
    boite = masque.getbbox()
    if not boite:
        return None
    marge = 6
    boite = (max(0, boite[0] - marge), max(0, boite[1] - marge), min(w, boite[2] + marge), min(h, boite[3] + marge))
    masque = masque.crop(boite)
    sig = Image.new("RGBA", masque.size, (15, 25, 95, 0))  # encre bleu nuit, comme un stylo
    sig.putalpha(masque)
    sig.save(chemin_signature(), format="PNG")
    return str(chemin_signature())


def apposer_signature(image, x_pct, y_pct, largeur_pct):
    """Pose la signature enregistrée sur une image PIL. x, y = coin haut-gauche en % ; largeur en % de la page."""
    if not signature_existe():
        raise ValueError("Dessinez d'abord votre signature.")
    base = image.convert("RGBA")
    sig = Image.open(chemin_signature()).convert("RGBA")
    lw = max(20, int(base.width * max(3.0, min(80.0, largeur_pct)) / 100.0))
    sig = sig.resize((lw, max(1, int(sig.height * lw / sig.width))), Image.Resampling.LANCZOS)
    x = int(base.width * max(0.0, min(100.0, x_pct)) / 100.0)
    y = int(base.height * max(0.0, min(100.0, y_pct)) / 100.0)
    x, y = min(x, max(0, base.width - sig.width)), min(y, max(0, base.height - sig.height))
    calque = Image.new("RGBA", base.size, (0, 0, 0, 0))
    calque.paste(sig, (x, y), sig)
    return Image.alpha_composite(base, calque).convert("RGB")


def signer_document(chemin, page, x_pct, y_pct, largeur_pct, params=None, nom_base=None, en_pdf=True,
                    dossier_tmp=None):
    """Signe une page d'une image ou d'un PDF. Retourne (chemin_sortie, signature).

    Un PDF est lu par Android (PdfRenderer) : toutes les pages sont ré-assemblées, la page choisie est signée.
    """
    params = params or {}
    p_in = Path(chemin)
    sig = generer_signature("SIGNATURE")
    pages = []
    if p_in.suffix.lower() == ".pdf":
        import pdf_android
        if not pdf_android.disponible():
            raise ValueError("La lecture des PDF fonctionne sur le téléphone Android.")
        tmp = Path(dossier_tmp or dossier_donnees() / "tmp") / "pdf_pages"
        for f in pdf_android.rendre_pages(p_in, tmp):
            pages.append(Image.open(f).convert("RGB"))
    else:
        im, _ = charger_ou_reparer_image(p_in, params.get("reparation_auto_images", True))
        pages.append(im.convert("RGB"))
    if not pages:
        raise ValueError("Aucune page lisible.")
    i = max(0, min(len(pages) - 1, int(page) - 1))
    pages[i] = apposer_signature(pages[i], x_pct, y_pct, largeur_pct)
    dossier = dossier_sortie(p_in, params)
    if en_pdf or len(pages) > 1:
        out = _unique(dossier / nom_final(nom_base or p_in.stem + "_signe", ".pdf"))
        pages[0].save(out, format="PDF", save_all=True, append_images=pages[1:], resolution=200.0,
                      title=out.stem, producer="KoraStudio / OmniMath", creator="KoraStudio", keywords=sig)
    else:
        out = _unique(dossier / nom_final(nom_base or p_in.stem + "_signe", ".jpg"))
        octets, _ = encoder_image(pages[0], "JPEG", {"qualite": 92}, sig, None)
        out.write_bytes(octets)
    return str(out), sig


def apercu_signature(chemin, page, x_pct, y_pct, largeur_pct, params=None, dossier_tmp=None, maxi=1100):
    """Image PIL réduite de la page avec la signature (pour l'aperçu à l'écran)."""
    p_in = Path(chemin)
    if p_in.suffix.lower() == ".pdf":
        import pdf_android
        tmp = Path(dossier_tmp or dossier_donnees() / "tmp") / "pdf_apercu"
        fichiers = pdf_android.rendre_pages(p_in, tmp, largeur_px=maxi, pages=[max(0, int(page) - 1)])
        if not fichiers:
            raise ValueError("Page introuvable.")
        im = Image.open(fichiers[0]).convert("RGB")
    else:
        im, _ = charger_ou_reparer_image(p_in, (params or {}).get("reparation_auto_images", True))
        im = im.convert("RGB")
        im.thumbnail((maxi, maxi), Image.Resampling.LANCZOS)
    return apposer_signature(im, x_pct, y_pct, largeur_pct)
