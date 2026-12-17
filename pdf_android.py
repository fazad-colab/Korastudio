"""Lecture d'un PDF existant avec le moteur d'Android (PdfRenderer) : pages -> images JPEG.

Sert à signer un PDF ou à le ré-assembler. Aucune bibliothèque en plus ; Android 5.0 et plus.
Les classes utilisées appartiennent à Android lui-même : elles marchent aussi hors du thread principal.
"""
from pathlib import Path


def disponible():
    try:
        from jnius import autoclass  # type: ignore
        autoclass("android.graphics.pdf.PdfRenderer")
        return True
    except Exception:
        return False


def nombre_pages(chemin):
    from jnius import autoclass  # type: ignore
    File = autoclass("java.io.File")
    Pfd = autoclass("android.os.ParcelFileDescriptor")
    Renderer = autoclass("android.graphics.pdf.PdfRenderer")
    pfd = Pfd.open(File(str(chemin)), Pfd.MODE_READ_ONLY)
    try:
        r = Renderer(pfd)
        n = int(r.getPageCount())
        r.close()
        return n
    finally:
        pfd.close()


def rendre_pages(chemin, dossier, largeur_px=1654, pages=None, maxi=60):
    """Écrit page_001.jpg, page_002.jpg... (largeur 1654 px ~ A4 à 200 dpi). Retourne la liste des chemins."""
    from jnius import autoclass  # type: ignore
    File = autoclass("java.io.File")
    Pfd = autoclass("android.os.ParcelFileDescriptor")
    Renderer = autoclass("android.graphics.pdf.PdfRenderer")
    Bitmap = autoclass("android.graphics.Bitmap")
    Config = autoclass("android.graphics.Bitmap$Config")
    Fmt = autoclass("android.graphics.Bitmap$CompressFormat")
    Fos = autoclass("java.io.FileOutputStream")
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pfd = Pfd.open(File(str(chemin)), Pfd.MODE_READ_ONLY)
    sorties = []
    try:
        r = Renderer(pfd)
        total = int(r.getPageCount())
        voulues = [p for p in (pages or range(total)) if 0 <= p < total][:maxi]
        for i in voulues:
            page = r.openPage(i)
            try:
                w = int(largeur_px)
                h = max(1, int(round(w * float(page.getHeight()) / float(page.getWidth()))))
                bmp = Bitmap.createBitmap(w, h, Config.ARGB_8888)
                bmp.eraseColor(-1)  # blanc opaque (0xFFFFFFFF) : sinon les PDF transparents sortent noirs
                page.render(bmp, None, None, Renderer.Page.RENDER_MODE_FOR_DISPLAY)
                p_out = dossier / f"page_{i + 1:03d}.jpg"
                flux = Fos(str(p_out))
                try:
                    bmp.compress(Fmt.JPEG, 92, flux)
                finally:
                    flux.close()
                bmp.recycle()
                sorties.append(str(p_out))
            finally:
                page.close()
        r.close()
    finally:
        pfd.close()
    return sorties
