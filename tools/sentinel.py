#!/usr/bin/env python3
"""Immagini Sentinel-2 per i capitoli: colori naturali e falsi colori, ritagliate su un'area.

    python tools/sentinel.py --nome delta-po --bbox 12.20 44.80 12.65 45.05 \\
        --periodo 2025-06-01/2025-09-30 --dest moduli/geografia/fiumi-italia/immagini

Cerca l'acquisizione Sentinel-2 L2A con meno nuvole nel periodo indicato e salva:
  <nome>-colori-naturali.jpg  (bande 4, 3, 2: rosso, verde, blu)
  <nome>-falsi-colori.jpg     (bande 8, 4, 3: infrarosso vicino, rosso, verde; la vegetazione appare rossa)
e un file sentinel/<nome>.yml, accanto alla cartella delle immagini, con data, prodotto e dicitura di attribuzione da riportare nei crediti.

I dati sono gli stessi prodotti Sentinel-2 L2A distribuiti dal Copernicus Data Space Ecosystem:
qui si leggono dalla copia aperta in formato COG su AWS (catalogo Earth Search), che non richiede
credenziali. Licenza: Copernicus Sentinel data, accesso libero e gratuito; chi li modifica scrive
«Contains modified Copernicus Sentinel data [anno]».
"""
from __future__ import annotations

import argparse
import io
import json
import urllib.request
from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds
from PIL import Image

STAC = "https://earth-search.aws.element84.com/v1/search"


def cerca(bbox: list[float], periodo: str, nuvole: float) -> dict:
    corpo = {"collections": ["sentinel-2-l2a"], "bbox": bbox, "datetime": periodo.replace("/", "T00:00:00Z/") + "T23:59:59Z",
             "query": {"eo:cloud_cover": {"lt": nuvole}}, "limit": 50}
    req = urllib.request.Request(STAC, data=json.dumps(corpo).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        item = json.load(r)["features"]
    if not item:
        raise SystemExit("nessuna acquisizione trovata: allarga il periodo o la soglia di nuvole")
    # preferisce le acquisizioni che contengono tutta l'area, poi le meno nuvolose
    def copre(f):
        x0, y0, x1, y1 = f["bbox"]
        return x0 <= bbox[0] and y0 <= bbox[1] and x1 >= bbox[2] and y1 >= bbox[3]
    item.sort(key=lambda f: (not copre(f), f["properties"]["eo:cloud_cover"]))
    return item[0]


class FileRemoto(io.RawIOBase):
    """Lettura a blocchi di un file remoto con richieste HTTP Range: si scarica solo la parte che serve.
    Passa dalla libreria standard di Python, quindi rispetta proxy e certificati del sistema."""

    def __init__(self, url: str, blocco: int = 1 << 20):
        self.url, self.pos, self.blocco, self.cache = url, 0, blocco, {}
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
            self.size = int(r.headers["Content-Length"])

    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _blocco(self, i: int) -> bytes:
        if i not in self.cache:
            a = i * self.blocco
            req = urllib.request.Request(self.url, headers={"Range": f"bytes={a}-{min(a + self.blocco, self.size) - 1}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                self.cache[i] = r.read()
        return self.cache[i]

    def read(self, n: int = -1) -> bytes:
        n = self.size - self.pos if n < 0 else n
        out = bytearray()
        while n > 0 and self.pos < self.size:
            i = self.pos // self.blocco
            pezzo = self._blocco(i)[self.pos - i * self.blocco:][:n]
            out += pezzo
            self.pos += len(pezzo)
            n -= len(pezzo)
        return bytes(out)

    def readinto(self, b) -> int:
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)


def leggi(href: str, bbox: list[float]) -> np.ndarray:
    if True:
        with rasterio.open(FileRemoto(href)) as src:
            b = transform_bounds("EPSG:4326", src.crs, *bbox)
            w = from_bounds(*b, transform=src.transform)
            return src.read(1, window=w, boundless=True, fill_value=0).astype("float32")


def stira(a: np.ndarray, basso: float = 2, alto: float = 98) -> np.ndarray:
    validi = a[a > 0]
    lo, hi = np.percentile(validi, [basso, alto]) if validi.size else (0, 1)
    return (np.clip((a - lo) / max(hi - lo, 1), 0, 1) ** 0.9 * 255).astype("uint8")


def salva(bande: list[np.ndarray], dest: Path, larghezza: int) -> None:
    img = Image.fromarray(np.dstack([stira(b) for b in bande]))
    if img.width > larghezza:
        img = img.resize((larghezza, round(img.height * larghezza / img.width)), Image.LANCZOS)
    img.save(dest, quality=80)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nome", required=True)
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("OVEST", "SUD", "EST", "NORD"))
    ap.add_argument("--periodo", required=True, help="AAAA-MM-GG/AAAA-MM-GG")
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--nuvole", type=float, default=5)
    ap.add_argument("--larghezza", type=int, default=1200)
    a = ap.parse_args()
    f = cerca(a.bbox, a.periodo, a.nuvole)
    asset = f["assets"]
    data = f["properties"]["datetime"][:10]
    a.dest.mkdir(parents=True, exist_ok=True)
    r, g, b, nir = (leggi(asset[k]["href"], a.bbox) for k in ("red", "green", "blue", "nir"))
    salva([r, g, b], a.dest / f"{a.nome}-colori-naturali.jpg", a.larghezza)
    salva([nir, r, g], a.dest / f"{a.nome}-falsi-colori.jpg", a.larghezza)
    anno = data[:4]
    info = {"prodotto": f["id"], "satellite": f["properties"].get("platform", "sentinel-2"), "data": data,
            "nuvole_percento": round(f["properties"]["eo:cloud_cover"], 2), "bbox": a.bbox,
            "attribuzione": f"Contains modified Copernicus Sentinel data {anno}",
            "fonte": f"Sentinel-2 L2A, prodotto {f['id']}, acquisito il {data}; elaborazione Edizioni Libere"}
    (a.dest.parent / "sentinel").mkdir(exist_ok=True)
    (a.dest.parent / "sentinel" / f"{a.nome}.yml").write_text("\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in info.items()) + "\n",
                                          encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
