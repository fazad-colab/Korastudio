"""Service Android de KoraStudio : lit la musique en arrière-plan avec une notification de lecture.

Lancé par lecteur_client.py (buildozer.spec : services = lecteur:service_lecteur.py:...). Ce programme tourne dans
un processus séparé qui reste vivant (service au premier plan) quand l'application est fermée ou en arrière-plan.

Dialogue avec l'application : des « broadcasts » internes (jamais visibles hors de l'application).
  commandes  : action  <paquet>.LECTEUR_CMD   extras : cmd, val, seq
  état       : action  <paquet>.LECTEUR_ETAT  extra  : etat (JSON)
"""
import json
import os
import queue
import time

from jnius import PythonJavaClass, autoclass, cast, java_method  # type: ignore

from lecteur_core import LIBELLES_MODE, Coeur
from lecteur_moteurs import MoteurMediaPlayer

PythonService = autoclass("org.kivy.android.PythonService")
SVC = PythonService.mService
PKG = str(SVC.getPackageName())
ACTION_CMD = PKG + ".LECTEUR_CMD"
ACTION_ETAT = PKG + ".LECTEUR_ETAT"
CANAL = "korastudio_lecteur"
ID_NOTIF = 4242
FLAGS_PI = 67108864 | 134217728          # FLAG_IMMUTABLE | FLAG_UPDATE_CURRENT

Intent = autoclass("android.content.Intent")
PendingIntent = autoclass("android.app.PendingIntent")
SDK = int(autoclass("android.os.Build$VERSION").SDK_INT)
Drawable = autoclass("android.R$drawable")

commandes = queue.Queue()
deja_vus = set()


# ------------------------------------------------------------------ réception des commandes
def sur_commande(contexte, intent):
    try:
        cmd = str(intent.getStringExtra("cmd") or "")
        val = str(intent.getStringExtra("val") or "")
        seq = str(intent.getStringExtra("seq") or "")
        commandes.put((cmd, val, seq))
    except Exception:
        pass


# ------------------------------------------------------------------ focus audio (appel téléphonique, autre lecteur)
class _Focus(PythonJavaClass):
    __javainterfaces__ = ["android/media/AudioManager$OnAudioFocusChangeListener"]

    @java_method("(I)V")
    def onAudioFocusChange(self, changement):
        commandes.put(("focus", str(int(changement)), ""))


# ------------------------------------------------------------------ notification
def _pi_commande(cmd, code):
    i = Intent(ACTION_CMD)
    i.setPackage(PKG)
    i.putExtra("cmd", cmd)
    i.putExtra("val", "")
    i.putExtra("seq", "")
    return PendingIntent.getBroadcast(SVC, code, i, FLAGS_PI)


def _creer_canal():
    if SDK < 26:
        return
    Canal = autoclass("android.app.NotificationChannel")
    nm = cast("android.app.NotificationManager", SVC.getSystemService("notification"))
    c = Canal(CANAL, "Lecture de musique", 2)          # IMPORTANCE_LOW : silencieuse, visible
    c.setShowBadge(False)
    nm.createNotificationChannel(c)


def construire_notification(coeur, session=None):
    Builder = autoclass("android.app.Notification$Builder")
    Style = autoclass("android.app.Notification$MediaStyle")
    b = Builder(SVC, CANAL) if SDK >= 26 else Builder(SVC)
    b.setSmallIcon(Drawable.ic_media_play if coeur.en_lecture else Drawable.ic_media_pause)
    b.setContentTitle(coeur.titre or "KoraStudio")
    suite = f"{LIBELLES_MODE[coeur.mode]}  •  {coeur.index + 1}/{max(len(coeur.liste), 1)}"
    b.setContentText(coeur.erreur or suite)
    b.setSubText("KoraStudio")
    b.setOngoing(bool(coeur.en_lecture))
    b.setOnlyAlertOnce(True)
    b.setShowWhen(False)
    try:
        b.setVisibility(1)                              # visible aussi écran verrouillé
        b.setCategory("transport")
    except Exception:
        pass
    ouvrir = SVC.getPackageManager().getLaunchIntentForPackage(PKG)
    if ouvrir is not None:
        b.setContentIntent(PendingIntent.getActivity(SVC, 0, ouvrir, FLAGS_PI))
    b.addAction(Drawable.ic_media_previous, "Précédent", _pi_commande("precedent", 1))
    if coeur.en_lecture:
        b.addAction(Drawable.ic_media_pause, "Pause", _pi_commande("pause", 2))
    else:
        b.addAction(Drawable.ic_media_play, "Lecture", _pi_commande("lire", 2))
    b.addAction(Drawable.ic_media_next, "Suivant", _pi_commande("suivant", 3))
    b.addAction(Drawable.ic_menu_rotate, LIBELLES_MODE[coeur.mode], _pi_commande("mode", 4))
    b.addAction(Drawable.ic_menu_close_clear_cancel, "Arrêter", _pi_commande("arreter", 5))
    style = Style()
    style.setShowActionsInCompactView([0, 1, 2])
    if session is not None:
        try:
            style.setMediaSession(session.getSessionToken())
        except Exception:
            pass
    b.setStyle(style)
    return b.build()


