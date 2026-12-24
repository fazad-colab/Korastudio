"""Partage Android pour KoraStudio : WhatsApp, WhatsApp Business, autres applications.

Principe : sur Android 10+ le fichier est copié dans Téléchargements/KoraStudio via MediaStore,
ce qui donne une adresse content:// partageable SANS FileProvider ni modification du manifeste.
Sur Android 7 à 9, on partage le fichier directement (contrôle StrictMode désactivé).

Tout est importé à la demande : hors Android, les fonctions renvoient un message clair.
"""
import mimetypes
import os
import uuid
from pathlib import Path

PAQUETS = {"whatsapp": "com.whatsapp", "business": "com.whatsapp.w4b"}
DOSSIER_PUBLIC = "Download/KoraStudio"
_DEJA_PUBLIE = {}  # chemin + taille -> uri, pour ne pas copier deux fois le même fichier

_MIMES = {".pdf": "application/pdf", ".txt": "text/plain", ".png": "image/png", ".jpg": "image/jpeg",
          ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".heic": "image/heic",
          ".mp4": "video/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav"}


def mime_de(chemin):
    ext = Path(str(chemin)).suffix.lower()
    return _MIMES.get(ext) or mimetypes.guess_type(str(chemin))[0] or "application/octet-stream"


def est_android():
    try:
        from jnius import autoclass  # type: ignore
        autoclass("android.os.Build$VERSION")
        return True
    except Exception:
        return False


def _sdk():
    from jnius import autoclass  # type: ignore
    return int(autoclass("android.os.Build$VERSION").SDK_INT)


def _activite():
    """Activité Android courante (APK p4a, Pydroid 3...)."""
    from jnius import autoclass  # type: ignore
    try:
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        if act is not None:
            return act
    except Exception:
        pass
    try:
        from android import mActivity  # type: ignore
        if mActivity is not None:
            return mActivity
    except Exception:
        pass
    raise RuntimeError("activité Android introuvable (lancez l'application depuis l'APK ou Pydroid)")


def _copier(entree, sortie):
    """Copie un flux Java vers un autre : FileUtils (Android 10+), transferTo, sinon boucle."""
    from jnius import autoclass  # type: ignore
    try:
        autoclass("android.os.FileUtils").copy(entree, sortie)
        return
    except Exception:
        pass
    try:
        entree.transferTo(sortie)  # Android 13+
        return
    except Exception:
        pass
    from jnius import jarray  # type: ignore  (absent des anciens pyjnius : import seulement ici)
    tampon = jarray("b")(262144 * [0])
    while True:
        n = entree.read(tampon)
        if n <= 0:
            break
        sortie.write(tampon, 0, n)


def desactiver_controle_uri_fichier():
    """Autorise les adresses file:// (Android 7 à 9) : sans cela le partage plante."""
    from jnius import autoclass  # type: ignore
    autoclass("android.os.StrictMode").setVmPolicy(autoclass("android.os.StrictMode$VmPolicy$Builder")().build())


def _inserer_telechargements(chemin):
    """Copie le fichier dans Téléchargements/KoraStudio (MediaStore) et retourne son Uri."""
    from jnius import autoclass  # type: ignore
    cle = (str(chemin), os.path.getsize(chemin))
    if cle in _DEJA_PUBLIE:
        return _DEJA_PUBLIE[cle]
    resolveur = _activite().getContentResolver()
    valeurs = autoclass("android.content.ContentValues")()
    valeurs.put("_display_name", Path(chemin).name)
    valeurs.put("mime_type", mime_de(chemin))
    valeurs.put("relative_path", DOSSIER_PUBLIC)
    uri = resolveur.insert(autoclass("android.provider.MediaStore$Downloads").EXTERNAL_CONTENT_URI, valeurs)
    if uri is None:
        raise IOError("Android a refusé de créer le fichier dans Téléchargements")
    entree = autoclass("java.io.FileInputStream")(str(chemin))
    sortie = resolveur.openOutputStream(uri)
    try:
        _copier(entree, sortie)
    finally:
        sortie.close()
        entree.close()
    _DEJA_PUBLIE[cle] = uri
    return uri


