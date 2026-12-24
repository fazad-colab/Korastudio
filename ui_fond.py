"""Image de fond plus lisible : on remonte la luminosité de l'illustration (très sombre à l'origine)."""
from io import BytesIO

from PIL import Image, ImageEnhance, ImageOps, ImageStat
from kivy.core.image import Image as CoreImage

LUMINOSITE_CIBLE = 96.0       # luminosité moyenne visée (0-255) ; l'image d'origine est vers 28


def image_eclaircie(chemin, sombre=True):
    im = Image.open(chemin).convert("RGB")
    if not sombre:
        return im
    moyenne = max(ImageStat.Stat(im.convert("L")).mean[0], 1.0)
    facteur = max(1.0, min(2.8, LUMINOSITE_CIBLE / moyenne))
    im = ImageOps.autocontrast(im, cutoff=0.5)
    im = ImageEnhance.Brightness(im).enhance(facteur)
    return ImageEnhance.Color(im).enhance(1.15)


def texture_fond(chemin, sombre=True):
    """Texture Kivy du fond (éclaircie), ou celle d'origine si le traitement échoue."""
    try:
        tampon = BytesIO()
        image_eclaircie(chemin, sombre).save(tampon, "JPEG", quality=90)
        return CoreImage(BytesIO(tampon.getvalue()), ext="jpg").texture
    except Exception:
        return CoreImage(chemin).texture
