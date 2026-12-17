"""Icônes au trait de KoraStudio, dessinées avec Pillow (aucun fichier à embarquer).

Chaque icône est définie sur une grille 24 x 24, rendue en blanc puis teintée à l'écran.
"""
from PIL import Image, ImageDraw

TAILLE = 96
_SUR = 4                      # sur-échantillonnage (bords lisses)
_E = TAILLE * _SUR / 24.0


def _d(nom):
    """Instructions : L = ligne, P = polygone fermé, C = cercle, A = arc, R = rectangle arrondi, D = point plein."""
    return {
        "scan": [("L", 4, 8, 4, 4, 8, 4), ("L", 16, 4, 20, 4, 20, 8), ("L", 20, 16, 20, 20, 16, 20),
                 ("L", 8, 20, 4, 20, 4, 16), ("L", 7, 12, 17, 12)],
        "image": [("R", 3, 4, 21, 20, 3), ("C", 9, 9.5, 1.8), ("L", 4, 18, 10, 13, 13, 15.5, 16, 12.5, 21, 17)],
        "media": [("C", 12, 12, 9), ("P", 10, 8.5, 16, 12, 10, 15.5)],
        "note": [("L", 14, 3, 6, 3, 6, 21, 18, 21, 18, 7, 14, 3), ("L", 14, 3, 14, 7, 18, 7),
                 ("L", 9, 12, 15, 12), ("L", 9, 16, 15, 16)],
        "grille": [("R", 4, 4, 10, 10, 1.5), ("R", 14, 4, 20, 10, 1.5), ("R", 4, 14, 10, 20, 1.5),
                   ("R", 14, 14, 20, 20, 1.5)],
        "reglages": [("L", 4, 7, 11, 7), ("L", 17, 7, 20, 7), ("C", 14, 7, 2.6), ("L", 4, 17, 7, 17),
                     ("L", 13, 17, 20, 17), ("C", 10, 17, 2.6)],
        "camera": [("L", 8.5, 7, 10, 4.5, 14, 4.5, 15.5, 7), ("R", 3, 7, 21, 20, 3), ("C", 12, 13.3, 3.6)],
        "dossier": [("P", 3, 6, 9, 6, 11.5, 8.5, 21, 8.5, 21, 19, 3, 19)],
        "fichier": [("P", 6, 3, 14, 3, 18, 7, 18, 21, 6, 21), ("L", 14, 3, 14, 7, 18, 7)],
        "corbeille": [("L", 4, 7, 20, 7), ("L", 9, 7, 9, 4, 15, 4, 15, 7), ("L", 6, 7, 7, 20, 17, 20, 18, 7),
                      ("L", 10, 11, 10, 16), ("L", 14, 11, 14, 16)],
        "bas": [("L", 6, 9.5, 12, 15.5, 18, 9.5)],
        "haut": [("L", 6, 14.5, 12, 8.5, 18, 14.5)],
        "droite": [("L", 9.5, 6, 15.5, 12, 9.5, 18)],
        "gauche": [("L", 14.5, 6, 8.5, 12, 14.5, 18)],
        "monter": [("L", 12, 20, 12, 5), ("L", 6, 11, 12, 5, 18, 11)],
        "fermer": [("L", 6, 6, 18, 18), ("L", 18, 6, 6, 18)],
        "coche": [("L", 4.5, 12.5, 10, 18, 19.5, 7)],
        "plus": [("L", 12, 5, 12, 19), ("L", 5, 12, 19, 12)],
        "moins": [("L", 5, 12, 19, 12)],
        "partage": [("C", 17, 5.5, 2.6), ("C", 6, 12, 2.6), ("C", 17, 18.5, 2.6), ("L", 8.3, 10.7, 14.7, 6.8),
                    ("L", 8.3, 13.3, 14.7, 17.2)],
        "telecharger": [("L", 12, 4, 12, 15), ("L", 7, 10, 12, 15, 17, 10), ("L", 5, 20, 19, 20)],
        "personne": [("C", 12, 8, 4), ("A", 4, 14, 20, 28, 180, 360)],
        "bouclier": [("P", 12, 3, 20, 6, 19, 14, 12, 21, 5, 14, 4, 6), ("L", 8.5, 11.5, 11, 14, 15.5, 9)],
        "info": [("C", 12, 12, 9), ("L", 12, 11, 12, 16.5), ("D", 12, 7.8, 1.2)],
        "oeil": [("P", 2.5, 12, 7, 6.8, 12, 5.5, 17, 6.8, 21.5, 12, 17, 17.2, 12, 18.5, 7, 17.2), ("C", 12, 12, 3)],
        "recherche": [("C", 10.5, 10.5, 6.5), ("L", 15.5, 15.5, 20, 20)],
        "son": [("P", 4, 9, 8, 9, 13, 5, 13, 19, 8, 15, 4, 15), ("A", 10, 7, 20, 17, -55, 55)],
        "rotation": [("A", 4.5, 4.5, 19.5, 19.5, -30, 260), ("L", 14.5, 3.5, 18.5, 7.5, 13.5, 9)],
        "cadrer": [("L", 7, 2.5, 7, 17, 21.5, 17), ("L", 2.5, 7, 17, 7, 17, 21.5)],
        "lien": [("A", 3, 8, 11, 16, 90, 270), ("L", 7, 8, 10, 8), ("L", 7, 16, 10, 16),
                 ("A", 13, 8, 21, 16, -90, 90), ("L", 14, 8, 17, 8), ("L", 14, 16, 17, 16), ("L", 8.5, 12, 15.5, 12)],
        "bulle": [("P", 4, 4.5, 20, 4.5, 20, 16.5, 11, 16.5, 6, 20.5, 6, 16.5, 4, 16.5)],
        "ciseaux": [("C", 6, 7, 2.8), ("C", 6, 17, 2.8), ("L", 8.4, 8.6, 20, 17), ("L", 8.4, 15.4, 20, 7)],
        "etoile": [("P", 12, 3.5, 14.5, 9, 20.5, 9.6, 16, 13.6, 17.3, 19.5, 12, 16.4, 6.7, 19.5, 8, 13.6,
                    3.5, 9.6, 9.5, 9)],
        "horloge": [("C", 12, 12, 9), ("L", 12, 7, 12, 12, 16, 14)],
    }[nom]


