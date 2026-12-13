"""Collegamenti con Wikimedia Commons e OpenStreetMap.

Commons: dato il nome o l'indirizzo di un file, ricava autore, licenza e pagina di provenienza
e scarica una copia ridotta dell'immagine. Le licenze non compatibili con CC BY-SA 4.0
(NC, ND, solo GFDL, «fair use») vengono rifiutate.

OpenStreetMap: disegna una carta statica per il PDF a partire dalle tile del server di
openstreetmap.org, con la dicitura richiesta dalla licenza ODbL. Le tile restano in cache, così
ogni carta si scarica una volta sola, come chiedono le regole d'uso del servizio.
"""
from __future__ import annotations

import hashlib
import html
import json
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
AGENTE = "EdizioniLibere/1.0 (+https://edizionilibere.eu; libri scolastici liberi)"
CREDITO_OSM = "© OpenStreetMap contributors"
URL_OSM = "https://www.openstreetmap.org/copyright"


class ErroreConnettore(Exception):
    pass


def _scarica(url: str, tentativi: int = 4) -> bytes:
    for k in range(tentativi):
        req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k + 1 < tentativi:
                time.sleep(3 * (k + 1))
                continue
            raise ErroreConnettore(f"{url}: HTTP {e.code}") from e
        except OSError as e:
            if k + 1 < tentativi:
                time.sleep(2)
                continue
            raise ErroreConnettore(f"{url}: {e}") from e
    raise ErroreConnettore(url)


# ------------------------------------------------------------------ Wikimedia Commons

def titolo_commons(rif: str) -> str:
    """'File:Nome.jpg' da un indirizzo di Commons, da 'File:Nome.jpg' o da 'Nome.jpg'."""
    rif = rif.strip()
    if rif.startswith("http"):
        percorso = urllib.parse.urlparse(rif).path
        rif = urllib.parse.unquote(percorso.rsplit("/wiki/", 1)[-1])
    rif = rif.replace("_", " ")
    return rif if rif.lower().startswith("file:") else f"File:{rif}"


def licenza_da_commons(nome: str) -> str | None:
    """Codice di licenza del progetto, o None se non ammessa."""
    n = nome.strip().upper().replace("-", " ")
    if re.search(r"\bNC\b|\bND\b|NON.?COMMERCIAL|NO.?DERIV", n):
        return None
    if n.startswith("CC0"):
        return "CC0-1.0"
    if n.startswith("PUBLIC DOMAIN") or n in {"PD", "PUBBLICO DOMINIO"} or n.startswith("PD "):
        return "pubblico-dominio"
    m = re.match(r"CC BY( SA)? (\d\.\d)", n)
    if m and m.group(2) in {"2.0", "2.5", "3.0", "4.0"}:
        return f"CC-BY{'-SA' if m.group(1) else ''}-{m.group(2)}"
    return None


def _testo(v: str) -> str:
    v = re.sub(r"<[^>]+>", " ", v or "")
    return re.sub(r"\s+", " ", html.unescape(v)).strip()