def publier_telechargements(chemins):
    """Range les fichiers dans Téléchargements/KoraStudio. Retourne (ok, message)."""
    chemins = [str(c) for c in chemins if c and os.path.isfile(str(c))]
    if not chemins:
        return False, "Aucun fichier à enregistrer."
    if not est_android():
        return False, "Cette fonction fonctionne sur Android."
    try:
        if _sdk() < 29:
            return True, "Les fichiers sont déjà dans le dossier d'export (Téléchargements)."
        for c in chemins:
            _inserer_telechargements(c)
        return True, f"{len(chemins)} fichier(s) dans Téléchargements/KoraStudio."
    except Exception as e:
        return False, f"Enregistrement impossible : {e}"


def _ouvrir_choix(act, intent, titre="Partager avec…"):
    """Ouvre le sélecteur d'applications d'Android.

    createChooser demande un CharSequence Java : une simple chaîne Python est refusée par pyjnius
    (« No static methods called createChooser »). On la convertit donc explicitement.
    """
    from jnius import autoclass, cast  # type: ignore
    Intent = autoclass("android.content.Intent")
    try:
        titre_java = cast("java.lang.CharSequence", autoclass("java.lang.String")(titre))
        act.startActivity(Intent.createChooser(intent, titre_java))
    except Exception:
        act.startActivity(intent)  # repli : la boîte de choix d'Android s'ouvre quand même


def partager_texte(texte, paquet=None, sujet=None):
    """Partage un texte (invitation, lien). paquet : 'whatsapp', 'business' ou None. Retourne (ok, message)."""
    if not est_android():
        return False, "Le partage direct fonctionne sur le téléphone Android."
    try:
        from jnius import autoclass  # type: ignore
        Intent = autoclass("android.content.Intent")
        intent = Intent(Intent.ACTION_SEND)
        intent.setType("text/plain")
        intent.putExtra(Intent.EXTRA_TEXT, str(texte))
        if sujet:
            intent.putExtra(Intent.EXTRA_SUBJECT, str(sujet))
        act = _activite()
        if paquet in PAQUETS:
            intent.setPackage(PAQUETS[paquet])
            try:
                act.startActivity(intent)
                return True, "WhatsApp" + (" Business" if paquet == "business" else "") + " ouvert."
            except Exception:
                intent.setPackage(None)
                _ouvrir_choix(act, intent)
                return True, "Cette application WhatsApp est introuvable : choisissez une autre application."
        _ouvrir_choix(act, intent)
        return True, "Choisissez l'application de partage."
    except Exception as e:
        return False, f"Partage impossible : {e}"


def partager(chemins, paquet=None):
    """Partage un ou plusieurs fichiers. paquet : 'whatsapp', 'business' ou None (choix libre).

    Retourne (ok, message).
    """
    chemins = [str(c) for c in chemins if c and os.path.isfile(str(c))]
    if not chemins:
        return False, "Aucun fichier à partager. Créez d'abord un document."
    if not est_android():
        return False, "Le partage direct fonctionne sur le téléphone Android."
    try:
        from jnius import autoclass, cast  # type: ignore
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        File = autoclass("java.io.File")
        if _sdk() >= 29:
            uris = [_inserer_telechargements(c) for c in chemins]
        else:
            desactiver_controle_uri_fichier()
            uris = [Uri.fromFile(File(c)) for c in chemins]
        mimes = {mime_de(c) for c in chemins}
        mime = mimes.pop() if len(mimes) == 1 else (
            "image/*" if all(m.startswith("image/") for m in mimes) else "*/*")
        if len(uris) == 1:
            intent = Intent(Intent.ACTION_SEND)
            intent.putExtra(Intent.EXTRA_STREAM, cast("android.os.Parcelable", uris[0]))
        else:
            intent = Intent(Intent.ACTION_SEND_MULTIPLE)
            liste = autoclass("java.util.ArrayList")()
            for u in uris:
                liste.add(u)
            intent.putParcelableArrayListExtra(Intent.EXTRA_STREAM, liste)
        intent.setType(mime)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        act = _activite()
        if paquet in PAQUETS:
            intent.setPackage(PAQUETS[paquet])
            try:
                act.startActivity(intent)
                return True, "Envoi vers WhatsApp" + (" Business" if paquet == "business" else "") + " ouvert."
            except Exception:
                intent.setPackage(None)  # application absente : on propose le choix libre
                _ouvrir_choix(act, intent)
                return True, "Cette application WhatsApp est introuvable : choisissez une autre application."
        _ouvrir_choix(act, intent)
        return True, "Choisissez l'application de partage."
    except Exception as e:
        return False, f"Partage impossible : {e}"