def dessiner(nom, epaisseur=1.8):
    """Image RGBA blanche sur fond transparent."""
    n = TAILLE * _SUR
    m = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(m)
    w = int(epaisseur * _E)

    def bout(x, y):
        d.ellipse((x * _E - w / 2, y * _E - w / 2, x * _E + w / 2, y * _E + w / 2), fill=255)

    for op, *v in _d(nom):
        if op in ("L", "P"):
            pts = list(zip(v[0::2], v[1::2]))
            if op == "P":
                pts.append(pts[0])
            d.line([(x * _E, y * _E) for x, y in pts], fill=255, width=w, joint="curve")
            for x, y in pts:
                bout(x, y)
        elif op == "C":
            x, y, r = v
            r2 = r + epaisseur / 2
            d.ellipse(((x - r2) * _E, (y - r2) * _E, (x + r2) * _E, (y + r2) * _E), outline=255, width=w)
        elif op == "D":
            x, y, r = v
            d.ellipse(((x - r) * _E, (y - r) * _E, (x + r) * _E, (y + r) * _E), fill=255)
        elif op == "A":
            x0, y0, x1, y1, a, b = v
            d.arc((x0 * _E, y0 * _E, x1 * _E, y1 * _E), a, b, fill=255, width=w)
        elif op == "R":
            x0, y0, x1, y1, r = v
            h = epaisseur / 2
            d.rounded_rectangle(((x0 - h) * _E, (y0 - h) * _E, (x1 + h) * _E, (y1 + h) * _E),
                                radius=(r + h) * _E, outline=255, width=w)
    image = Image.new("RGBA", (TAILLE, TAILLE), (255, 255, 255, 0))
    image.putalpha(m.resize((TAILLE, TAILLE), Image.Resampling.LANCZOS))
    return image
