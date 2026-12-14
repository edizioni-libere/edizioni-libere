#!/usr/bin/env python3
"""DOI per i libri e le opere di Edizioni Libere, tramite Zenodo (gratuito, DOI registrati con DataCite).

Ogni libro pubblicato diventa un record Zenodo con PDF, EPUB e il file del libro. Quando il libro cambia
(impronta diversa) si deposita una nuova versione: il primo DOI ("concept") resta valido per tutte le versioni,
ogni versione ha anche un DOI suo.

Due passi, attorno alla composizione dei libri:

    python tools/zenodo.py prenota     # prima: prenota il DOI dei libri nuovi o cambiati (build/zenodo/<id>.json)
    python tools/zenodo.py pubblica    # dopo: carica i file e pubblica

Variabili d'ambiente:
    ZENODO_TOKEN       token personale con i permessi deposit:write e deposit:actions (obbligatorio)
    ZENODO_URL         https://zenodo.org (predefinito) o https://sandbox.zenodo.org per le prove
    ZENODO_COMMUNITY   identificativo della community Zenodo (facoltativo)

Senza ZENODO_TOKEN i comandi non fanno nulla. I libri con `doi: false` nel file del libro sono esclusi.
Lo stato è tutto su Zenodo (campo "notes" del record): il repository non viene modificato.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import narrativa as N  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CARTELLA = ROOT / "build" / "zenodo"
URL = os.environ.get("ZENODO_URL", "https://zenodo.org").rstrip("/")
TOKEN = os.environ.get("ZENODO_TOKEN", "")
COMMUNITY = os.environ.get("ZENODO_COMMUNITY", "")
NOTA = re.compile(r"edizionilibere-id: (\S+); impronta: (\S+)")


class ErroreZenodo(Exception):
    pass


def api(metodo: str, url: str, dati=None, grezzi: bytes | None = None) -> dict:
    if not url.startswith("http"):
        url = URL + url
    corpo, tipo = (grezzi, "application/octet-stream") if grezzi is not None else (
        (json.dumps(dati).encode(), "application/json") if dati is not None else (None, "application/json"))
    for tentativo in range(4):
        req = urllib.request.Request(url, data=corpo, method=metodo,
                                     headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": tipo,
                                              "User-Agent": "EdizioniLibere/1.0 (+https://edizionilibere.eu)"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                testo = r.read()
                return json.loads(testo) if testo else {}
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and tentativo < 3:
                time.sleep(5 * (tentativo + 1))
                continue
            raise ErroreZenodo(f"{metodo} {url}: {e.code} {e.read()[:600].decode(errors='replace')}") from None
    raise ErroreZenodo(f"{metodo} {url}: troppi tentativi")


# ---------------------------------------------------------------- quali libri

def libri() -> list[dict]:
    """[{id, impronta, titolo, cartella}] dei libri delle classi e delle edizioni di narrativa da depositare."""
    out = []
    for f in sorted((ROOT / "manifest").glob("*.yaml")):
        m = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        if m.get("doi") is False:
            continue
        nome = re.sub(r"[^a-z0-9]+", "-", (m.get("id") or f.stem).lower()).strip("-")
        out.append({"id": nome, "impronta": hashlib.sha256(f.read_bytes()).hexdigest()[:16],
                    "titolo": (m.get("libro") or {}).get("titolo", nome), "manifest": f})
    for oid, o in N.carica_opere().items():
        if o.get("doi") is False:
            continue
        for ed in N.edizioni(o):
            nome = N.nome_build(oid, ed["id"])
            out.append({"id": nome, "impronta": hashlib.sha256(N.impronta(oid, ed).encode()).hexdigest()[:16],
                        "titolo": o["titolo"]})
    return out


def depositi() -> dict[str, dict]:
    """Per ogni libro, l'ultimo deposito su Zenodo (bozza o pubblicato)."""
    trovati: dict[str, dict] = {}
    pagina = 1
    while True:
        lotto = api("GET", f"/api/deposit/depositions?size=100&page={pagina}&sort=mostrecent")
        if not lotto:
            break
        for d in lotto:
            m = NOTA.search((d.get("metadata") or {}).get("notes", "") or "")
            if m and (m.group(1) not in trovati or d["id"] > trovati[m.group(1)]["id"]):
                trovati[m.group(1)] = {**d, "_impronta": m.group(2)}
        if len(lotto) < 100:
            break
        pagina += 1
    return trovati


def nota(libro: dict) -> str:
    return (f"Pubblicato da Edizioni Libere (https://edizionilibere.eu). "
            f"edizionilibere-id: {libro['id']}; impronta: {libro['impronta']}")


