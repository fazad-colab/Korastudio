package org.korastudio;

import android.content.Context;
import android.content.Intent;
import android.media.session.MediaSession;

/**
 * Relie les boutons du systeme (carte de lecture de l'ecran verrouille, ecouteurs, volet de notifications)
 * au service de musique de KoraStudio : chaque action est transformee en commande interne.
 */
public class SessionCallback extends MediaSession.Callback {
    private final Context contexte;
    private final String paquet;

    public SessionCallback(Context contexte, String paquet) {
        this.contexte = contexte;
        this.paquet = paquet;
    }

    private void envoyer(String cmd, String val) {
        Intent i = new Intent(paquet + ".LECTEUR_CMD");
        i.setPackage(paquet);
        i.putExtra("cmd", cmd);
        i.putExtra("val", val);
        i.putExtra("seq", "");
        contexte.sendBroadcast(i);
    }

    @Override
    public void onPlay() {
        envoyer("lire", "");
    }

    @Override
    public void onPause() {
        envoyer("pause", "");
    }

    @Override
    public void onSkipToNext() {
        envoyer("suivant", "");
    }

    @Override
    public void onSkipToPrevious() {
        envoyer("precedent", "");
    }

    @Override
    public void onStop() {
        envoyer("arreter", "");
    }

    @Override
    public void onSeekTo(long positionMs) {
        envoyer("aller", String.valueOf(positionMs / 1000.0));
    }
}