def commons(rif: str, larghezza: int = 1600) -> dict:
    """Metadati di un file di Commons (in cache su disco)."""
    titolo = titolo_commons(rif)
    chiave = hashlib.sha1(f"{titolo}|{larghezza}".encode()).hexdigest()[:16]
    cache = CACHE / "commons" / f"{chiave}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    q = urllib.parse.urlencode({"action": "query", "titles": titolo, "prop": "imageinfo", "format": "json",
                                "formatversion": 2, "iiprop": "url|extmetadata|mime", "iiurlwidth": larghezza})
    dati = json.loads(_scarica(f"https://commons.wikimedia.org/w/api.php?{q}"))
    pag = dati["query"]["pages"][0]
    if pag.get("missing") or not pag.get("imageinfo"):
        raise ErroreConnettore(f"file non trovato su Commons: {titolo}")
    ii = pag["imageinfo"][0]
    md = {k: v.get("value", "") for k, v in ii.get("extmetadata", {}).items()}
    nome_lic = _testo(md.get("LicenseShortName", ""))
    info = {
        "titolo": pag["title"],
        "pagina": ii["descriptionurl"],
        "url": ii.get("thumburl") or ii["url"],
        "mime": ii.get("mime", ""),
        "autore": _testo(md.get("Artist", "")) or _testo(md.get("Credit", "")) or "autore non indicato",
        "licenza_commons": nome_lic,
        "licenza": licenza_da_commons(nome_lic),
        "descrizione": _testo(md.get("ImageDescription", ""))[:300],
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return info


def file_commons(info: dict, nome: str) -> Path:
    """Copia locale (in cache) dell'immagine ridotta."""
    dest = CACHE / "commons" / "file" / nome
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(_scarica(info["url"]))
    return dest


# ------------------------------------------------------------------ OpenStreetMap

TILE = 256


def _tile_xy(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def _tile(z: int, x: int, y: int):
    from PIL import Image
    n = 2 ** z
    x %= n
    dest = CACHE / "tiles" / str(z) / str(x) / f"{y}.png"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(_scarica(f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"))
        time.sleep(0.2)
    return Image.open(dest).convert("RGB")


def mappa_statica(lat: float, lon: float, zoom: int, dest: Path, larghezza: int = 1200, altezza: int = 700,
                  marcatore: bool = True) -> Path:
    """Carta statica centrata su lat/lon con la dicitura © OpenStreetMap contributors."""
    from PIL import Image, ImageDraw, ImageFont
    if dest.exists():
        return dest
    cx, cy = _tile_xy(lat, lon, zoom)
    px, py = cx * TILE - larghezza / 2, cy * TILE - altezza / 2
    img = Image.new("RGB", (larghezza, altezza), "white")
    for ty in range(int(py // TILE), int((py + altezza) // TILE) + 1):
        if not 0 <= ty < 2 ** zoom:
            continue
        for tx in range(int(px // TILE), int((px + larghezza) // TILE) + 1):
            img.paste(_tile(zoom, tx, ty), (int(tx * TILE - px), int(ty * TILE - py)))
    d = ImageDraw.Draw(img)
    if marcatore:
        x, y = larghezza / 2, altezza / 2
        d.ellipse((x - 11, y - 11, x + 11, y + 11), fill="#c8361f", outline="white", width=4)
    font_path = ROOT / "stile" / "font" / "atkinson-hyperlegible" / "AtkinsonHyperlegible-Regular.ttf"
    font = ImageFont.truetype(str(font_path), 20) if font_path.exists() else ImageFont.load_default()
    testo = f"{CREDITO_OSM} · dati ODbL · openstreetmap.org/copyright"
    w = d.textlength(testo, font=font)
    d.rectangle((larghezza - w - 20, altezza - 34, larghezza, altezza), fill=(255, 255, 255))
    d.text((larghezza - w - 10, altezza - 30), testo, fill=(22, 33, 43), font=font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest)
    return dest


# ------------------------------------------------------------------ colori dei libri

# Colori delle copertine: scuri abbastanza da reggere il testo bianco (contrasto AA)
COLORI_LIBRI = ["#9b2f2f", "#2f4a8f", "#3d6b3a", "#8a5a0b", "#6b3f7a", "#a04a1e", "#7a2f5a", "#5b6b1f"]


def colore_libro(identificativo: str, scelto: str | None = None) -> str:
    """Il colore indicato nel manifest (libro.colore) o, se manca, uno della tavolozza scelto dal nome del libro."""
    if scelto and re.fullmatch(r"#[0-9a-fA-F]{6}", scelto):
        return scelto
    return COLORI_LIBRI[int(hashlib.sha1(identificativo.encode()).hexdigest(), 16) % len(COLORI_LIBRI)]
