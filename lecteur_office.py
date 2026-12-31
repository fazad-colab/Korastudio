"""Texte des documents Office (DOCX, XLSX, PPTX, PPT, et WPS au format récent), sans Java."""
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

MAX_XML = 30_000_000      # protège la mémoire contre les archives piégées
EXTENSIONS = ("docx", "docm", "dotx", "doc", "wps", "wpt", "xlsx", "xlsm", "xltx", "xls", "et",
              "pptx", "pptm", "ppsx", "potx", "ppt", "pps", "dps")


def _nom(e):
    return e.tag.rsplit("}", 1)[-1]


def _xml(z, nom):
    if z.getinfo(nom).file_size > MAX_XML:
        raise ValueError("document trop volumineux")
    return ET.fromstring(z.read(nom))


def _paragraphe(p):
    morceaux = []
    for e in p.iter():
        n = _nom(e)
        if n == "t":
            morceaux.append(e.text or "")
        elif n == "tab":
            morceaux.append("    ")
        elif n in ("br", "cr"):
            morceaux.append("\n")
    return "".join(morceaux)


def _word(z):
    corps = next(e for e in _xml(z, "word/document.xml") if _nom(e) == "body")
    lignes = []
    for bloc in corps:
        if _nom(bloc) == "tbl":
            for tr in (e for e in bloc if _nom(e) == "tr"):
                lignes.append(" | ".join(" ".join(_paragraphe(p) for p in tc.iter() if _nom(p) == "p")
                                         for tc in tr if _nom(tc) == "tc"))
        else:
            lignes += [_paragraphe(p) for p in bloc.iter() if _nom(p) == "p"]
    return "\n".join(lignes)


def _numero(nom):
    return int(re.findall(r"\d+", nom)[-1])


def _excel(z):
    noms = z.namelist()
    communs = []
    if "xl/sharedStrings.xml" in noms:
        communs = ["".join(t.text or "" for t in si.iter() if _nom(t) == "t")
                   for si in _xml(z, "xl/sharedStrings.xml")]
    titres = [e.get("name") for e in _xml(z, "xl/workbook.xml").iter() if _nom(e) == "sheet"]
    feuilles = sorted((n for n in noms if re.match(r"xl/worksheets/sheet\d+\.xml$", n)), key=_numero)
    lignes = []
    for i, nom in enumerate(feuilles):
        lignes.append("=== %s ===" % (titres[i] if i < len(titres) else i + 1))
        for row in (e for e in _xml(z, nom).iter() if _nom(e) == "row"):
            cellules = {}
            for c in row:
                ref = re.match(r"[A-Z]+", c.get("r", ""))
                col = 0
                for lettre in ref.group() if ref else "":
                    col = col * 26 + ord(lettre) - 64
                v = next((e.text or "" for e in c if _nom(e) == "v"), "")
                if c.get("t") == "s" and v:
                    v = communs[int(v)]
                elif c.get("t") == "inlineStr":
                    v = "".join(t.text or "" for t in c.iter() if _nom(t) == "t")
                cellules[col or len(cellules) + 1] = v
            if cellules:
                lignes.append("%s:  " % row.get("r", "") +
                              " | ".join(cellules.get(k, "") for k in range(1, min(max(cellules), 60) + 1)))
            if len(lignes) > 5000:
                return "\n".join(lignes + ["… tableau tronqué."])
    return "\n".join(lignes)


def _powerpoint(z):
    diapos = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=_numero)
    lignes = []
    for i, nom in enumerate(diapos, 1):
        lignes.append("=== Diapositive %d ===" % i)
        lignes += [t for t in (_paragraphe(p) for p in _xml(z, nom).iter() if _nom(p) == "p") if t]
        lignes.append("")
    return "\n".join(lignes)


def _ppt_ancien(brut):
    """Ancien .ppt : lit les enregistrements de texte (ordre du fichier, notes et modèles compris)."""
    lignes = []
    for m in re.finditer(rb"\x00\x00([\xa0\xa8])\x0f", brut):
        debut = m.end() + 4
        if debut > len(brut):
            continue
        n = struct.unpack_from("<I", brut, m.end())[0]
        if 0 < n <= 20000 and debut + n <= len(brut):
            t = brut[debut:debut + n].decode("utf-16-le" if m.group(1) == b"\xa0" else "cp1252", "replace")
            lignes.append(t.replace("\r", "\n").replace("\x0b", "\n"))
    modele = re.compile(r"^(\*|Click to edit .*|(Second|Third|Fourth|Fifth) level|\w+ Outline Level|Cliquez .*modifier.*|"
                        r"(Deuxième|Troisième|Quatrième|Cinquième) niveau)$")
    return "\n".join(x for x in "\n".join(lignes).split("\n") if not modele.match(x.strip())).strip()


def lire(chemin, ext):
    """Texte du document, ou None s'il est dans un ancien format fermé ou illisible."""
    if zipfile.is_zipfile(chemin):          # le contenu compte, pas l'extension
        with zipfile.ZipFile(chemin) as z:
            noms = set(z.namelist())
            for repere, lecture in (("word/document.xml", _word), ("xl/workbook.xml", _excel),
                                    ("ppt/presentation.xml", _powerpoint)):
                if repere in noms:
                    return lecture(z)
        return None
    if ext in ("ppt", "pps", "dps"):
        with open(chemin, "rb") as f:
            return _ppt_ancien(f.read(40_000_000)) or None
    return None
