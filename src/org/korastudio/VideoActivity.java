package org.korastudio;

import android.media.AudioManager;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.content.pm.ActivityInfo;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.media.MediaPlayer;
import android.media.PlaybackParams;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;
import android.widget.VideoView;

import org.json.JSONArray;

import java.io.File;
import java.util.ArrayList;
import java.util.Locale;

/**
 * Lecteur video plein ecran de KoraStudio, sur le modele de SHAREit : barre de titre, barre de progression,
 * vitesse, precedent / lecture / suivant, liste de lecture, verrouillage des commandes, son coupe, rotation, boucle.
 * Le decodage est celui du telephone (fluide). Touche retour ou fleche : on quitte.
 */
public class VideoActivity extends Activity {
    private static final float[] VITESSES = {0.5f, 0.75f, 1.0f, 1.25f, 1.5f, 2.0f};
    private static final String[] MODES = {"Pas de boucle", "Boucle : cette vid\u00e9o", "Boucle : toute la liste"};

    private VideoView video;
    private MediaPlayer lecteur;
    private final ArrayList<String> liste = new ArrayList<String>();
    private int index = 0;
    private int position = 0;
    private boolean enLecture = true;
    private int mode = 0;
    private int vitesse = 2;
    private boolean muet = false;
    private boolean verrouille = false;
    private boolean paysage = false;
    private boolean remplir = false;          // faux : adapter ; vrai : plein ecran (recadre)
    private float departX, departY, departNiveau;
    private boolean balayage = false;
    private TextView indicateur;

    private View barreHaut, barreBas, boutonVerrou, colonneGauche, colonneDroite;
    private TextView titre, tempsActuel, tempsTotal, boutonVitesse;
    private SeekBar progression;
    private Icone iPlay, iVerrou, iSon;
    private final Handler horloge = new Handler();
    private boolean glisse = false;
    private long dernierContact = 0;

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    // ------------------------------------------------------------------ icones dessinees (aucune police necessaire)
    private static class Icone extends View {
        String type;
        final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