def montrer_notification(coeur, premiere_fois, session=None):
    notif = construire_notification(coeur, session)
    if premiere_fois:
        try:
            if SDK >= 29:
                SVC.startForeground(ID_NOTIF, notif, 2)    # type « mediaPlayback »
            else:
                SVC.startForeground(ID_NOTIF, notif)
            return True
        except Exception:                                   # application en arrière-plan : pas d'avant-plan possible
            pass
    cast("android.app.NotificationManager", SVC.getSystemService("notification")).notify(ID_NOTIF, notif)
    return False


# ------------------------------------------------------------------ session multimédia (carte de lecture du système)
def creer_session():
    """MediaSession : le téléphone affiche la carte de lecture (titre, barre de progression, boutons) sur l'écran
    verrouillé et dans le volet de notifications ; ses boutons reviennent ici via SessionCallback (Java)."""
    try:
        MediaSession = autoclass("android.media.session.MediaSession")
        session = MediaSession(SVC, "KoraStudio")
        session.setFlags(3)
        rappel = autoclass("org.korastudio.SessionCallback")(SVC, PKG)
        session.setCallback(rappel)
        session.setActive(True)
        return session, rappel
    except Exception:
        return None, None


def maj_session(session, coeur):
    if session is None:
        return
    try:
        M = autoclass("android.media.MediaMetadata$Builder")()
        M.putString("android.media.metadata.TITLE", coeur.titre or "KoraStudio")
        M.putString("android.media.metadata.ARTIST", "KoraStudio")
        M.putLong("android.media.metadata.DURATION", int(coeur.duree() * 1000))
        session.setMetadata(M.build())
        P = autoclass("android.media.session.PlaybackState$Builder")()
        P.setActions(4 | 2 | 512 | 32 | 16 | 256 | 1)            # lecture, pause, suivant, précédent, aller à, arrêt
        horloge = int(autoclass("android.os.SystemClock").elapsedRealtime())
        P.setState(3 if coeur.en_lecture else 2, int(coeur.position() * 1000), 1.0 if coeur.en_lecture else 0.0, horloge)
        session.setPlaybackState(P.build())
    except Exception:
        pass


# ------------------------------------------------------------------ principal
def publier(coeur, complet=False):
    try:
        i = Intent(ACTION_ETAT)
        i.setPackage(PKG)
        i.putExtra("etat", json.dumps(coeur.etat_complet() if complet else coeur.etat()))
        SVC.sendBroadcast(i)
    except Exception:
        pass


def appliquer(coeur, cmd, val):
    if cmd == "charger":
        d = json.loads(val)
        coeur.charger(d["liste"], d.get("index", 0), d.get("lire", True))
    elif cmd == "ajouter":
        coeur.ajouter(json.loads(val))
    elif cmd == "lire":
        coeur.lire()
    elif cmd == "pause":
        coeur.pause()
    elif cmd == "basculer":
        coeur.basculer()
    elif cmd == "suivant":
        coeur.suivant()
    elif cmd == "precedent":
        coeur.precedent()
    elif cmd == "mode":
        coeur.regler_mode(val) if val else coeur.cycler_mode()
    elif cmd == "aller":
        coeur.aller_a(float(val))
    elif cmd == "vider":
        coeur.vider_file()
    elif cmd == "aleatoire":
        coeur.regler_aleatoire(val != "0") if val else coeur.basculer_aleatoire()
    elif cmd == "minuterie":
        coeur.regler_minuterie(float(val or 0))


