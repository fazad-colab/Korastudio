"""Suppression définitive d'un fichier (l'utilisateur confirme avant)."""
import os


def rafraichir_media(chemins):
    """Prévient la galerie / le lecteur de musique qu'un fichier a disparu."""
    try:
        from jnius import autoclass  # type: ignore
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        autoclass("android.media.MediaScannerConnection").scanFile(act, [str(c) for c in chemins], None, None)
    except Exception:
        pass


def supprimer(chemin):
    """Retourne (ok, message)."""
    nom = os.path.basename(str(chemin))
    try:
        os.remove(chemin)
    except FileNotFoundError:
        return False, "Fichier introuvable."
    except PermissionError:
        return False, ("Android refuse de supprimer ce fichier : autorisez l'accès à tous les fichiers "
                       "(Fichiers > bandeau d'autorisation).")
    except OSError as e:
        return False, f"Impossible de supprimer : {e}"
    rafraichir_media([chemin])
    return True, f"{nom} supprimé."
