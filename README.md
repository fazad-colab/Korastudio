# KoraStudio 1.0.0

**Suite multimédia et utilitaire 100 % hors ligne pour Android** — Développée par **Fazad Nassur** (**OmniMath**).

KoraStudio est une application mobile tout-en-un conçue pour traiter, convertir, réparer et organiser vos photos, fichiers audio/vidéo et notes mathématiques directement sur votre appareil, **sans aucune connexion Internet** ni envoi de données vers un serveur externe.

---

## Fonctionnalités principales

### 1. Traitement & Conversion d'Images (20 formats)
* **Formats supportés :** `PNG`, `JPG`, `JPEG`, `WEBP`, `BMP`, `TIFF`, `GIF`, `ICO`, `PPM`, `PGM`, `PBM`, `TGA`, `PCX`, `SGI`, `EPS`, `DIB`, `MPO`, `DDS`, `CUR`, `XBM`.
* **Comparaison en direct :** Aperçu côte à côte (*Actuelle* vs *Résultat*) avec visionneuse plein écran et zoom tactile illimité.
* **Suppression & Remplacement d'arrière-plan :** Détourage automatique des fonds unis avec tolérance réglable ou remplacement par une couleur unie.
* **Retouche & Confidentialité :** Filtres (*Document* pour cahiers/tableaux, *Noir & Blanc*, *Sépia*, *Vif*, etc.), recadrage, floutage/pixelisation de zones sensibles, suppression des métadonnées **EXIF / GPS** et compression intelligente selon un poids cible en Ko.
* **Réparation d'images :** Détection du format binaire réel et récupération des fichiers corrompus ou mal étiquetés.

### 2. Audio & Vidéo
* **Découpage de précision :** Découpe à la milliseconde près (`00:01:23.456`) ou fractionnement automatique en morceaux égaux.
* **Extraction d'images (Frames) :** Extraction d'images depuis une vidéo selon une fréquence personnalisée.
* **Conversion :** Vidéo vers audio, vidéo vers vidéo et audio vers audio (via FFmpeg ou moteur natif WAV).

### 3. Notes & Formules en PDF
* Éditeur de notes hors ligne avec clavier rapide de **symboles mathématiques** (`√`, `π`, `∑`, `∫`, `∞`, `Δ`, `α`, `β`, etc.).
* Modèles intégrés (*Fiche de cours*, *Exercice corrigé*, *Formulaire*) et exportation directe en **PDF A4**.

### 4. Boîte à outils & Traçabilité
* **Générateur d'icônes Android / Play Store :** Génère automatiquement les dossiers `mipmap-*` (carrés et ronds), le visuel `1024x500` et l'icône `512x512`.
* **Création de GIF / WEBP animés** et **Collages photo**.
* **Signature numérique KoraStudio :** Chaque fichier généré intègre une signature cryptographique vérifiable directement dans l'application.

---

## Architecture du projet

```text
KoraStudio/
├── main.py                  # Point d'entrée de l'application Kivy
├── korastudio.py            # Interface utilisateur (Kivy)
├── moteur_korastudio.py     # Moteur de traitement 100 % hors ligne (Pillow / fpdf2)
├── parametres_omnimath.py   # Gestion des paramètres persistants et métadonnées
├── logo.png                 # Logo officiel de l'application
├── bg_dark.png              # Arrière-plan par défaut
├── buildozer.spec           # Configuration de compilation Android (arm64-v8a)
├── .github/workflows/       # Compilation automatisée de l'APK via GitHub Actions
├── LICENSE                  # Licence propriétaire (Tous droits réservés)
└── README.md                # Documentation du projet