        Icone(android.content.Context c, String type) {
            super(c);
            this.type = type;
            p.setColor(Color.WHITE);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override
        protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight(), s = Math.min(w, h) * 0.42f, x = w / 2, y = h / 2;
            p.setStyle(Paint.Style.FILL);
            p.setStrokeWidth(Math.max(2f, s * 0.16f));
            Path t = new Path();
            if (type.equals("play")) {
                t.moveTo(x - s * 0.6f, y - s); t.lineTo(x + s, y); t.lineTo(x - s * 0.6f, y + s); t.close();
                c.drawPath(t, p);
            } else if (type.equals("pause")) {
                c.drawRect(x - s * 0.8f, y - s, x - s * 0.2f, y + s, p);
                c.drawRect(x + s * 0.2f, y - s, x + s * 0.8f, y + s, p);
            } else if (type.equals("prev")) {
                c.drawRect(x - s, y - s * 0.9f, x - s * 0.7f, y + s * 0.9f, p);
                t.moveTo(x + s, y - s * 0.9f); t.lineTo(x - s * 0.6f, y); t.lineTo(x + s, y + s * 0.9f); t.close();
                c.drawPath(t, p);
            } else if (type.equals("next")) {
                c.drawRect(x + s * 0.7f, y - s * 0.9f, x + s, y + s * 0.9f, p);
                t.moveTo(x - s, y - s * 0.9f); t.lineTo(x + s * 0.6f, y); t.lineTo(x - s, y + s * 0.9f); t.close();
                c.drawPath(t, p);
            } else if (type.equals("back")) {
                p.setStyle(Paint.Style.STROKE);
                c.drawLine(x + s, y, x - s, y, p);
                c.drawLine(x - s, y, x - s * 0.1f, y - s * 0.9f, p);
                c.drawLine(x - s, y, x - s * 0.1f, y + s * 0.9f, p);
            } else if (type.equals("more")) {
                c.drawCircle(x, y - s * 0.8f, s * 0.16f, p);
                c.drawCircle(x, y, s * 0.16f, p);
                c.drawCircle(x, y + s * 0.8f, s * 0.16f, p);
            } else if (type.equals("liste")) {
                p.setStyle(Paint.Style.STROKE);
                c.drawLine(x - s * 0.2f, y - s * 0.7f, x + s, y - s * 0.7f, p);
                c.drawLine(x - s * 0.2f, y, x + s, y, p);
                c.drawLine(x - s, y + s * 0.7f, x + s, y + s * 0.7f, p);
                p.setStyle(Paint.Style.FILL);
                t.moveTo(x - s, y - s * 1.0f); t.lineTo(x - s * 0.4f, y - s * 0.7f); t.lineTo(x - s, y - s * 0.4f); t.close();
                c.drawPath(t, p);
            } else if (type.equals("verrou") || type.equals("deverrou")) {
                p.setStyle(Paint.Style.FILL);
                c.drawRoundRect(new RectF(x - s * 0.8f, y - s * 0.1f, x + s * 0.8f, y + s * 0.9f), s * 0.2f, s * 0.2f, p);
                p.setStyle(Paint.Style.STROKE);
                float dec = type.equals("verrou") ? 0 : s * 0.7f;
                c.drawArc(new RectF(x - s * 0.5f + dec, y - s * 1.0f, x + s * 0.5f + dec, y + s * 0.2f), 180, 180, false, p);
                c.drawLine(x - s * 0.5f + dec, y - s * 0.4f, x - s * 0.5f + dec, y - s * 0.1f, p);
                if (type.equals("verrou")) c.drawLine(x + s * 0.5f, y - s * 0.4f, x + s * 0.5f, y - s * 0.1f, p);
            } else if (type.equals("son") || type.equals("muet")) {
                t.moveTo(x - s, y - s * 0.4f); t.lineTo(x - s * 0.5f, y - s * 0.4f); t.lineTo(x, y - s * 0.9f);
                t.lineTo(x, y + s * 0.9f); t.lineTo(x - s * 0.5f, y + s * 0.4f); t.lineTo(x - s, y + s * 0.4f); t.close();
                c.drawPath(t, p);
                p.setStyle(Paint.Style.STROKE);
                if (type.equals("son")) {
                    c.drawArc(new RectF(x - s * 0.3f, y - s * 0.5f, x + s * 0.7f, y + s * 0.5f), -50, 100, false, p);
                    c.drawArc(new RectF(x - s * 0.3f, y - s * 0.95f, x + s * 1.15f, y + s * 0.95f), -50, 100, false, p);
                } else {
                    c.drawLine(x + s * 0.3f, y - s * 0.4f, x + s, y + s * 0.4f, p);
                    c.drawLine(x + s, y - s * 0.4f, x + s * 0.3f, y + s * 0.4f, p);
                }
            } else if (type.equals("rotation")) {
                p.setStyle(Paint.Style.STROKE);
                c.drawArc(new RectF(x - s * 0.9f, y - s * 0.9f, x + s * 0.9f, y + s * 0.9f), -40, 280, false, p);
                p.setStyle(Paint.Style.FILL);
                t.moveTo(x + s * 0.9f, y - s * 0.9f); t.lineTo(x + s * 0.9f, y - s * 0.1f); t.lineTo(x + s * 0.15f, y - s * 0.5f); t.close();
                c.drawPath(t, p);
            }
        }
    }

