"""Inviter des amis : message WhatsApp prêt à envoyer + QR code du site OmniMath."""
from io import BytesIO

LIEN_SITE = "https://fazad-colab.github.io/Omnimath.dev/"
LIEN_YOUTUBE = "https://www.youtube.com/@Omnimath.14"


def message_invitation(lien=LIEN_SITE):
    return (
        "Salut ! Je te recommande KoraStudio (par OmniMath) : l'application qui transforme une photo de "
        "sujet, de TD ou de cours en un document propre, prêt à imprimer, avec les maths bien écrites. "
        "Elle marche sans Internet et elle est gratuite.\n\n"
        f"Télécharge-la ici : {lien}\n\n"
        f"Des cours et des tutoriels de maths sur YouTube : {LIEN_YOUTUBE}"
    )


def qr_png(texte=LIEN_SITE, echelle=8):
    """Octets d'un QR code PNG (noir sur blanc, bord blanc), ou None si segno est absent."""
    try:
        import segno  # type: ignore
        tampon = BytesIO()
        segno.make(texte, error="m").save(tampon, kind="png", scale=int(echelle), border=3,
                                          dark="#000000", light="#ffffff")
        return tampon.getvalue()
    except Exception:
        return None