def metadati_base(libro: dict, info: dict | None = None) -> dict:
    info = info or {}
    narrativa = libro["id"].startswith("narrativa-")
    autori = info.get("autori") or ["Edizioni Libere"]
    descr = info.get("descrizione") or ("Libro scolastico open access composto con Edizioni Libere." if not narrativa
                                        else "Opera di narrativa scritta a più mani, pubblicata da Edizioni Libere.")
    url = info.get("url") or (f"https://edizionilibere.eu/libri/{libro['id']}/" if not narrativa else "https://edizionilibere.eu/narrativa/")
    md = {
        "upload_type": "publication", "publication_type": "book",
        "title": libro["titolo"] + (f" — {info['sottotitolo']}" if info.get("sottotitolo") and narrativa and info["sottotitolo"] != "Edizione principale" else ""),
        "creators": [{"name": a} for a in autori],
        "description": f"<p>{descr}</p><p>Si legge anche online: <a href=\"{url}\">{url}</a></p>",
        "access_right": "open", "license": "cc-by-sa-4.0",
        "imprint_publisher": "Edizioni Libere",
        "language": "ita",
        "keywords": ["Edizioni Libere", "risorse educative aperte"] if not narrativa else ["Edizioni Libere", "narrativa", "scrittura collettiva"],
        "related_identifiers": [{"identifier": url, "relation": "isVariantFormOf", "resource_type": "publication-book"}],
        "notes": nota(libro),
        "version": date.today().isoformat(),
        "publication_date": date.today().isoformat(),
    }
    if COMMUNITY:
        md["communities"] = [{"identifier": COMMUNITY}]
    return md


# ---------------------------------------------------------------- passo 1: prenota

def prenota() -> None:
    CARTELLA.mkdir(parents=True, exist_ok=True)
    esistenti = depositi()
    for libro in libri():
        d = esistenti.get(libro["id"])
        stato_file = CARTELLA / f"{libro['id']}.json"
        if d and d.get("submitted") and d["_impronta"] == libro["impronta"]:
            stato_file.write_text(json.dumps({"doi": d.get("doi") or d["metadata"].get("doi"), "concetto": d.get("conceptdoi"),
                                              "nuovo": False}))
            print(f"  = {libro['id']}: invariato, DOI {d.get('doi')}")
            continue
        if d and not d.get("submitted"):
            bozza = d  # bozza rimasta da un'esecuzione interrotta: la si riusa
        elif d:
            r = api("POST", f"/api/deposit/depositions/{d['id']}/actions/newversion")
            bozza = api("GET", r["links"]["latest_draft"])
        else:
            bozza = api("POST", "/api/deposit/depositions", {})
        for f in bozza.get("files", []):  # i file della versione precedente vengono rimpiazzati
            api("DELETE", f["links"]["self"])
        md = {**metadati_base(libro), "prereserve_doi": True}
        bozza = api("PUT", f"/api/deposit/depositions/{bozza['id']}", {"metadata": md})
        doi = bozza["metadata"]["prereserve_doi"]["doi"]
        stato_file.write_text(json.dumps({"doi": doi, "concetto": bozza.get("conceptdoi"), "nuovo": True,
                                          "bozza": bozza["id"], "impronta": libro["impronta"]}))
        print(f"  + {libro['id']}: DOI prenotato {doi}")


# ---------------------------------------------------------------- passo 2: pubblica

def pubblica() -> None:
    per_id = {l["id"]: l for l in libri()}
    for stato_file in sorted(CARTELLA.glob("*.json")):
        stato = json.loads(stato_file.read_text())
        libro = per_id.get(stato_file.stem)
        if not stato.get("nuovo") or not libro:
            continue
        cart = ROOT / "build" / libro["id"]
        info = json.loads((cart / "info.json").read_text()) if (cart / "info.json").exists() else {}
        scarica = cart / "_libro" / "scarica"
        file = [p for p in (scarica / "libro.pdf", scarica / "libro-alta-leggibilita.pdf", scarica / "libro-dislessia.pdf", scarica / "libro.epub") if p.exists()]
        if libro.get("manifest"):
            file.append(libro["manifest"])
        if not any(p.suffix == ".pdf" for p in file):
            print(f"  ✗ {libro['id']}: PDF non trovato, deposito rimandato")
            continue
        bozza = api("GET", f"/api/deposit/depositions/{stato['bozza']}")
        for p in file:
            nome = p.name.replace("libro", libro["id"], 1) if p.name.startswith("libro") else p.name
            api("PUT", f"{bozza['links']['bucket']}/{nome}", grezzi=p.read_bytes())
        md = {**metadati_base(libro, info), "prereserve_doi": bozza["metadata"].get("prereserve_doi", True)}
        api("PUT", f"/api/deposit/depositions/{bozza['id']}", {"metadata": md})
        fatto = api("POST", f"/api/deposit/depositions/{bozza['id']}/actions/publish")
        print(f"  ✓ {libro['id']}: pubblicato, DOI {fatto.get('doi')}")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("prenota", "pubblica"):
        print(__doc__)
        return 2
    if not TOKEN:
        print("ZENODO_TOKEN non impostato: nessun DOI.")
        return 0
    try:
        prenota() if sys.argv[1] == "prenota" else pubblica()
    except ErroreZenodo as e:
        print(f"::warning::Zenodo: {e}")  # un problema di Zenodo non deve fermare la pubblicazione del sito
    return 0


if __name__ == "__main__":
    sys.exit(main())
