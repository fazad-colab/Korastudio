import compat_android  # noqa: F401  (en premier : répare fontTools avant tout import de fpdf)
from kivy.config import Config

# Avant tout import de la fenêtre : moins de travail pour le processeur graphique et pour le disque.
Config.set("graphics", "multisamples", "0")      # pas de lissage matériel plein écran (coûteux, invisible sur une interface plate)
Config.set("kivy", "log_level", "warning")       # le journal détaillé écrit sur le disque à chaque événement tactile

from kivy.app import App
from korastudio import KoraStudioApp

if __name__ == "__main__":
    KoraStudioApp().run()