def ouvrir_externe(chemin):
    """Ouvre un fichier dans l'application du téléphone qui sait le lire (vidéo, PDF...). Retourne (ok, message)."""
    chemin = str(chemin)
    if not os.path.isfile(chemin):
        return False, "Fichier introuvable."
    if not est_android():
        return False, "L'ouverture par une autre application fonctionne sur le téléphone Android."
    try:
        from jnius import autoclass  # type: ignore
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        File = autoclass("java.io.File")
        if _sdk() >= 29:
            uri = _inserer_telechargements(chemin)
        else:
            desactiver_controle_uri_fichier()
            uri = Uri.fromFile(File(chemin))
        intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, mime_de(chemin))
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        _ouvrir_choix(_activite(), intent, "Ouvrir avec…")
        return True, "Choisissez l'application."
    except Exception as e:
        return False, f"Ouverture impossible : {e}"


def prendre_photo(rappel, dossier_tmp):
    """Ouvre l'appareil photo d'Android (Android 10+) ; rappel(chemin_jpg ou None) à la fin.

    La photo passe par MediaStore (pas de FileProvider) puis est copiée dans dossier_tmp.
    Lève une exception si non pris en charge : l'appelant peut alors utiliser plyer.
    """
    if not est_android() or _sdk() < 29:
        raise RuntimeError("appareil photo natif non pris en charge")
    from android import activity  # type: ignore
    from jnius import autoclass  # type: ignore
    resolveur = _activite().getContentResolver()
    valeurs = autoclass("android.content.ContentValues")()
    nom = f"scan_{uuid.uuid4().hex[:8]}.jpg"
    valeurs.put("_display_name", nom)
    valeurs.put("mime_type", "image/jpeg")
    valeurs.put("relative_path", "Pictures/KoraStudio")
    uri = resolveur.insert(autoclass("android.provider.MediaStore$Images$Media").EXTERNAL_CONTENT_URI, valeurs)
    if uri is None:
        raise IOError("création de la photo refusée")
    code = 4242

    def au_retour(requete, resultat, donnees):
        if requete != code:
            return
        activity.unbind(on_activity_result=au_retour)
        chemin = None
        try:
            if resultat == -1:  # RESULT_OK
                cible = Path(dossier_tmp) / nom
                entree = resolveur.openInputStream(uri)
                sortie = autoclass("java.io.FileOutputStream")(str(cible))
                try:
                    _copier(entree, sortie)
                finally:
                    sortie.close()
                    entree.close()
                chemin = str(cible)
        except Exception:
            chemin = None
        try:
            resolveur.delete(uri, None, None)  # évite un doublon dans la galerie
        except Exception:
            pass
        rappel(chemin)

    activity.bind(on_activity_result=au_retour)
    Intent = autoclass("android.content.Intent")
    intent = Intent("android.media.action.IMAGE_CAPTURE")
    from jnius import cast  # type: ignore
    intent.putExtra("output", cast("android.os.Parcelable", uri))
    intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION)
    _activite().startActivityForResult(intent, code)
