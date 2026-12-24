"""Catalogue des formats reconnus par KoraStudio et type de chaque fichier (image, audio, vidéo, document)."""
import os

IMAGES = (
    "jpg jpeg jpe jfif png apng gif webp bmp dib tif tiff heic heif avif ico icns svg svgz ppm pgm pbm pnm pcx tga "
    "psd xcf jp2 j2k jpx jxl exr hdr dds wbmp xbm xpm sgi rgb ras cur raw dng cr2 cr3 nef nrw arw srf sr2 orf rw2 "
    "raf pef srw x3f 3fr erf kdc mrw dcr mef mos"
).split()

AUDIO = (
    "mp3 wav wave m4a aac ogg oga opus flac wma aiff aif aifc amr awb 3ga mid midi kar ac3 eac3 dts mka mp2 mpa "
    "ape wv tta caf au snd ra rm gsm voc 8svx weba m4b m4r spx tak mpc oma dsf dff pcm raw "
    "mp1 mpga adts adx aax dvf msv sbc sln vox w64 wem xm s3m it aa3 at3"
).split()

VIDEOS = (
    "mp4 m4v mkv avi mov webm 3gp 3g2 flv f4v wmv asf mpg mpeg mpe m2v m2ts mts ts vob ogv ogm divx xvid rm rmvb "
    "qt mxf dv dvr-ms evo f4p f4a gifv h264 h265 hevc avs bik drc mj2 mk3d nsv nuv amv mpv roq smk svi trp tp "
    "vp8 vp9 yuv y4m 264 265 mod tod wtv rec"
).split()

DOCUMENTS = (
    "pdf doc docx docm dot dotx dotm odt ott rtf txt text md markdown rst tex latex log csv tsv xls xlsx xlsm xlsb "
    "xlt xltx ods ots ppt pptx pptm pps ppsx pot potx odp otp odg odf epub mobi azw azw3 fb2 djvu xps oxps cbz cbr "
    "html htm xhtml mhtml mht xml xsl xslt json jsonl yaml yml toml ini cfg conf properties env srt vtt sub ass ssa "
    "lrc ics vcf vcard eml msg mbox wpd wps pages numbers key sxw sxc sxi sdw sdc sdd abw zabw lyx nfo diz asc "
    "py pyw ipynb js mjs ts_ tsx jsx java kt kts c h cpp hpp cc cs go rs rb php pl lua swift sql sh bash bat cmd "
    "ps1 gradle css scss sass less vue svelte r jl m dart scala hs ex erl asm s v vhd tex bib sty cls dtd rss atom "
    "opml gpx kml kmz geojson gedcom ged"
).split()

ARCHIVES_DOC = ("zip",)  # non listés comme documents

# types dont on peut afficher le contenu comme texte
TEXTE_LISIBLE = set(
    "txt text md markdown rst tex latex log csv tsv json jsonl yaml yml toml ini cfg conf properties env srt vtt sub "
    "ass ssa lrc ics vcf vcard xml xsl xslt html htm xhtml py pyw js mjs jsx tsx java kt kts c h cpp hpp cc cs go rs "
    "rb php pl lua swift sql sh bash bat cmd ps1 gradle css scss sass less vue svelte r jl dart scala hs ex erl asm "
    "bib sty cls dtd rss atom opml gpx kml geojson nfo diz asc ged gedcom".split())

_TYPES = {}
for _nom, _liste in (("document", DOCUMENTS), ("image", IMAGES), ("video", VIDEOS), ("audio", AUDIO)):
    for _e in _liste:  # les derniers gagnent : ts/raw/m... sont tranchés plus bas
        _TYPES[_e] = _nom
_TYPES["ts"] = "video"
_TYPES["raw"] = "image"
_TYPES["pcm"] = "audio"
_TYPES["m"] = "document"
_TYPES["s"] = "document"
_TYPES["v"] = "document"
_TYPES.pop("ts_", None)

NOMS = {"image": "Photos", "audio": "Audio", "video": "Vidéos", "document": "Documents"}


def extension(chemin):
    return os.path.splitext(str(chemin))[1].lower().lstrip(".")


def type_de(chemin):
    """'image', 'audio', 'video', 'document' ou None."""
    return _TYPES.get(extension(chemin))


def extensions_de(type_):
    liste = {"image": IMAGES, "audio": AUDIO, "video": VIDEOS, "document": DOCUMENTS}[type_]
    return sorted({e for e in liste if _TYPES.get(e) == type_})


def motifs(type_):
    """['*.jpg', ...] pour le sélecteur."""
    return [f"*.{e}" for e in extensions_de(type_)]


def tous_motifs():
    return [f"*.{e}" for e in sorted(_TYPES)]


def affichable_par_pil(chemin):
    return extension(chemin) in {"jpg", "jpeg", "jpe", "jfif", "png", "apng", "gif", "webp", "bmp", "dib", "tif",
                                 "tiff", "heic", "heif", "avif", "ico", "ppm", "pgm", "pbm", "pnm", "pcx", "tga",
                                 "psd", "jp2", "j2k", "jpx", "dds", "sgi", "xbm", "xpm"}


def taille_lisible(n):
    n = float(n)
    for u in ("o", "Ko", "Mo", "Go"):
        if n < 1024 or u == "Go":
            return f"{n:.0f} {u}" if u == "o" else f"{n:.1f} {u}".replace(".0 ", " ")
        n /= 1024.0