def main():
    from android.broadcast import BroadcastReceiver  # type: ignore
    changed = {"oui": True}
    coeur = Coeur(lambda: MoteurMediaPlayer(lambda: SVC), lambda: changed.update(oui=True))
    recepteur = BroadcastReceiver(sur_commande, actions=[ACTION_CMD])
    recepteur.start()
    _creer_canal()
    session, _rappel_session = creer_session()
    audio = cast("android.media.AudioManager", SVC.getSystemService("audio"))
    focus = _Focus()
    a_focus, repris_apres_focus = False, False
    en_avant, avant_plan_essaye, derniere_pub, derniere_activite = False, False, 0.0, time.time()
    rev_publiee = -1

    # première commande : transmise dans l'argument de démarrage du service
    arg = os.environ.get("PYTHON_SERVICE_ARGUMENT", "")
    if arg:
        try:
            cmd, seq, val = arg.split("|", 2)
            deja_vus.add(seq)
            appliquer(coeur, cmd, val)
        except Exception:
            pass

    while True:
        try:
            while True:
                cmd, val, seq = commandes.get_nowait()
                if seq and seq in deja_vus:
                    continue
                if seq:
                    deja_vus.add(seq)
                derniere_activite = time.time()
                if cmd == "arreter":
                    raise SystemExit
                if cmd == "focus":
                    perte = int(val)
                    if perte < 0 and coeur.en_lecture:           # appel, autre lecteur : on met en pause
                        repris_apres_focus = perte == -2
                        coeur.pause()
                    elif perte > 0 and repris_apres_focus:
                        repris_apres_focus = False
                        coeur.lire()
                    continue
                if cmd == "etat":
                    derniere_pub, rev_publiee = 0.0, -1          # renvoie aussi la file complète
                    continue
                appliquer(coeur, cmd, val)
        except queue.Empty:
            pass
        except SystemExit:
            break
        except Exception:
            pass

        coeur.tic()
        if coeur.en_lecture and not a_focus:
            try:
                audio.requestAudioFocus(focus, 3, 1)
                a_focus = True
            except Exception:
                a_focus = True
        if coeur.liste and changed["oui"]:
            changed["oui"] = False
            maj_session(session, coeur)
            try:
                ok = montrer_notification(coeur, not avant_plan_essaye, session)
                avant_plan_essaye, en_avant = True, en_avant or ok
            except Exception:
                avant_plan_essaye = True
            derniere_pub = 0.0
        if coeur.en_lecture:
            derniere_activite = time.time()
        maintenant = time.time()
        if maintenant - derniere_pub >= (0.8 if coeur.en_lecture else 2.0):
            publier(coeur, complet=coeur.rev != rev_publiee)
            rev_publiee = coeur.rev
            derniere_pub = maintenant
        if not coeur.liste and maintenant - derniere_activite > 5:
            break
        if not coeur.en_lecture and maintenant - derniere_activite > 600:   # 10 minutes d'inactivité : on s'arrête
            break
        time.sleep(0.2)

    try:
        coeur.fermer()
        audio.abandonAudioFocus(focus)
    except Exception:
        pass
    try:
        if session is not None:
            session.setActive(False)
            session.release()
    except Exception:
        pass
    try:
        recepteur.stop()
    except Exception:
        pass
    try:
        SVC.stopForeground(True)
        cast("android.app.NotificationManager", SVC.getSystemService("notification")).cancel(ID_NOTIF)
    except Exception:
        pass
    i = Intent(ACTION_ETAT)
    i.setPackage(PKG)
    i.putExtra("etat", json.dumps({"chemin": "", "titre": "", "index": 0, "total": 0, "mode": "aucune",
                                   "lecture": False, "position": 0, "duree": 0, "erreur": "", "heure": time.time(),
                                   "fin": True}))
    SVC.sendBroadcast(i)
    SVC.stopSelf()


main()
