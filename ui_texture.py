"""Texture Kivy depuis une image PIL, sans passer par un encodage PNG/JPEG (beaucoup plus rapide)."""
from kivy.graphics.texture import Texture


def texture_pil(im):
    im = im.convert("RGBA")
    tex = Texture.create(size=im.size, colorfmt="rgba")
    tex.blit_buffer(im.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
    tex.flip_vertical()           # PIL a l'origine en haut, OpenGL en bas
    return tex