    private Icone icone(String type, int taille) {
        Icone i = new Icone(this, type);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(taille), dp(taille));
        i.setLayoutParams(lp);
        return i;
    }

    private TextView texte(String s, int taille) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(Color.WHITE);
        t.setTextSize(taille);
        return t;
    }

    // ------------------------------------------------------------------ construction
    @Override
    protected void onCreate(Bundle etat) {
        super.onCreate(etat);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON | WindowManager.LayoutParams.FLAG_FULLSCREEN);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR);

        String chemin = getIntent().getStringExtra("chemin");
        try {
            String json = getIntent().getStringExtra("liste");
            if (json != null) {
                JSONArray a = new JSONArray(json);
                for (int k = 0; k < a.length(); k++) liste.add(a.getString(k));
            }
        } catch (Exception e) {
            liste.clear();
        }
        if (liste.isEmpty() && chemin != null) liste.add(chemin);
        index = Math.max(0, Math.min(getIntent().getIntExtra("index", 0), liste.size() - 1));
        if (getIntent().getBooleanExtra("boucle", false)) mode = 1;
        if (etat != null) {
            position = etat.getInt("position", 0);
            enLecture = etat.getBoolean("lecture", true);
            index = etat.getInt("index", index);
            mode = etat.getInt("mode", mode);
            remplir = etat.getBoolean("remplir", false);
            vitesse = etat.getInt("vitesse", vitesse);
            muet = etat.getBoolean("muet", false);
            paysage = etat.getBoolean("paysage", false);
        }
        if (liste.isEmpty()) {
            finish();
            return;
        }

        FrameLayout racine = new FrameLayout(this);
        racine.setBackgroundColor(Color.BLACK);
        video = new VideoView(this);
        racine.addView(video, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));

        // barre du haut : retour, titre, menu
        LinearLayout haut = new LinearLayout(this);
        haut.setOrientation(LinearLayout.HORIZONTAL);
        haut.setGravity(Gravity.CENTER_VERTICAL);
        haut.setBackgroundColor(0x99000000);
        haut.setPadding(dp(8), dp(30), dp(8), dp(6));
        Icone retour = icone("back", 44);
        retour.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { finish(); } });
        titre = texte("", 15);
        titre.setSingleLine(true);
        titre.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        LinearLayout.LayoutParams lt = new LinearLayout.LayoutParams(0, -2, 1f);
        lt.setMargins(dp(8), 0, dp(8), 0);
        Icone plus = icone("more", 44);
        plus.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { menu(); } });
        haut.addView(retour);
        haut.addView(titre, lt);
        haut.addView(plus);
        barreHaut = haut;
        racine.addView(haut, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP));

        // colonne de gauche : verrou, son
        LinearLayout gauche = new LinearLayout(this);
        gauche.setOrientation(LinearLayout.VERTICAL);
        iSon = icone(muet ? "muet" : "son", 46);
        iSon.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { basculerSon(); } });
        iVerrou = icone("verrou", 46);
        iVerrou.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { verrouiller(true); } });
        gauche.addView(iSon);
        gauche.addView(iVerrou);
        colonneGauche = gauche;
        racine.addView(gauche, new FrameLayout.LayoutParams(-2, -2, Gravity.LEFT | Gravity.CENTER_VERTICAL));

        // colonne de droite : rotation
        LinearLayout droite = new LinearLayout(this);
        droite.setOrientation(LinearLayout.VERTICAL);
        Icone rot = icone("rotation", 46);
        rot.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { pivoter(); } });
        droite.addView(rot);
        colonneDroite = droite;
        racine.addView(droite, new FrameLayout.LayoutParams(-2, -2, Gravity.RIGHT | Gravity.CENTER_VERTICAL));

        // deverrouillage (visible seulement quand les commandes sont verrouillees)
        Icone deverrou = icone("deverrou", 52);
        deverrou.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { verrouiller(false); } });
        boutonVerrou = deverrou;
        boutonVerrou.setVisibility(View.GONE);
        racine.addView(deverrou, new FrameLayout.LayoutParams(-2, -2, Gravity.LEFT | Gravity.CENTER_VERTICAL));

        // barre du bas
        LinearLayout bas = new LinearLayout(this);
        bas.setOrientation(LinearLayout.VERTICAL);
        bas.setBackgroundColor(0x99000000);
        bas.setPadding(dp(12), dp(6), dp(12), dp(14));
        LinearLayout ligneTemps = new LinearLayout(this);
        ligneTemps.setGravity(Gravity.CENTER_VERTICAL);
        tempsActuel = texte("00:00", 12);
        tempsTotal = texte("00:00", 12);
        progression = new SeekBar(this);
        progression.setMax(1000);
        ligneTemps.addView(tempsActuel);
        ligneTemps.addView(progression, new LinearLayout.LayoutParams(0, dp(36), 1f));
        ligneTemps.addView(tempsTotal);
        bas.addView(ligneTemps);

        LinearLayout commandes = new LinearLayout(this);
        commandes.setGravity(Gravity.CENTER_VERTICAL);
        boutonVitesse = texte("1.0X", 15);
        boutonVitesse.setPadding(dp(8), dp(8), dp(8), dp(8));
        boutonVitesse.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { changerVitesse(); } });
        Icone prec = icone("prev", 52);
        prec.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { aller(-1); } });
        iPlay = icone("pause", 64);
        iPlay.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { basculerLecture(); } });
        Icone suiv = icone("next", 52);
        suiv.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { aller(1); } });
        Icone lst = icone("liste", 46);
        lst.setOnClickListener(new View.OnClickListener() { public void onClick(View v) { choisirDansListe(); } });
        View e1 = new View(this), e2 = new View(this), e3 = new View(this), e4 = new View(this);
        commandes.addView(boutonVitesse, new LinearLayout.LayoutParams(dp(56), -2));
        commandes.addView(e1, new LinearLayout.LayoutParams(0, 1, 1f));
        commandes.addView(prec);
        commandes.addView(e2, new LinearLayout.LayoutParams(dp(14), 1));
        commandes.addView(iPlay);
        commandes.addView(e3, new LinearLayout.LayoutParams(dp(14), 1));
        commandes.addView(suiv);
        commandes.addView(e4, new LinearLayout.LayoutParams(0, 1, 1f));
        commandes.addView(lst);
        bas.addView(commandes);
        barreBas = bas;
        racine.addView(bas, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));

        // indicateur de volume / luminosite pendant le balayage
        indicateur = texte("", 18);
        indicateur.setBackgroundColor(0xB3000000);
        indicateur.setPadding(dp(16), dp(10), dp(16), dp(10));
        indicateur.setVisibility(View.GONE);
        racine.addView(indicateur, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));

        // toucher : afficher / masquer ; glisser a gauche : luminosite ; a droite : volume
        racine.setOnTouchListener(new View.OnTouchListener() {
            public boolean onTouch(View v, MotionEvent ev) { return toucher(v, ev); }
        });
        video.setOnTouchListener(new View.OnTouchListener() {
            public boolean onTouch(View v, MotionEvent ev) { return false; }
        });
        video.setClickable(false);
        setContentView(racine);

        progression.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int valeur, boolean utilisateur) {
                if (utilisateur) tempsActuel.setText(format(valeur / 1000f * video.getDuration()));
            }
            public void onStartTrackingTouch(SeekBar s) { glisse = true; }
            public void onStopTrackingTouch(SeekBar s) {
                glisse = false;
                if (video.getDuration() > 0) video.seekTo((int) (s.getProgress() / 1000f * video.getDuration()));
            }
        });
        video.setOnPreparedListener(new MediaPlayer.OnPreparedListener() {
            public void onPrepared(MediaPlayer mp) {
                lecteur = mp;
                mp.setVolume(muet ? 0f : 1f, muet ? 0f : 1f);
                tempsTotal.setText(format(video.getDuration()));
                if (position > 0) { video.seekTo(position); position = 0; }
                if (enLecture) { video.start(); appliquerVitesse(); }
                majIconeLecture();
                video.post(new Runnable() { public void run() { appliquerFormat(); } });
            }
        });
        video.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
            public void onLayoutChange(View v, int g, int h, int d, int b, int og, int oh, int od, int ob) {
                v.post(new Runnable() { public void run() { appliquerFormat(); } });
            }
        });
        video.setOnCompletionListener(new MediaPlayer.OnCompletionListener() {
            public void onCompletion(MediaPlayer mp) { fin(); }
        });
        video.setOnErrorListener(new MediaPlayer.OnErrorListener() {
            public boolean onError(MediaPlayer mp, int what, int extra) {
                Toast.makeText(VideoActivity.this, "Cette vid\u00e9o ne peut pas \u00eatre lue.", Toast.LENGTH_LONG).show();
                if (liste.size() > 1) aller(1); else finish();
                return true;
            }
        });
        if (paysage) setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE);
        majBoutonVitesse();
        ouvrir();
        dernierContact = System.currentTimeMillis();
        horloge.post(tic);
    }

    private final Runnable tic = new Runnable() {
        public void run() {
            if (video != null) {
                int d = video.getDuration(), p = video.getCurrentPosition();
                if (!glisse && d > 0) {
                    progression.setProgress((int) (1000L * p / d));
                    tempsActuel.setText(format(p));
                }
                if (!verrouille && video.isPlaying() && System.currentTimeMillis() - dernierContact > 3500
                        && barreBas.getVisibility() == View.VISIBLE) {
                    montrerCommandes(false);
                }
            }
            horloge.postDelayed(this, 300);
        }
    };

    // ------------------------------------------------------------------ actions
    private void ouvrir() {
        String c = liste.get(index);
        titre.setText(new File(c).getName() + (liste.size() > 1 ? "   (" + (index + 1) + "/" + liste.size() + ")" : ""));
        progression.setProgress(0);
        video.setVideoPath(c);
    }

    private void fin() {
        if (mode == 1) {
            video.seekTo(0);
            video.start();
            appliquerVitesse();
        } else if (index < liste.size() - 1) {
            index++;
            enLecture = true;
            ouvrir();
        } else if (mode == 2 && liste.size() > 1) {
            index = 0;
            enLecture = true;
            ouvrir();
        } else if (mode == 2) {
            video.seekTo(0);
            video.start();
        } else {
            finish();
        }
    }

    private void aller(int delta) {
        if (liste.size() < 2) {
            video.seekTo(0);
            return;
        }
        index = (index + delta + liste.size()) % liste.size();
        enLecture = true;
        ouvrir();
        dernierContact = System.currentTimeMillis();
    }

    private void basculerLecture() {
        if (video.isPlaying()) { video.pause(); enLecture = false; }
        else { video.start(); enLecture = true; appliquerVitesse(); }
        majIconeLecture();
        dernierContact = System.currentTimeMillis();
    }

    private void majIconeLecture() {
        iPlay.type = video.isPlaying() ? "pause" : "play";
        iPlay.invalidate();
    }

    private void changerVitesse() {
        vitesse = (vitesse + 1) % VITESSES.length;
        majBoutonVitesse();
        appliquerVitesse();
        dernierContact = System.currentTimeMillis();
    }

    private void majBoutonVitesse() {
        boutonVitesse.setText(String.format(Locale.US, "%.2fX", VITESSES[vitesse]).replace("0X", "X").replace(".50X", ".5X"));
    }

    private void appliquerVitesse() {
        // la vitesse ne se regle que pendant la lecture (sur certains appareils, la regler en pause relance le son)
        if (lecteur != null && Build.VERSION.SDK_INT >= 23 && video.isPlaying()) {
            try {
                lecteur.setPlaybackParams(new PlaybackParams().setSpeed(VITESSES[vitesse]));
            } catch (Exception ignore) { }
        }
    }

    private void basculerSon() {
        muet = !muet;
        if (lecteur != null) lecteur.setVolume(muet ? 0f : 1f, muet ? 0f : 1f);
        iSon.type = muet ? "muet" : "son";
        iSon.invalidate();
        dernierContact = System.currentTimeMillis();
    }

    private boolean toucher(View v, MotionEvent ev) {
        AudioManager audio = (AudioManager) getSystemService(AUDIO_SERVICE);
        int max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        boolean gauche = departX < v.getWidth() / 2f;
        switch (ev.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                departX = ev.getX();
                departY = ev.getY();
                balayage = false;
                if (departX < v.getWidth() / 2f) {
                    float l = getWindow().getAttributes().screenBrightness;
                    departNiveau = l < 0 ? 0.5f : l;
                } else {
                    departNiveau = audio.getStreamVolume(AudioManager.STREAM_MUSIC) / (float) max;
                }
                return true;
            case MotionEvent.ACTION_MOVE:
                float dy = departY - ev.getY();
                // les bords haut et bas sont laisses aux gestes d'Android
                if (!balayage && !verrouille && departY > dp(48) && departY < v.getHeight() - dp(48)
                        && Math.abs(dy) > dp(16) && Math.abs(dy) > Math.abs(ev.getX() - departX)) balayage = true;
                if (balayage) {
                    float n = Math.max(0f, Math.min(1f, departNiveau + dy / (v.getHeight() * 0.7f)));
                    if (gauche) {
                        WindowManager.LayoutParams p = getWindow().getAttributes();
                        p.screenBrightness = Math.max(0.02f, n);
                        getWindow().setAttributes(p);
                    } else {
                        audio.setStreamVolume(AudioManager.STREAM_MUSIC, Math.round(n * max), 0);
                        if (muet && dy > 0) basculerSon();
                    }
                    indicateur.setText((gauche ? "Luminosit\u00e9 " : "Volume ") + Math.round(n * 100) + " %");
                    indicateur.setVisibility(View.VISIBLE);
                }
                return true;
            case MotionEvent.ACTION_UP:
                if (!balayage) basculerCommandes();
                indicateur.setVisibility(View.GONE);
                return true;
            case MotionEvent.ACTION_CANCEL:
                indicateur.setVisibility(View.GONE);
                return true;
        }
        return true;
    }

    private void appliquerFormat() {
        View r = (View) video.getParent();
        float e = 1f;
        if (remplir && r != null && video.getWidth() > 0 && video.getHeight() > 0)
            e = Math.max(r.getWidth() / (float) video.getWidth(), r.getHeight() / (float) video.getHeight());
        video.setScaleX(e);
        video.setScaleY(e);
    }

    private void pivoter() {
        paysage = !paysage;
        setRequestedOrientation(paysage ? ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE : ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
    }

    private void verrouiller(boolean oui) {
        verrouille = oui;
        montrerCommandes(!oui);
        boutonVerrou.setVisibility(oui ? View.VISIBLE : View.GONE);
        dernierContact = System.currentTimeMillis();
    }

    private void montrerCommandes(boolean oui) {
        int v = oui ? View.VISIBLE : View.GONE;
        barreHaut.setVisibility(v);
        barreBas.setVisibility(v);
        colonneGauche.setVisibility(v);
        colonneDroite.setVisibility(v);
    }

    private void basculerCommandes() {
        if (verrouille) {
            boutonVerrou.setVisibility(boutonVerrou.getVisibility() == View.VISIBLE ? View.GONE : View.VISIBLE);
            return;
        }
        montrerCommandes(barreBas.getVisibility() != View.VISIBLE);
        dernierContact = System.currentTimeMillis();
    }

    private void choisirDansListe() {
        String[] noms = new String[liste.size()];
        for (int k = 0; k < noms.length; k++) noms[k] = (k == index ? "\u25B6  " : "") + new File(liste.get(k)).getName();
        new AlertDialog.Builder(this).setTitle("Liste de lecture")
                .setItems(noms, new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int quel) { index = quel; enLecture = true; ouvrir(); }
                }).show();
    }

    private void menu() {
        final String[] choix = {MODES[mode], "D\u00e9tails de la vid\u00e9o",
                remplir ? "Format : adapter \u00e0 l'\u00e9cran" : "Format : plein \u00e9cran (recadr\u00e9)"};
        new AlertDialog.Builder(this).setItems(choix, new DialogInterface.OnClickListener() {
            public void onClick(DialogInterface d, int quel) {
                if (quel == 0) {
                    mode = (mode + 1) % MODES.length;
                    Toast.makeText(VideoActivity.this, MODES[mode], Toast.LENGTH_SHORT).show();
                } else if (quel == 2) {
                    remplir = !remplir;
                    appliquerFormat();
                } else {
                    details();
                }
            }
        }).show();
    }

    private void details() {
        File f = new File(liste.get(index));
        String s = "Nom : " + f.getName() + "\nTaille : " + (f.length() / 1024) + " Ko"
                + "\nDur\u00e9e : " + format(video.getDuration())
                + (lecteur != null ? "\nR\u00e9solution : " + lecteur.getVideoWidth() + " \u00d7 " + lecteur.getVideoHeight() : "")
                + "\nEmplacement : " + f.getParent();
        new AlertDialog.Builder(this).setTitle("D\u00e9tails").setMessage(s).setPositiveButton("OK", null).show();
    }

    private String format(float ms) {
        int s = (int) (ms / 1000);
        return String.format(Locale.US, "%02d:%02d", s / 60, s % 60);
    }

    // ------------------------------------------------------------------ cycle de vie
    @Override
    protected void onSaveInstanceState(Bundle o) {
        super.onSaveInstanceState(o);
        if (video != null) {
            o.putInt("position", video.getCurrentPosition());
            o.putBoolean("lecture", video.isPlaying());
        }
        o.putInt("index", index);
        o.putInt("mode", mode);
        o.putBoolean("remplir", remplir);
        o.putInt("vitesse", vitesse);
        o.putBoolean("muet", muet);
        o.putBoolean("paysage", paysage);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (video != null && video.isPlaying()) {
            position = video.getCurrentPosition();
            enLecture = true;
            video.pause();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (video != null && position > 0) {
            video.seekTo(position);
            if (enLecture) { video.start(); appliquerVitesse(); }
            position = 0;
        }
    }

    @Override
    protected void onDestroy() {
        horloge.removeCallbacksAndMessages(null);
        if (video != null) video.stopPlayback();
        super.onDestroy();
    }
}
