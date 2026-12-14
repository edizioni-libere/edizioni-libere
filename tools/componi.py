#!/usr/bin/env python3
"""Edizioni Libere — motore di composizione dei libri aperti.

Comandi:
  python tools/componi.py valida               valida curricoli, moduli, varianti, immagini e manifest
  python tools/componi.py catalogo             aggiorna il catalogo del compositore web
  python tools/componi.py cms                  rigenera admin/config.yml (CMS) da admin/config.base.yml
  python tools/componi.py libro MANIFEST...    genera i progetti Quarto in build/<id>/ e li rende
                                               (--no-render per generarli soltanto)

Licenza del codice: MIT. Licenza dei contenuti: vedi LICENSE.md.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import urllib.parse
import sys
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connettori  # noqa: E402

try:
    import jsonschema
except ImportError:  # la validazione dello schema è facoltativa
    jsonschema = None

ROOT = Path(__file__).resolve().parent.parent
MODULI = ROOT / "moduli"
CURRICOLI = ROOT / "curricoli"
MANIFEST = ROOT / "manifest"
SCHEMA = json.loads((ROOT / "schema" / "variante.schema.json").read_text(encoding="utf-8"))
# altri tipi di contenuto di un modulo: cartella -> schema
EXTRA = {"approfondimenti": "approfondimento", "testi": "testo", "esercizi": "esercizio"}
SCHEMI_EXTRA = {c: json.loads((ROOT / "schema" / f"{s}.schema.json").read_text(encoding="utf-8")) for c, s in EXTRA.items()}
ANNO = date.today().year
ANNO_MORTE_MAX = ANNO - 71  # pubblico dominio: 70 anni solari dopo la morte (L. 633/1941, art. 25)
INDICE = yaml.safe_load((CURRICOLI / "indice.yaml").read_text(encoding="utf-8"))
FM = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)
IMG_REF = re.compile(r"\.\./immagini/([A-Za-z0-9._-]+)")
MAX_IMG_KB = 500
ESTENSIONI_IMG = {".svg", ".webp", ".png", ".jpg", ".jpeg"}


class Errore(Exception):
    pass


# ---------------------------------------------------------------- lettura

def _date_in_testo(x):
    """YAML trasforma 2026-12-13 in una data: la riportiamo a testo ISO."""
    if isinstance(x, dict):
        return {k: _date_in_testo(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_date_in_testo(v) for v in x]
    if isinstance(x, (date,)):
        return x.isoformat()
    return x


COMMONS_IN_TESTO = re.compile(r'!\[([^\]]*)\]\(commons:([^)\s]+)\)(\{[^}]*\})?')


def immagini_commons_nel_testo(meta: dict, testo: str) -> str:
    """![didascalia](commons:indirizzo){fig-alt="descrizione"} scritto nel testo dall'area docenti:
    aggiunge l'immagine all'elenco dei crediti e la rimanda alla copia scaricata da Commons."""
    def sostituisci(m: re.Match) -> str:
        didascalia, rif, attr = m.group(1), m.group(2), m.group(3) or ""
        titolo = connettori.titolo_commons(rif)
        nome = re.sub(r"[^a-z0-9.-]+", "-", titolo.split(":", 1)[1].lower()).strip("-")
        try:  # la copia ridotta può avere un formato diverso dall'originale (per esempio SVG -> PNG)
            est = Path(urllib.parse.urlparse(connettori.commons(rif)["url"]).path).suffix.lower()
            nome = str(Path(nome).with_suffix(est)) if est else nome
        except connettori.ErroreConnettore:
            pass
        alt = re.search(r'fig-alt="([^"]*)"', attr)
        immagini = meta.setdefault("immagini", [])
        if not any(Path(i.get("file", "")).name == nome for i in immagini):
            immagini.append({"file": f"../immagini/{nome}", "alt": alt.group(1) if alt else didascalia, "commons": rif})
        return f"![{didascalia}](../immagini/{nome}){attr}"
    return COMMONS_IN_TESTO.sub(sostituisci, testo)


def leggi_variante(path: Path) -> tuple[dict, str]:
    m = FM.match(path.read_text(encoding="utf-8"))
    if not m:
        raise Errore(f"{path.relative_to(ROOT)}: manca il blocco di metadati YAML iniziale")
    meta = _date_in_testo(yaml.safe_load(m.group(1)) or {})
    testo = immagini_commons_nel_testo(meta, m.group(2))
    for i in meta.get("immagini", []):  # crediti delle immagini di Commons, se già noti
        if "commons" in i:
            try:
                info = connettori.commons(i["commons"])
            except connettori.ErroreConnettore:
                continue  # l'errore viene segnalato da `valida`
            if info["licenza"]:
                i.setdefault("autore", info["autore"])
                i.setdefault("licenza", info["licenza"])
                i.setdefault("fonte", info["pagina"])
    return meta, testo


# ---------------------------------------------------------------- fonti in stile Wikipedia

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]
NOTA_REF = re.compile(r"\[\^([a-z0-9-]+)\](?!:)")
NOTA_DEF = re.compile(r"^\[\^([a-z0-9-]+)\]:", re.M)


def data_estesa(s) -> str:
    """'2026-12-01' -> '1º dicembre 2026', come nei template Cita di Wikipedia; altri formati invariati."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(s or ""))
    if not m:
        return str(s or "")
    a, me, g = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"{'1º' if g == 1 else g} {MESI[me - 1]} {a}"


def formatta_fonte(f: dict) -> str:
    """Nota nello stile dei template {{Cita web}}, {{Cita libro}} e {{Cita pubblicazione}} di it.wikipedia."""
    titolo = f"*{f['titolo']}*"
    if f.get("url"):
        titolo = f"[{titolo}]({f['url']})"
    parti = []
    lingua = f.get("lingua")
    prefisso = f"({lingua.upper()}) " if lingua and lingua != "it" else ""
    if f.get("autore"):
        parti.append(f["autore"])
    tipo = f.get("tipo", "web")
    if tipo == "web":
        parti.append(titolo)
        if f.get("sito"):
            parti.append(f"su {f['sito']}")
        if f.get("editore"):
            parti.append(f["editore"])
        if f.get("data"):
            parti.append(data_estesa(f["data"]))
    elif tipo == "libro":
        parti.append(titolo)
        parti += [str(f[k]) for k in ("citta", "editore", "anno") if f.get(k)]
        if f.get("pagine"):
            parti.append(f"p. {f['pagine']}")
    else:  # pubblicazione
        parti.append(f"«{f['titolo']}»" if not f.get("url") else f"[«{f['titolo']}»]({f['url']})")
        if f.get("rivista"):
            parti.append(f"in *{f['rivista']}*")
        if f.get("volume"):
            parti.append(f"vol. {f['volume']}")
        if f.get("numero"):
            parti.append(f"n. {f['numero']}")
        if f.get("anno"):
            parti.append(str(f["anno"]))
        if f.get("pagine"):
            parti.append(f"pp. {f['pagine']}")
        if f.get("doi"):
            parti.append(f"DOI: [{f['doi']}](https://doi.org/{f['doi']})")
    testo = prefisso + ", ".join(parti) + "."
    if f.get("url") and f.get("accesso"):
        testo += f" URL consultato il {data_estesa(f['accesso'])}."
    return testo


def valida_fonti(vid: str, v: dict, testo: str) -> list[str]:
    errori = []
    fonti = {f.get("id"): f for f in v.get("fonti", []) if isinstance(f, dict)}
    richiamate = set(NOTA_REF.findall(testo))
    definite = set(NOTA_DEF.findall(testo))
    for f in fonti.values():
        if f.get("tipo", "web") == "web" and not (f.get("url") and f.get("accesso")):
            errori.append(f"{vid}: la fonte '{f.get('id')}' è un sito: servono 'url' e 'accesso' (data di consultazione)")
        if f.get("tipo") == "pubblicazione" and not f.get("rivista"):
            errori.append(f"{vid}: la fonte '{f.get('id')}' è una pubblicazione: serve 'rivista'")
    for i in sorted(richiamate - set(fonti) - definite):
        errori.append(f"{vid}: la nota [^{i}] non corrisponde a nessuna fonte")
    for i in sorted(set(fonti) - richiamate):
        errori.append(f"{vid}: la fonte '{i}' non è richiamata nel testo (usa [^{i}])")
    for i in sorted(set(fonti) & definite):
        errori.append(f"{vid}: la nota [^{i}] è scritta a mano nel testo: le fonti si dichiarano solo in 'fonti'")
    return errori


def aggiungi_note(testo: str, v: dict) -> str:
    fonti = [f for f in v.get("fonti", []) if f["id"] in set(NOTA_REF.findall(testo))]
    if not fonti:
        return testo
    return testo.rstrip() + "\n\n" + "\n".join(f"[^{f['id']}]: {formatta_fonte(f)}" for f in fonti) + "\n"


def carica_curricoli() -> tuple[dict, dict]:
    """Restituisce (mappe per id, indice codice -> (id mappa, voce))."""
    mappe, codici = {}, {}
    for f in sorted(CURRICOLI.rglob("*.yaml")):
        if f.name == "indice.yaml":
            continue
        c = yaml.safe_load(f.read_text(encoding="utf-8"))
        mappe[c["id"]] = c
        for k, v in c.get("codici", {}).items():
            codici[k] = (c["id"], v)
    return mappe, codici


def carica_catalogo(moduli: Path = MODULI) -> dict:
    """Moduli per id completo 'disciplina/modulo'."""
    catalogo = {}
    for ddir in sorted(p for p in moduli.iterdir() if p.is_dir()):
        for mdir in sorted(p for p in ddir.iterdir() if p.is_dir()):
            meta = yaml.safe_load((mdir / "modulo.yaml").read_text(encoding="utf-8"))
            meta["_dir"] = mdir
            meta["_id"] = f"{ddir.name}/{mdir.name}"
            meta["_varianti"] = {}
            for vfile in sorted((mdir / "varianti").glob("*.md")):
                vmeta, _ = leggi_variante(vfile)
                vmeta["_file"] = vfile
                meta["_varianti"][vfile.stem] = vmeta
            for cartella in EXTRA:
                meta[f"_{cartella}"] = {}
                for f in sorted((mdir / cartella).glob("*.md")) if (mdir / cartella).exists() else []:
                    em, _ = leggi_variante(f)
                    em["_file"] = f
                    meta[f"_{cartella}"][f.stem] = em
            catalogo[meta["_id"]] = meta
    return catalogo


# Libri fissati a una versione del catalogo: cartella estratta -> commit
FISSATI: dict[Path, str] = {}


def catalogo_fissato(sha: str) -> dict:
    """Il catalogo com'era al commit indicato dal docente (campo versione_catalogo del manifest)."""
    dest = ROOT / "build" / "_versioni" / sha
    if not dest.exists():
        arch = subprocess.run(["git", "archive", sha, "moduli"], cwd=ROOT, capture_output=True)
        if arch.returncode:
            raise Errore(f"versione_catalogo '{sha}' non trovata nella storia del repository")
        tmp = dest.with_name(sha + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arch.stdout, check=True)
        tmp.rename(dest)
    FISSATI[dest] = sha
    return carica_catalogo(dest / "moduli")


def date_git(file: list[Path]) -> tuple[str, str]:
    """(prima, ultima) data di commit dei file, come AAAA-MM-GG. Se non sono ancora nel repository: oggi."""
    oggi = date.today().isoformat()
    rif, esistenti = [], []
    for f in file:
        if not f or not Path(f).exists():
            continue
        for cartella, sha in FISSATI.items():
            if Path(f).is_relative_to(cartella):
                rif, f = [sha], Path(f).relative_to(cartella)
        esistenti.append(str(f))
    if not esistenti:
        return oggi, oggi
    try:
        date_c = subprocess.run(["git", "log", "--format=%cs", *rif, "--", *esistenti], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout.split()
    except Exception:
        date_c = []
    return (date_c[-1], date_c[0]) if date_c else (oggi, oggi)


def riga_date(prima: str, ultima: str, soggetto: str = "Scritto") -> str:
    if prima == ultima:
        return f"{soggetto} il {data_estesa(prima)}."
    return f"{soggetto} il {data_estesa(prima)}, aggiornato il {data_estesa(ultima)}."


def file_della_voce(voce: dict, catalogo: dict, base_manifest: Path) -> list[Path]:
    """I file di catalogo che compongono un capitolo: la variante e gli extra scelti."""
    if "file" in voce:
        return [(base_manifest / voce["file"]).resolve()]
    if "testo" in voce:
        mid, _, tid = voce["testo"].rpartition("/")
        return [catalogo[mid]["_testi"][tid]["_file"]]
    mid = voce["modulo"]
    out = [catalogo[mid]["_varianti"][voce.get("variante", "base")]["_file"]]
    for cart in EXTRA:
        scelti = voce.get(cart) or []
        if scelti == "tutti":
            scelti = list(catalogo[mid][f"_{cart}"])
        out += [catalogo[mid][f"_{cart}"][e]["_file"] for e in scelti if e in catalogo[mid][f"_{cart}"]]
    return out


def commit_corrente(completo: bool = False) -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", *([] if completo else ["--short"]), "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def pubblico(v: dict) -> dict:
    return {k: val for k, val in v.items() if not k.startswith("_")}


# ---------------------------------------------------------------- validazione

def valida_variante(vid: str, v: dict, testo: str, dir_modulo: Path | None, codici: dict, catalogo: dict,
                    schema: dict = SCHEMA) -> list[str]:
    errori = []
    discipline = {d["id"] for d in INDICE["discipline"]}
    if jsonschema:
        for e in jsonschema.Draft202012Validator(schema).iter_errors(pubblico(v)):
            percorso = "/".join(str(x) for x in e.absolute_path)
            errori.append(f"{vid}: {percorso + ': ' if percorso else ''}{e.message}")
    for d in v.get("discipline", []):
        if d not in discipline:
            errori.append(f"{vid}: disciplina sconosciuta '{d}' (vedi curricoli/indice.yaml)")
    for c in v.get("codici", []):
        if c not in codici:
            errori.append(f"{vid}: codice curricolare sconosciuto {c}")
    for p in v.get("prerequisiti", []):
        if p not in catalogo:
            errori.append(f"{vid}: prerequisito sconosciuto '{p}'")
    d = v.get("deriva_da")
    if d:
        mid, _, var = d.rpartition("/")
        if mid not in catalogo or var not in catalogo[mid]["_varianti"]:
            errori.append(f"{vid}: deriva_da punta a una variante inesistente ({d})")
    # immagini: ogni immagine usata nel testo deve avere i crediti, ogni credito deve avere il file
    errori += valida_fonti(vid, v, testo)
    dichiarate = {Path(i["file"]).name for i in v.get("immagini", []) if "file" in i}
    for nome in sorted(set(IMG_REF.findall(testo)) - dichiarate):
        errori.append(f"{vid}: l'immagine {nome} è usata nel testo ma manca nei crediti 'immagini'")
    da_commons = {Path(i["file"]).name for i in v.get("immagini", []) if "commons" in i}
    if dir_modulo is not None:
        for nome in dichiarate - da_commons:
            if not (dir_modulo / "immagini" / nome).exists():
                errori.append(f"{vid}: immagine dichiarata ma non trovata: immagini/{nome}")
    return errori


def contenuti(catalogo: dict):
    """Tutti i metadati (varianti ed extra) del catalogo, con il loro identificativo."""
    for mid, m in catalogo.items():
        for vid, v in m["_varianti"].items():
            yield f"{mid}/{vid}", v
        for cart in EXTRA:
            for eid, em in m[f"_{cart}"].items():
                yield f"{mid}/{cart}/{eid}", em


def completa_commons(catalogo: dict) -> list[str]:
    """Per le immagini prese da Wikimedia Commons ricava autore, licenza e fonte e ne scarica una copia."""
    errori = []
    for cid, meta in contenuti(catalogo):
        for i in meta.get("immagini", []):
            if "commons" not in i:
                continue
            try:
                info = connettori.commons(i["commons"])
            except connettori.ErroreConnettore as e:
                errori.append(f"{cid}: impossibile leggere l'immagine da Commons ({e})")
                continue
            if not info["licenza"]:
                errori.append(f"{cid}: l'immagine {info['titolo']} ha licenza «{info['licenza_commons'] or 'non indicata'}», "
                              "non compatibile con CC BY-SA 4.0 (ammesse: CC0, pubblico dominio, CC BY, CC BY-SA)")
                continue
            i.setdefault("autore", info["autore"])
            i.setdefault("licenza", info["licenza"])
            i.setdefault("fonte", info["pagina"])
            try:
                connettori.file_commons(info, Path(i["file"]).name)
            except connettori.ErroreConnettore as e:
                errori.append(f"{cid}: impossibile scaricare {info['titolo']} ({e})")
    return errori


def valida(catalogo: dict, codici: dict, mappe: dict) -> list[str]:
    errori = completa_commons(catalogo)
    for mid, m in catalogo.items():
        disc, nome = mid.split("/")
        if m.get("id") != nome or m.get("disciplina") != disc:
            errori.append(f"{mid}: 'id'/'disciplina' in modulo.yaml non corrispondono alla cartella")
        if set(m.get("varianti", [])) != set(m["_varianti"]):
            errori.append(f"{mid}: varianti in modulo.yaml {sorted(m.get('varianti', []))} ≠ file {sorted(m['_varianti'])}")
        for p in m.get("prerequisiti", []):
            if p not in catalogo:
                errori.append(f"{mid}: prerequisito sconosciuto '{p}'")
        usate = set()
        for vid, v in m["_varianti"].items():
            _, testo = leggi_variante(v["_file"])
            if v.get("modulo") != nome or v.get("variante") != vid:
                errori.append(f"{mid}/{vid}: 'modulo'/'variante' non corrispondono al percorso del file")
            if (v.get("discipline") or [None])[0] != disc:
                errori.append(f"{mid}/{vid}: la prima voce di 'discipline' deve essere '{disc}'")
            errori += valida_variante(f"{mid}/{vid}", v, testo, m["_dir"], codici, catalogo)
            usate |= {Path(i["file"]).name for i in v.get("immagini", []) if "file" in i}
        for cart, tipo in EXTRA.items():
            for eid, em in m[f"_{cart}"].items():
                _, testo = leggi_variante(em["_file"])
                chiave = f"{mid}/{cart}/{eid}"
                errori += valida_variante(chiave, em, testo, m["_dir"], codici, catalogo, SCHEMI_EXTRA[cart])
                errori += valida_extra(chiave, tipo, em, testo)
                if em.get("modulo", nome) != nome or em.get("contenuto", tipo) != tipo:
                    errori.append(f"{chiave}: 'modulo'/'contenuto' non corrispondono alla cartella")
                usate |= {Path(i["file"]).name for i in em.get("immagini", []) if "file" in i}
        cartella = m["_dir"] / "immagini"
        if cartella.exists():
            for f in sorted(cartella.iterdir()):
                if f.suffix.lower() not in ESTENSIONI_IMG:
                    errori.append(f"{mid}: formato non ammesso per immagini/{f.name} (usa {', '.join(sorted(ESTENSIONI_IMG))})")
                elif f.stat().st_size > MAX_IMG_KB * 1024:
                    errori.append(f"{mid}: immagini/{f.name} pesa {f.stat().st_size // 1024} KB (massimo {MAX_IMG_KB} KB)")
                if f.name not in usate:
                    errori.append(f"{mid}: immagini/{f.name} non ha crediti in nessuna variante")
    for f in sorted(MANIFEST.glob("*.yaml")):
        try:
            leggi_manifest(f, catalogo, mappe)
        except Errore as e:
            errori.append(f"{f.relative_to(ROOT)}: {e}")
    return errori


def valida_extra(chiave: str, tipo: str, m: dict, testo: str) -> list[str]:
    """Regole proprie di testi d'autore ed esercizi."""
    errori = []
    if tipo == "testo":
        am = m.get("anno_morte")
        if isinstance(am, int) and am > ANNO_MORTE_MAX:
            errori.append(f"{chiave}: l'autore è morto nel {am}: il testo è protetto fino al 31 dicembre {am + 70} "
                          f"e non si può pubblicare (pubblico dominio solo per autori morti entro il {ANNO_MORTE_MAX})")
        if not re.search(r"^::: *\{?\.?originale", testo, re.M):
            errori.append(f"{chiave}: il testo originale va scritto in un blocco '::: originale'")
        if m.get("lingua_originale", "it") != "it":
            if not m.get("traduzione"):
                errori.append(f"{chiave}: manca 'traduzione' (autore della traduzione): le traduzioni si fanno, non si copiano")
            if not re.search(r"^::: *\{?\.?traduzione", testo, re.M):
                errori.append(f"{chiave}: la traduzione va scritta in un blocco '::: traduzione'")
    if tipo == "esercizio":
        t = m.get("tipo")
        if t == "scelta-multipla":
            giuste = [o for o in m.get("opzioni", []) if o.get("corretta")]
            if len(m.get("opzioni", [])) < 2 or len(giuste) != 1:
                errori.append(f"{chiave}: una domanda a scelta multipla vuole almeno 2 opzioni e una sola corretta")
        if t == "vero-falso" and not isinstance(m.get("risposta"), bool):
            errori.append(f"{chiave}: per vero/falso serve 'risposta: true' o 'risposta: false'")
        if t == "completamento" and not m.get("risposte"):
            errori.append(f"{chiave}: per il completamento servono le 'risposte' accettate")
        if t in ("aperta", "problema") and not m.get("soluzione"):
            errori.append(f"{chiave}: serve una 'soluzione' per il docente")
        if not testo.strip():
            errori.append(f"{chiave}: manca la consegna (il testo dell'esercizio)")
    return errori


# ---------------------------------------------------------------- manifest

def leggi_manifest(path: Path, catalogo: dict, mappe: dict) -> dict:
    man = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for campo in ("disciplina", "ordine", "classe", "parti"):
        if campo not in man:
            raise Errore(f"manca il campo '{campo}'")
    if man.get("curricolo") and man["curricolo"] not in mappe:
        raise Errore(f"curricolo sconosciuto '{man['curricolo']}'")
    for parte in man["parti"]:
        for voce in parte.get("moduli") or []:
            if "file" in voce:
                if not (path.parent / voce["file"]).exists():
                    raise Errore(f"file locale non trovato: {voce['file']}")
                continue
            if "testo" in voce:  # un testo d'autore come capitolo (antologie)
                mid, _, tid = voce["testo"].rpartition("/")
                if mid not in catalogo or tid not in catalogo[mid]["_testi"]:
                    raise Errore(f"testo sconosciuto '{voce['testo']}' (usa la forma disciplina/modulo/testo)")
                continue
            mid, var = voce.get("modulo"), voce.get("variante", "base")
            if mid not in catalogo:
                raise Errore(f"modulo sconosciuto '{mid}' (usa la forma disciplina/modulo)")
            if var not in catalogo[mid]["_varianti"]:
                raise Errore(f"variante sconosciuta {mid}/{var} (disponibili: {', '.join(catalogo[mid]['_varianti'])})")
            for cart in ("approfondimenti", "testi"):
                for eid in voce.get(cart) or []:
                    if eid not in catalogo[mid][f"_{cart}"]:
                        raise Errore(f"{cart[:-1]} sconosciuto '{eid}' in {mid} (disponibili: {', '.join(catalogo[mid][f'_{cart}']) or 'nessuno'})")
            es = voce.get("esercizi")
            if es and es != "tutti":
                for eid in es:
                    if eid not in catalogo[mid]["_esercizi"]:
                        raise Errore(f"esercizio sconosciuto '{eid}' in {mid}")
    return man


# ---------------------------------------------------------------- catalogo per il compositore web

def esporta_catalogo(catalogo: dict, mappe: dict) -> Path:
    out = {
        "generato": date.today().isoformat(),
        "commit": commit_corrente(),
        "commit_completo": commit_corrente(completo=True),
        "ordini": INDICE["ordini"],
        "discipline": INDICE["discipline"],
        "curricoli": [{k: c[k] for k in ("id", "disciplina", "ordine", "classi", "riferimento", "codici")} for c in mappe.values()],
        "moduli": [],
    }
    for mid, m in sorted(catalogo.items(), key=lambda kv: (kv[0].split("/")[0], kv[1].get("ordine_suggerito", 99))):
        out["moduli"].append({
            "id": mid, "disciplina": m["disciplina"], "titolo": m["titolo"],
            "descrizione": m.get("descrizione", ""), "prerequisiti": m.get("prerequisiti", []),
            "varianti": [{**{k: val for k, val in pubblico(v).items() if k not in ("immagini", "fonti")},
                          **dict(zip(("scritto", "aggiornato"), date_git([v["_file"]]))),
                          "file": str(v["_file"].relative_to(ROOT))} for v in m["_varianti"].values()],
            "approfondimenti": [{"id": k, "titolo": v["titolo"], "tema": v.get("tema", []), "classe": v.get("classe", [])}
                                for k, v in m["_approfondimenti"].items()],
            "testi": [{"id": k, "titolo": v["titolo"], "autore_opera": v.get("autore_opera"), "opera": v.get("opera"),
                       "tema": v.get("tema", []), "classe": v.get("classe", [])} for k, v in m["_testi"].items()],
            "esercizi": [{"id": k, "titolo": v.get("titolo", k), "tipo": v["tipo"], "classe": v.get("classe", [])}
                         for k, v in m["_esercizi"].items()],
        })
    dest = ROOT / "compositore" / "catalogo.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    # incorpora il catalogo anche nella pagina, così funziona aperta come file singolo
    pagina = ROOT / "compositore" / "index.html"
    html = pagina.read_text(encoding="utf-8")
    dati = json.dumps(out, ensure_ascii=False).replace("</", "<\\/")
    blocco = ('<!-- CATALOGO:INIZIO -->\n<script type="application/json" id="catalogo-dati">'
              + dati + '</script>\n<!-- CATALOGO:FINE -->')
    html = re.sub(r"<!-- CATALOGO:INIZIO -->.*?<!-- CATALOGO:FINE -->", lambda _: blocco, html, flags=re.S)
    pagina.write_text(html, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- configurazione del CMS

def opzioni(coppie):
    return [{"label": l, "value": v} for v, l in coppie]


def opzioni_codici(mappe: dict, disciplina: str) -> list[dict]:
    """Codici delle Indicazioni descritti a parole, nell'ordine del testo ufficiale."""
    nomi_ordine = {"primaria": "Primaria", "secondaria-1": "Secondaria I grado", "secondaria-2": "Secondaria II grado"}
    out = []
    for m in sorted((m for m in mappe.values() if m["disciplina"] == disciplina), key=lambda m: m["ordine"]):
        o = nomi_ordine.get(m["ordine"], m["ordine"])
        n = {"traguardo": 0, "conoscenza": 0}
        for k, v in m["codici"].items():
            t = v["testo"]
            if v["tipo"] in n:
                n[v["tipo"]] += 1
                tipo = "Traguardo" if v["tipo"] == "traguardo" else "Conoscenze"
                etichetta = f"{o} · {tipo} {n[v['tipo']]}: {t[:110]}{'…' if len(t) > 110 else ''}"
            else:
                entro = f", fine classe {v['entro_classe']}ª" if v.get("entro_classe") else ""
                voci = f" ({len(v['voci'])} obiettivi)" if v.get("voci") else ""
                etichetta = f"{o} · Obiettivi{entro} · {t[:110]}{voci}"
            out.append({"label": f"{etichetta}  [{k}]", "value": k})
    return out


def collezioni_narrativa() -> list[dict]:
    """Area docenti: le opere di narrativa e, per ognuna, le stesure dei capitoli."""
    import narrativa as N
    out = [{
        "name": "opere", "label": "Opere di narrativa", "label_singular": "opera",
        "folder": "narrativa", "path": "{{slug}}/opera", "extension": "yaml", "format": "yaml", "create": True,
        "slug": "{{titolo}}", "identifier_field": "titolo", "summary": "{{titolo}} — {{stato}}",
        "fields": [
            {"label": "Titolo", "name": "titolo", "widget": "string"},
            {"label": "Sottotitolo", "name": "sottotitolo", "widget": "string", "required": False},
            {"label": "Genere", "name": "genere", "widget": "select", "default": "Romanzo",
             "options": ["Romanzo", "Racconti", "Romanzo per ragazzi", "Fiaba", "Teatro", "Poesia"]},
            {"label": "Di che cosa parla", "name": "descrizione", "widget": "text"},
            {"label": "Curatori", "name": "curatori", "widget": "list", "hint": "Chi sceglie le stesure dell'edizione principale."},
            {"label": "Stato", "name": "stato", "widget": "select", "default": "in-scrittura",
             "options": opzioni(list(N.STATI.items()))},
            {"label": "Lingua", "name": "lingua", "widget": "hidden", "default": "it"},
        ],
    }]
    for oid, o in N.carica_opere().items():
        out.append({
            "name": f"narrativa-{oid}", "label": f"Narrativa · {o['titolo']}", "label_singular": "stesura di un capitolo",
            "folder": f"narrativa/{oid}/capitoli", "extension": "md", "format": "frontmatter", "create": True,
            "slug": "{{capitolo}}--{{versione}}", "media_folder": "../immagini", "public_folder": "../immagini",
            "summary": "{{capitolo}}. {{titolo}} — stesura {{versione}}", "sortable_fields": ["capitolo", "versione"],
            "view_groups": [{"label": "Capitolo", "field": "capitolo"}],
            "fields": [
                {"label": "Numero del capitolo", "name": "capitolo", "widget": "string",
                 "pattern": ["^[0-9]{2}$", "Due cifre: 01, 02, …"], "hint": "Per una nuova stesura di un capitolo esistente usa lo stesso numero."},
                {"label": "Nome della stesura", "name": "versione", "widget": "string",
                 "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini (es. il tuo nome)"],
                 "hint": "Distingue la tua stesura dalle altre dello stesso capitolo: di solito il tuo nome."},
                {"label": "Titolo del capitolo", "name": "titolo", "widget": "string"},
                {"label": "Autori", "name": "autori", "widget": "list"},
                {"label": "Testo", "name": "body", "widget": "markdown"},
                {"label": "Stesura dell'edizione principale", "name": "principale", "widget": "boolean", "default": False,
                 "required": False, "hint": "Lo decidono i curatori."},
                {"label": "Licenza", "name": "licenza", "widget": "hidden", "default": "CC-BY-SA-4.0"},
            ],
        })
    return out


def genera_cms(catalogo: dict, mappe: dict, codici: dict) -> Path:
    base = yaml.safe_load((ROOT / "admin" / "config.base.yml").read_text(encoding="utf-8"))
    ordini = opzioni((o["id"], o["nome"]) for o in INDICE["ordini"])
    discipline = opzioni((d["id"], d["nome"]) for d in INDICE["discipline"])
    tutti_moduli = opzioni((mid, f"{mid} — {m['titolo']}") for mid, m in sorted(catalogo.items()))
    profili = opzioni([("base", "Base"), ("semplificato", "Semplificata (BES/DSA)"), ("approfondimento", "Approfondimento"),
                       ("locale", "Locale"), ("clil", "CLIL"), ("laboratorio", "Laboratorio")])
    licenze_img = opzioni([("propria-CC-BY-SA-4.0", "Mia, rilasciata in CC BY-SA 4.0"), ("CC0-1.0", "CC0"),
                           ("pubblico-dominio", "Pubblico dominio"), ("CC-BY-2.0", "CC BY 2.0"), ("CC-BY-2.5", "CC BY 2.5"),
                           ("CC-BY-3.0", "CC BY 3.0"), ("CC-BY-4.0", "CC BY 4.0"), ("CC-BY-SA-2.0", "CC BY-SA 2.0"),
                           ("CC-BY-SA-2.5", "CC BY-SA 2.5"), ("CC-BY-SA-3.0", "CC BY-SA 3.0"), ("CC-BY-SA-4.0", "CC BY-SA 4.0")])
    campo_esterni = {"label": "Testi di altri riusati (es. voci di Wikipedia)", "name": "testi_esterni", "widget": "list", "required": False,
                     "summary": "{{fields.titolo}}",
                     "hint": "Se adatti un testo libero di altri (per esempio una voce di Wikipedia), indicalo qui: comparirà nei crediti.",
                     "fields": [{"label": "Titolo della voce o del testo", "name": "titolo", "widget": "string"},
                                {"label": "Indirizzo", "name": "url", "widget": "string"},
                                {"label": "Sito", "name": "sito", "widget": "string", "required": False, "default": "Wikipedia"},
                                {"label": "Autori", "name": "autori", "widget": "string", "default": "Autori di Wikipedia"},
                                {"label": "Licenza", "name": "licenza", "widget": "select", "default": "CC-BY-SA-4.0",
                                 "options": opzioni([("CC-BY-SA-4.0", "CC BY-SA 4.0"), ("CC-BY-SA-3.0", "CC BY-SA 3.0"),
                                                     ("CC-BY-4.0", "CC BY 4.0"), ("CC0-1.0", "CC0"), ("pubblico-dominio", "Pubblico dominio")])},
                                {"label": "Link alla versione usata (facoltativo)", "name": "revisione", "widget": "string", "required": False},
                                {"label": "Cosa hai cambiato", "name": "modifiche", "widget": "string", "required": False,
                                 "default": "testo ridotto e adattato per la classe"}]}
    campi_fonte = [
        {"label": "Identificativo (da richiamare nel testo con [^identificativo])", "name": "id", "widget": "string",
         "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini (es. ipcc-2023)"]},
        {"label": "Tipo", "name": "tipo", "widget": "select", "default": "web",
         "options": opzioni([("web", "Sito o documento online (Cita web)"), ("libro", "Libro (Cita libro)"),
                             ("pubblicazione", "Articolo su rivista (Cita pubblicazione)")])},
        {"label": "Titolo", "name": "titolo", "widget": "string"},
        {"label": "URL", "name": "url", "widget": "string", "required": False},
        {"label": "Autore", "name": "autore", "widget": "string", "required": False},
        {"label": "Sito (es. istat.it)", "name": "sito", "widget": "string", "required": False},
        {"label": "Editore", "name": "editore", "widget": "string", "required": False},
        {"label": "Data di pubblicazione", "name": "data", "widget": "string", "required": False,
         "hint": "AAAA-MM-GG oppure solo l'anno"},
        {"label": "Consultato il", "name": "accesso", "widget": "datetime", "required": False,
         "format": "YYYY-MM-DD", "date_format": "DD/MM/YYYY", "time_format": False},
        {"label": "Lingua (se non italiano, es. en)", "name": "lingua", "widget": "string", "required": False},
        {"label": "Città (libri)", "name": "citta", "widget": "string", "required": False},
        {"label": "Anno (libri e riviste)", "name": "anno", "widget": "string", "required": False},
        {"label": "Pagine", "name": "pagine", "widget": "string", "required": False},
        {"label": "Rivista", "name": "rivista", "widget": "string", "required": False},
        {"label": "Volume", "name": "volume", "widget": "string", "required": False},
        {"label": "Numero", "name": "numero", "widget": "string", "required": False},
        {"label": "DOI", "name": "doi", "widget": "string", "required": False},
    ]
    collezioni = []
    for d in INDICE["discipline"]:
        cartella = MODULI / d["id"]
        moduli_d = opzioni((m["_dir"].name, m["titolo"]) for mid, m in sorted(catalogo.items()) if m["disciplina"] == d["id"])
        if not moduli_d:
            continue  # la collezione compare quando esiste il primo modulo (creato dai curatori)
        codici_d = opzioni_codici(mappe, d["id"])
        collezioni.append({
            "name": d["id"], "label": d["nome"], "label_singular": f"variante di {d['nome'].lower()}",
            "folder": f"moduli/{d['id']}", "path": "{{modulo}}/varianti/{{variante}}",
            "slug": "{{variante}}", "extension": "md", "format": "frontmatter",
            "create": True,
            "media_folder": "../immagini", "public_folder": "../immagini",
            "filter": {"field": "contenuto", "value": "variante"},
            "summary": "{{modulo}} · {{variante}} — {{titolo}}",
            "sortable_fields": ["modulo", "variante", "titolo"],
            "view_groups": [{"label": "Modulo", "field": "modulo"}],
            "fields": [
                {"label": "Contenuto", "name": "contenuto", "widget": "hidden", "default": "variante"},
                {"label": "Licenza", "name": "licenza", "widget": "hidden", "default": "CC-BY-SA-4.0"},
                {"label": "Argomento", "name": "modulo", "widget": "select", "options": moduli_d,
                 "hint": "L'argomento (il modulo) a cui appartiene questa versione. Un argomento nuovo lo aprono i curatori: chiedilo con una segnalazione."},
                {"label": "Che versione stai scrivendo?", "name": "profilo", "widget": "select", "options": profili, "default": "base"},
                {"label": "Titolo", "name": "titolo", "widget": "string"},
                {"label": "Per quali classi", "name": "classe", "widget": "select", "multiple": True, "default": [1],
                 "options": [{"label": f"{i}ª", "value": i} for i in range(1, 6)]},
                {"label": "Testo", "name": "body", "widget": "markdown",
                 "hint": "Usa i pulsanti + dell'editor per inserire una carta, un'immagine da Wikimedia Commons o un riquadro. "
                         "Per una nota scrivi [^identificativo] e aggiungi la fonte qui sotto."},
                {"label": "Fonti", "name": "fonti", "widget": "list", "required": False, "summary": "{{fields.id}} — {{fields.titolo}}",
                 "label_singular": "fonte",
                 "hint": "Ogni dato o affermazione non ovvia va richiamato nel testo con [^identificativo]. Le note vengono scritte come su Wikipedia.",
                 "fields": campi_fonte},
                {"label": "Traguardi e obiettivi delle Indicazioni nazionali", "name": "codici", "widget": "select", "multiple": True,
                 "options": codici_d, "hint": "Scegli i traguardi, gli obiettivi e le conoscenze che il testo sviluppa. Il testo completo è in edizionilibere.eu/indicazioni."},
                {"label": "Immagini caricate da te", "name": "immagini", "widget": "list", "required": False, "label_singular": "immagine",
                 "hint": f"Le immagini di Wikimedia Commons non vanno qui: usa il pulsante nell'editor. Qui carichi foto e disegni tuoi o presi altrove, con i crediti. Massimo {MAX_IMG_KB} KB; formati SVG, WebP, PNG, JPG.",
                 "summary": "{{fields.file}}",
                 "fields": [
                     {"label": "File", "name": "file", "widget": "image"},
                     {"label": "Descrizione per chi non vede l'immagine", "name": "alt", "widget": "string"},
                     {"label": "Autore", "name": "autore", "widget": "string"},
                     {"label": "Licenza", "name": "licenza", "widget": "select", "options": licenze_img, "default": "propria-CC-BY-SA-4.0"},
                     {"label": "Fonte (link o descrizione)", "name": "fonte", "widget": "string"},
                 ]},
                campo_esterni,
                {"label": "Autori", "name": "autori", "widget": "list", "field": {"label": "Autore", "name": "autore", "widget": "string"}},
                {"label": "Nome breve della versione", "name": "variante", "widget": "string",
                 "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini (es. locale-vicenza)"],
                 "hint": "Diventa il nome del file: per esempio semplificata, locale-vicenza, clil-en."},
                {"label": "Descrizione breve", "name": "descrizione", "widget": "string", "required": False},
                {"label": "Ordine di scuola", "name": "ordine", "widget": "select", "options": ordini, "default": "secondaria-1"},
                {"label": "Durata (ore)", "name": "durata_ore", "widget": "number", "value_type": "float", "min": 0.5, "default": 4},
                {"label": "Lingua", "name": "lingua", "widget": "select", "default": "it",
                 "options": opzioni([("it", "Italiano"), ("en", "Inglese"), ("fr", "Francese"), ("de", "Tedesco"), ("es", "Spagnolo")])},
                {"label": "Luogo (solo versioni locali)", "name": "luogo", "widget": "string", "required": False},
                {"label": "Discipline", "name": "discipline", "widget": "select", "multiple": True, "options": discipline,
                 "default": [d["id"]], "hint": f"La prima deve essere {d['nome']}; aggiungine altre se il testo è interdisciplinare."},
                {"label": "Argomenti da conoscere prima", "name": "prerequisiti", "widget": "select", "multiple": True, "required": False, "options": tutti_moduli},
                {"label": "Deriva dalla versione (disciplina/modulo/versione)", "name": "deriva_da", "widget": "string", "required": False},
            ],
        })
        collezioni += collezioni_extra(d, moduli_d, discipline, ordini, codici_d, campi_fonte, licenze_img, campo_esterni)
    collezioni.append({
        "name": "libri", "label": "Libri delle classi", "label_singular": "libro",
        "description": ("Per comporre il libro della tua classe usa il Compositore su edizionilibere.eu/componi/. "
                        "Scegli capitoli e versioni e premi «Proponi il libro». Qui puoi correggere un libro già proposto."),
        "folder": "manifest", "extension": "yaml", "format": "yaml", "create": True,
        "slug": "{{fields.id}}", "identifier_field": "id",
        "summary": "{{libro.titolo}} — {{libro.classe}} {{libro.anno_scolastico}}",
        "fields": [
            {"label": "Identificativo (scuola-anno-classe-disciplina)", "name": "id", "widget": "string",
             "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini"]},
            {"label": "Versione del catalogo", "name": "versione_catalogo", "widget": "string", "required": False,
             "hint": "La scrive il compositore: il libro resta fermo ai testi di quel giorno. Cancellala per usare sempre i testi più recenti."},
            {"label": "Assegna un DOI (Zenodo)", "name": "doi", "widget": "boolean", "default": True, "required": False},
            {"label": "Dati del libro", "name": "libro", "widget": "object", "fields": [
                {"label": "Titolo", "name": "titolo", "widget": "string"},
                {"label": "Sottotitolo", "name": "sottotitolo", "widget": "string", "required": False},
                {"label": "Classe", "name": "classe", "widget": "string"},
                {"label": "Scuola", "name": "scuola", "widget": "string", "required": False},
                {"label": "Anno scolastico", "name": "anno_scolastico", "widget": "string"},
                {"label": "Docente", "name": "docente", "widget": "string"},
                {"label": "Presentazione", "name": "presentazione", "widget": "text", "required": False},
            ]},
            {"label": "Disciplina", "name": "disciplina", "widget": "select", "options": discipline},
            {"label": "Ordine di scuola", "name": "ordine", "widget": "select", "options": ordini},
            {"label": "Classe (numero)", "name": "classe", "widget": "number", "value_type": "int", "min": 1, "max": 5},
            {"label": "Mappa curricolare", "name": "curricolo", "widget": "select",
             "options": opzioni((cid, cid) for cid in sorted(mappe))},
            {"label": "Formati", "name": "formati", "widget": "select", "multiple": True, "default": ["html", "pdf", "epub"],
             "options": opzioni([("html", "Sito web"), ("pdf", "PDF"), ("epub", "EPUB")])},
            {"label": "Parti", "name": "parti", "widget": "list", "summary": "{{fields.titolo}}", "fields": [
                {"label": "Titolo della parte", "name": "titolo", "widget": "string"},
                {"label": "Capitoli", "name": "moduli", "widget": "list", "summary": "{{fields.modulo}} · {{fields.variante}}", "fields": [
                    {"label": "Modulo", "name": "modulo", "widget": "select", "options": tutti_moduli},
                    {"label": "Variante", "name": "variante", "widget": "string", "default": "base",
                     "hint": "Il nome della variante, come compare nel catalogo (es. base, semplificata, locale-padova)."},
                    {"label": "Approfondimenti", "name": "approfondimenti", "widget": "list", "required": False,
                     "hint": "Nomi degli approfondimenti del modulo da agganciare al capitolo (es. risorgive)."},
                    {"label": "Testi d'autore", "name": "testi", "widget": "list", "required": False,
                     "hint": "Nomi dei testi del modulo da agganciare al capitolo (es. cesare-gallia)."},
                    {"label": "Esercizi", "name": "esercizi", "widget": "string", "required": False,
                     "hint": "Scrivi «tutti» per includere gli esercizi del modulo adatti alla classe."},
                    {"label": "Titolo del capitolo (se diverso)", "name": "titolo", "widget": "string", "required": False},
                    {"label": "Nota del docente", "name": "nota_docente", "widget": "text", "required": False},
                ]},
            ]},
        ],
    })
    collezioni += collezioni_narrativa()
    config = {**base, "collections": collezioni}
    (ROOT / "admin" / "collezioni.js").write_text(
        "// GENERATO da tools/componi.py cms\nwindow.EL_COLLEZIONI = "
        + json.dumps([c["name"] for c in collezioni if c["name"] not in ("libri", "opere")]) + ";\n", encoding="utf-8")
    dest = ROOT / "admin" / "config.yml"
    intestazione = "# GENERATO da tools/componi.py cms — non modificare a mano: modifica admin/config.base.yml\n"
    dest.write_text(intestazione + yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    return dest


def collezioni_extra(d, moduli_d, discipline, ordini, codici_d, campi_fonte, licenze_img, campo_esterni) -> list[dict]:
    """Raccolte del CMS per approfondimenti, testi d'autore ed esercizi di una disciplina."""
    comuni_testa = [
        {"label": "Modulo", "name": "modulo", "widget": "select", "options": moduli_d},
        {"label": "Titolo", "name": "titolo", "widget": "string"},
        {"label": "Descrizione breve", "name": "descrizione", "widget": "string", "required": False},
    ]
    comuni_coda = [
        {"label": "Discipline", "name": "discipline", "widget": "select", "multiple": True, "options": discipline,
         "default": [d["id"]], "required": False},
        {"label": "Ordine di scuola", "name": "ordine", "widget": "select", "options": ordini},
        {"label": "Classi", "name": "classe", "widget": "select", "multiple": True,
         "options": [{"label": f"{i}ª", "value": i} for i in range(1, 6)]},
        {"label": "Autori", "name": "autori", "widget": "list", "field": {"label": "Autore", "name": "autore", "widget": "string"}},
        {"label": "Licenza", "name": "licenza", "widget": "hidden", "default": "CC-BY-SA-4.0"},
        campo_esterni,
        {"label": "Codici delle Indicazioni nazionali", "name": "codici", "widget": "select", "multiple": True,
         "required": False, "options": codici_d},
        {"label": "Fonti", "name": "fonti", "widget": "list", "required": False, "summary": "{{fields.id}} — {{fields.titolo}}",
         "fields": campi_fonte},
        {"label": "Immagini e crediti", "name": "immagini", "widget": "list", "required": False, "summary": "{{fields.file}}",
         "fields": [{"label": "File", "name": "file", "widget": "image"},
                    {"label": "Testo alternativo", "name": "alt", "widget": "string"},
                    {"label": "Autore", "name": "autore", "widget": "string"},
                    {"label": "Licenza", "name": "licenza", "widget": "select", "options": licenze_img},
                    {"label": "Fonte", "name": "fonte", "widget": "string"}]},
    ]
    tema = {"label": "Temi", "name": "tema", "widget": "list", "required": False, "hint": "Parole chiave per trovarlo tra moduli diversi (es. acqua)."}
    colloc = {"label": "Dove compare nel capitolo", "name": "collocazione", "widget": "string", "default": "fine",
              "hint": "«fine» oppure «dopo:» seguito dal titolo di una sezione del capitolo, es. «dopo:La Pianura Padana»."}

    def raccolta(cart, val, etichetta, singolare, campi, corpo):
        return {"name": f"{d['id']}-{cart}", "label": f"{d['nome']} — {etichetta}", "label_singular": singolare,
                "folder": f"moduli/{d['id']}", "path": "{{modulo}}/" + cart + "/{{slug}}", "identifier_field": "titolo",
                "extension": "md", "format": "frontmatter", "create": True,
                "media_folder": "../immagini", "public_folder": "../immagini",
                "filter": {"field": "contenuto", "value": val},
                "summary": "{{modulo}} — {{titolo}}", "view_groups": [{"label": "Modulo", "field": "modulo"}],
                "fields": [{"label": "Contenuto", "name": "contenuto", "widget": "hidden", "default": val}]
                + comuni_testa + campi + comuni_coda + [corpo]}

    ap = raccolta("approfondimenti", "approfondimento", "approfondimenti", "approfondimento", [tema, colloc],
                  {"label": "Testo", "name": "body", "widget": "markdown"})
    te = raccolta("testi", "testo", "testi d'autore", "testo d'autore", [
        tema, colloc,
        {"label": "Autore del testo originale", "name": "autore_opera", "widget": "string"},
        {"label": "Anno di morte dell'autore", "name": "anno_morte", "widget": "number", "value_type": "int",
         "max": ANNO_MORTE_MAX, "hint": f"Si pubblicano solo autori morti da più di 70 anni: entro il {ANNO_MORTE_MAX}. Per gli autori antichi usa i numeri negativi (a.C.)."},
        {"label": "Opera", "name": "opera", "widget": "string"},
        {"label": "Passo (es. I, 1)", "name": "passo", "widget": "string", "required": False},
        {"label": "Lingua originale", "name": "lingua_originale", "widget": "select", "default": "it",
         "options": opzioni([("it", "Italiano"), ("la", "Latino"), ("grc", "Greco antico"), ("en", "Inglese"),
                             ("fr", "Francese"), ("de", "Tedesco"), ("es", "Spagnolo")])},
        {"label": "Edizione da cui è tratto il testo originale", "name": "edizione", "widget": "object",
         "hint": "Un'edizione o una trascrizione in pubblico dominio. Le edizioni critiche pubblicate da meno di 20 anni sono protette.",
         "fields": [{"label": "Titolo dell'edizione", "name": "titolo", "widget": "string"},
                    {"label": "URL", "name": "url", "widget": "string"},
                    {"label": "Consultata il", "name": "accesso", "widget": "datetime", "required": False,
                     "format": "YYYY-MM-DD", "date_format": "DD/MM/YYYY", "time_format": False}]},
        {"label": "Traduzione", "name": "traduzione", "widget": "object", "required": False,
         "hint": "La traduzione la fa chi scrive la scheda, anche con l'aiuto di strumenti di traduzione automatica, e la rivede. Non si copiano traduzioni di altri.",
         "fields": [{"label": "Autore della traduzione", "name": "autore", "widget": "string"},
                    {"label": "Bozza fatta con traduzione automatica o AI, poi rivista", "name": "assistita_da_ai",
                     "widget": "boolean", "default": False}]},
    ], {"label": "Testo", "name": "body", "widget": "markdown",
        "default": "::: originale\nTesto originale.\n:::\n\n::: traduzione\nLa tua traduzione.\n:::\n\nAttività o commento.",
        "hint": "L'originale va tra «::: originale» e «:::», la traduzione tra «::: traduzione» e «:::»."})
    es = raccolta("esercizi", "esercizio", "esercizi", "esercizio", [
        {"label": "Tipo", "name": "tipo", "widget": "select",
         "options": opzioni([("scelta-multipla", "Scelta multipla"), ("vero-falso", "Vero o falso"),
                             ("completamento", "Completamento"), ("aperta", "Risposta aperta"), ("problema", "Problema")])},
        {"label": "Difficoltà", "name": "difficolta", "widget": "select", "default": 1,
         "options": [{"label": "★", "value": 1}, {"label": "★★", "value": 2}, {"label": "★★★", "value": 3}]},
        {"label": "Opzioni (scelta multipla)", "name": "opzioni", "widget": "list", "required": False,
         "summary": "{{fields.testo}}", "hint": "Una sola opzione corretta.",
         "fields": [{"label": "Testo", "name": "testo", "widget": "string"},
                    {"label": "Corretta", "name": "corretta", "widget": "boolean", "default": False}]},
        {"label": "Risposta (vero o falso)", "name": "risposta", "widget": "boolean", "required": False},
        {"label": "Risposte accettate (completamento)", "name": "risposte", "widget": "list", "required": False},
        {"label": "Soluzione per il docente", "name": "soluzione", "widget": "text", "required": False,
         "hint": "Obbligatoria per risposta aperta e problema. Le formule si scrivono tra $...$."},
    ], {"label": "Consegna", "name": "body", "widget": "markdown",
        "hint": "Le formule si scrivono in LaTeX tra $...$ (nella riga) o $$...$$ (a parte)."})
    return [ap, te, es]


# ---------------------------------------------------------------- composizione del libro

def risolvi_voce(voce: dict, catalogo: dict, base_manifest: Path) -> tuple[dict, str, str, Path | None, str]:
    """(metadati, testo, provenienza, cartella immagini, id modulo)."""
    if "file" in voce:
        path = (base_manifest / voce["file"]).resolve()
        meta, testo = leggi_variante(path)
        return meta, testo, f"capitolo del docente ({voce['file']})", path.parent / "immagini", f"locale/{meta.get('modulo', path.stem)}"
    mid, vid = voce["modulo"], voce.get("variante", "base")
    meta, testo = leggi_variante(catalogo[mid]["_varianti"][vid]["_file"])
    return meta, testo, f"{mid}/{vid}", catalogo[mid]["_dir"] / "immagini", mid


FONT_PATH = "stile/font/atkinson-hyperlegible"
TYPST_STANDARD = {"mainfont": "Atkinson Hyperlegible", "fontsize": "11pt", "font-paths": [FONT_PATH],
                  "papersize": "a4", "lang": "it"}
TYPST_ALTA = {"mainfont": "Atkinson Hyperlegible", "fontsize": "14pt", "font-paths": [FONT_PATH],
              "papersize": "a4", "lang": "it", "margin": {"x": "2.2cm", "y": "2.2cm"},
              "include-before-body": {"text": "#set par(leading: 1.15em, justify: false, spacing: 1.8em)\n#set text(tracking: 0.02em)"}}

# PDF per chi ha dislessia: OpenDyslexic, testo non giustificato, righe e parole più distanziate,
# fondo color crema (indicazioni della British Dyslexia Association: evitare il bianco puro e la giustificazione)
TYPST_DISLESSIA = {"mainfont": "OpenDyslexic", "fontsize": "13pt", "font-paths": ["stile/font/opendyslexic"],
                   "papersize": "a4", "lang": "it", "margin": {"x": "2.2cm", "y": "2.2cm"},
                   "include-in-header": {"text": "#set page(fill: rgb(\"#fbf6e9\"))\n#set text(hyphenate: false)"},
                   "include-before-body": {"text": "#set par(leading: 1.25em, justify: false, spacing: 2em)\n"
                                                   "#set text(tracking: 0.01em, spacing: 120%, hyphenate: false)\n"
                                                   "#show heading: set block(above: 2em, below: 1em)"}}


def prima_frase(par: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", " ".join(par.split()))
    return m.group(1) if m else " ".join(par.split())


def scaletta(testo: str, titolo: str, meta: dict, extra: str = "") -> str:
    """Trasforma un capitolo in slide: titoli, elenchi, tabelle, immagini e riquadri restano;
    i paragrafi si riducono alla prima frase; le note diventano una slide finale 'Fonti'."""
    testo = re.sub(r"^\[\^[a-z0-9-]+\]:.*$", "", testo, flags=re.M)
    testo = NOTA_REF.sub("", testo)
    righe, blocchi, corrente, dentro = testo.splitlines(), [], [], 0
    for r in righe:
        if r.startswith(":::"):
            dentro += -1 if r.strip() == ":::" else 1
        if not r.strip() and dentro == 0:
            if corrente:
                blocchi.append(corrente); corrente = []
            continue
        corrente.append(r)
    if corrente:
        blocchi.append(corrente)
    slide, titolo_corr, conta = [f"---\ntitle: {json.dumps(titolo, ensure_ascii=False)}\n---\n"], None, 0
    for b in blocchi:
        primo = b[0]
        if primo.startswith("## "):
            titolo_corr, conta = primo[3:].strip(), 0
            slide.append(f"\n## {titolo_corr}\n")
            continue
        if conta >= 3 and titolo_corr:
            slide.append(f"\n## {titolo_corr} (segue)\n"); conta = 0
        if primo.startswith("### "):
            slide.append(f"**{primo[4:].strip()}**\n")
        elif primo.startswith(":::"):
            m = re.search(r'title="([^"]+)"', primo)
            interno = [x for x in b[1:] if not x.startswith(":::")]
            slide.append((f"**{m.group(1)}**\n\n" if m else "") + "\n".join(interno) + "\n")
        elif re.match(r"^(\s*[-*] |\s*\d+\. |\||!\[|>|\$\$)", primo):
            slide.append("\n".join(b) + "\n")
        else:
            slide.append(prima_frase(" ".join(b)) + "\n")
        conta += 1
    slide.append(extra)
    fonti = meta.get("fonti", [])
    if fonti:
        slide.append("\n## Fonti\n\n" + "\n".join(f"- {formatta_fonte(f)}" for f in fonti) + "\n")
    autori = ", ".join(meta.get("autori", []))
    slide.append(f"\n## Licenza\n\nTesto di {autori}, licenza CC BY-SA 4.0. Da *Edizioni Libere*.\n")
    return "\n".join(slide)


def svg_in_png(cartella: Path) -> None:
    for svg in cartella.rglob("*.svg"):
        png = svg.with_suffix(".png")
        try:
            import cairosvg
            cairosvg.svg2png(url=str(svg), write_to=str(png), output_width=1600)
        except Exception:
            if shutil.which("rsvg-convert"):
                subprocess.run(["rsvg-convert", "-w", "1600", "-o", str(png), str(svg)], check=False)


def quarto_render(cartella: Path, file: str | None = None) -> bool:
    cmd = ["quarto", "render"] + ([file] if file else [])
    r = subprocess.run(cmd, cwd=cartella, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  ✗ quarto render {file or ''} non riuscito:\n{r.stderr[-1500:]}")
    return r.returncode == 0


# ---------------------------------------------------------------- approfondimenti, testi d'autore, esercizi

MAPPA = re.compile(r"^::: *\{\.mappa ([^}]*)\}\s*\n(.*?)^:::\s*$", re.M | re.S)
ATTR = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')


def carte_osm(testo: str, out: Path) -> str:
    """Blocchi ::: {.mappa lat=.. lon=.. zoom=.. titolo=".."}: carta interattiva nel sito, statica nel PDF."""
    def sostituisci(m: re.Match) -> str:
        a = {k: (v1 or v2) for k, v1, v2 in ATTR.findall(m.group(1))}
        lat, lon, zoom = float(a["lat"]), float(a["lon"]), int(a.get("zoom", 12))
        titolo = a.get("titolo", "Carta")
        didascalia = m.group(2).strip().rstrip(".")
        nome = f"{lat:.4f}_{lon:.4f}_{zoom}.png".replace("-", "m")
        connettori.mappa_statica(lat, lon, zoom, connettori.CACHE / "mappe" / nome, marcatore=a.get("marcatore", "si") != "no")
        dest = out / "capitoli" / "immagini" / "mappe"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(connettori.CACHE / "mappe" / nome, dest / nome)
        credito = f"{connettori.CREDITO_OSM}, dati disponibili con licenza ODbL: {connettori.URL_OSM}"
        testo_alt = f"Carta di OpenStreetMap: {titolo}"
        return (f"::: {{.content-visible when-format=\"html\"}}\n"
                f"```{{=html}}\n<figure class=\"el-mappa\"><div class=\"el-mappa-carta\" data-lat=\"{lat}\" data-lon=\"{lon}\" "
                f"data-zoom=\"{zoom}\" data-marcatore=\"{a.get('marcatore', 'si')}\" role=\"img\" aria-label=\"{testo_alt}\"></div>"
                f"<figcaption><strong>{titolo}</strong>{(' — ' + didascalia) if didascalia else ''} "
                f"<span class=\"el-crediti\"><a href=\"{connettori.URL_OSM}\">{connettori.CREDITO_OSM}</a></span></figcaption></figure>\n```\n:::\n\n"
                f"::: {{.content-hidden when-format=\"html\"}}\n"
                f"![**{titolo}**{(' — ' + didascalia) if didascalia else ''}. {credito}.](immagini/mappe/{nome}){{fig-alt=\"{testo_alt}\"}}\n:::\n")
    return MAPPA.sub(sostituisci, testo)


def prepara_immagini(testo: str, dir_img: Path, sotto: str, out: Path) -> str:
    """Copia nel libro le immagini usate e riscrive i percorsi."""
    if IMG_REF.search(testo):
        dest = out / "capitoli" / "immagini" / sotto
        dest.mkdir(parents=True, exist_ok=True)
        for nome_img in set(IMG_REF.findall(testo)):
            sorgente = dir_img / nome_img
            if not sorgente.exists():  # immagine presa da Wikimedia Commons
                sorgente = connettori.CACHE / "commons" / "file" / nome_img
            shutil.copy2(sorgente, dest / nome_img)
        testo = testo.replace("../immagini/", f"immagini/{sotto}/")
    return testo


def rinomina_note(testo: str, m: dict, prefisso: str) -> tuple[str, str]:
    """Rende uniche le note di un contenuto inserito nel capitolo e ne restituisce le definizioni."""
    ids = {f["id"] for f in m.get("fonti", [])}
    testo = NOTA_REF.sub(lambda x: f"[^{prefisso}-{x.group(1)}]" if x.group(1) in ids else x.group(0), testo)
    defs = "\n".join(f"[^{prefisso}-{f['id']}]: {formatta_fonte(f)}" for f in m.get("fonti", []))
    return testo, defs


def inserisci_dopo(testo: str, titolo: str, blocco: str) -> str | None:
    """Inserisce il blocco alla fine della sezione '## titolo'. None se la sezione non esiste."""
    m = re.search(rf"^## {re.escape(titolo)}\s*$", testo, re.M)
    if not m:
        return None
    dopo = re.search(r"^## ", testo[m.end():], re.M)
    pos = m.end() + dopo.start() if dopo else len(testo)
    return testo[:pos].rstrip() + "\n\n" + blocco.strip() + "\n\n" + testo[pos:]


def link_scheda(scheda: str) -> str:
    return (f"\n::: {{.content-visible when-format=\"html\"}}\n"
            f"[Scheda da stampare (PDF)](../scarica/{scheda}.pdf){{.el-scheda}}\n:::\n")


def blocco_approfondimento(m: dict, testo: str, scheda: str | None) -> str:
    return (f"::: {{.callout-tip .el-approfondimento title={json.dumps('Approfondimento — ' + m['titolo'], ensure_ascii=False)}}}\n"
            + testo.strip() + "\n" + (link_scheda(scheda) if scheda else "") + ":::\n")


def dividi_testo(testo: str) -> tuple[str, str, str]:
    """(originale, traduzione, resto) da un testo d'autore."""
    parti = {}
    for nome in ("originale", "traduzione"):
        m = re.search(rf"^::: *\{{?\.?{nome}\}}? *\n(.*?)\n::: *$", testo, re.S | re.M)
        parti[nome] = m.group(1).strip() if m else ""
        if m:
            testo = testo.replace(m.group(0), "")
    return parti["originale"], parti["traduzione"], testo.strip()


NOMI_LICENZE = {"CC0-1.0": "CC0", "pubblico-dominio": "pubblico dominio", "propria-CC-BY-SA-4.0": "CC BY-SA 4.0",
                **{f"CC-BY-{v}": f"CC BY {v}" for v in ("2.0", "2.5", "3.0", "4.0")},
                **{f"CC-BY-SA-{v}": f"CC BY-SA {v}" for v in ("2.0", "2.5", "3.0", "4.0")}}


def credito_esterno(t: dict) -> str:
    """Attribuzione di un testo di altri, come chiedono le licenze CC e i termini d'uso di Wikimedia."""
    s = f"«[{t['titolo']}]({t.get('revisione') or t['url']})»" + (f", {t['sito']}" if t.get("sito") else "")
    s += f", {t['autori']}, {NOMI_LICENZE.get(t['licenza'], t['licenza'])}"
    return s + (f" ({t['modifiche']})" if t.get("modifiche") else "")


def crediti_testo(m: dict) -> str:
    e = m["edizione"]
    s = f"Testo originale: [{e['titolo']}]({e['url']}), in pubblico dominio."
    t = m.get("traduzione")
    if t:
        s += f" Traduzione di {t['autore']}, licenza CC BY-SA 4.0"
        s += (", realizzata con l'aiuto di strumenti di traduzione automatica e rivista dall'autore." if t.get("assistita_da_ai") else ".")
    return s


def blocco_testo(m: dict, testo: str, scheda: str | None, titolo_livello: str = "####") -> str:
    orig, trad, resto = dividi_testo(testo)
    rif = f"{m['autore_opera']}, *{m['opera']}*" + (f", {m['passo']}" if m.get("passo") else "")
    lingua = m.get("lingua_originale", "it")
    righe = ["::: {.el-testo}", f"{titolo_livello} {m['titolo']} {{.unnumbered .unlisted}}", "", rif, ""]
    if trad:
        righe += ["::::: {layout-ncol=2}", f"::: {{.el-originale lang=\"{lingua}\"}}", orig, ":::",
                  "::: {.el-traduzione}", trad, ":::", ":::::", ""]
    else:
        righe += [f"::: {{.el-originale lang=\"{lingua}\"}}", orig, ":::", ""]
    if resto:
        righe += [resto, ""]
    righe += [f"[{crediti_testo(m)}]{{.el-crediti}}", ""]
    if scheda:
        righe.append(link_scheda(scheda))
    righe.append(":::")
    return "\n".join(righe) + "\n"


def testo_senza_riquadro(m: dict, testo: str) -> str:
    """Il testo d'autore come pagina a sé (capitolo di un'antologia o scheda): senza riquadro né titolo."""
    b = blocco_testo(m, testo, None)
    b = re.sub(r"^::: \{\.el-testo\}\n#### .*\n", "", b)
    b = b.rstrip()
    return b[:-3].rstrip() if b.endswith(":::") else b


def slide_testo(m: dict, testo: str) -> str:
    orig, trad, _ = dividi_testo(testo)
    titolo = f"{m['autore_opera']}, {m['opera']}" + (f", {m['passo']}" if m.get("passo") else "")
    if not trad:
        return f"\n## {titolo}\n\n{orig}\n"
    return (f"\n## {titolo}\n\n:::: {{.columns}}\n::: {{.column width=\"50%\"}}\n{orig}\n:::\n"
            f"::: {{.column width=\"50%\"}}\n{trad}\n:::\n::::\n")


def soluzione_esercizio(m: dict) -> str:
    t = m["tipo"]
    s = ""
    if t == "scelta-multipla":
        i, o = next((i, o) for i, o in enumerate(m["opzioni"]) if o.get("corretta"))
        s = f"Risposta corretta: {chr(97 + i)}) {o['testo']}. "
    elif t == "vero-falso":
        s = ("Vero. " if m["risposta"] else "Falso. ")
    elif t == "completamento":
        s = "Risposte accettate: " + ", ".join(m["risposte"]) + ". "
    return (s + (m.get("soluzione") or "")).strip()


def blocco_esercizio(n: int, m: dict, testo: str, soluzioni_html: bool, soluzione_stampa: bool = False) -> str:
    stelle = " " + "★" * int(m.get("difficolta", 1))
    righe = [f"**Esercizio {n}**" + (f" — {m['titolo']}" if m.get("titolo") else "") + stelle, "", testo.strip(), ""]
    t = m["tipo"]
    if t in ("scelta-multipla", "vero-falso"):
        opz = [o["testo"] for o in m["opzioni"]] if t == "scelta-multipla" else ["Vero", "Falso"]
        corr = (next(i for i, o in enumerate(m["opzioni"]) if o.get("corretta")) if t == "scelta-multipla"
                else (0 if m["risposta"] else 1))
        righe += ['::: {.content-visible when-format="html"}', f'::: {{.el-quiz data-corretta="{corr}"}}']
        righe += [f"- {o}" for o in opz] + [":::", ":::", "", '::: {.content-visible unless-format="html"}']
        righe += ([f"{chr(97 + i)}) {o}" + ("  " if i < len(opz) - 1 else "") for i, o in enumerate(opz)]
                  if t == "scelta-multipla" else ["Vero ☐  Falso ☐"])
        righe += [":::", ""]
    elif t == "completamento":
        righe += ['::: {.content-visible when-format="html"}',
                  f'::: {{.el-completa data-risposte="{"|".join(m["risposte"])}"}}', "Scrivi la risposta.", ":::", ":::", ""]
    if soluzioni_html:
        righe += ['::: {.content-visible when-format="html"}', '::: {.callout-note collapse="true" title="Soluzione"}',
                  soluzione_esercizio(m), ":::", ":::", ""]
    if soluzione_stampa:
        righe += [f"*Soluzione:* {soluzione_esercizio(m)}", ""]
    return "\n".join(righe)


def gift(m: dict, testo: str) -> str:
    """Domanda in formato GIFT (Moodle)."""
    def esc(s: str) -> str:
        s = s.replace("\\", "\\\\")  # la barra rovesciata (comandi TeX) va raddoppiata in GIFT
        s = re.sub(r"(?<!\$)\$(?!\$)(.+?)(?<!\$)\$(?!\$)", r"$$\1$$", s)  # formule per il filtro TeX di Moodle
        return re.sub(r"([~=#{}:])", r"\\\1", s)
    corpo = esc(re.sub(r"\n{2,}", "\n", testo.strip())).replace("\n", "\\n")
    titolo = esc(m.get("titolo") or "Esercizio")
    t = m["tipo"]
    if t == "scelta-multipla":
        r = "\n".join(("=" if o.get("corretta") else "~") + esc(o["testo"]) for o in m["opzioni"])
        return f"::{titolo}::[markdown]{corpo} {{\n{r}\n}}"
    if t == "vero-falso":
        return f"::{titolo}::[markdown]{corpo} {{{'T' if m['risposta'] else 'F'}}}"
    if t == "completamento":
        return f"::{titolo}::[markdown]{corpo} {{" + " ".join("=" + esc(x) for x in m["risposte"]) + "}"
    return f"::{titolo}::[markdown]{corpo} {{}}"


# ---------------------------------------------------------------- uscite singole

def esporta_singoli(out: Path, capitoli: list[dict], info: dict, extra: dict) -> None:
    """PDF standard e ad alta leggibilità, slide web e PowerPoint per ogni capitolo; schede di approfondimenti
    e testi; eserciziari; PDF alta leggibilità del libro; esercizi per Moodle."""
    singoli = out.parent / "_singoli" / out.name
    if singoli.exists():
        shutil.rmtree(singoli)
    singoli.mkdir(parents=True)
    shutil.copytree(ROOT / "stile", singoli / "stile")
    if (out / "capitoli" / "immagini").exists():
        shutil.copytree(out / "capitoli" / "immagini", singoli / "immagini")
        svg_in_png(singoli / "immagini")
    scarica = out / "_libro" / "scarica"
    scarica.mkdir(parents=True, exist_ok=True)

    def fm(titolo, formato):
        return "---\n" + yaml.safe_dump({"title": titolo, "lang": "it", "format": formato}, allow_unicode=True, sort_keys=False) + "---\n\n"

    def pdf(nome, titolo, corpo, formato=TYPST_STANDARD):
        (singoli / f"{nome}.qmd").write_text(fm(titolo, {"typst": formato}) + corpo, encoding="utf-8")
        if quarto_render(singoli, f"{nome}.qmd"):
            shutil.copy2(singoli / f"{nome}.pdf", scarica / f"{nome}.pdf")

    tutto = []
    for c in capitoli:
        base, titolo, corpo, coda = c["base"], c["titolo"], c["corpo"], c["coda"]
        pdf(base, titolo, corpo + coda)
        pdf(f"{base}-alta-leggibilita", titolo, corpo + coda, TYPST_ALTA)
        pdf(f"{base}-dislessia", titolo, corpo + coda, TYPST_DISLESSIA)
        slide = scaletta(c["testo_slide"], titolo, c["meta"], c.get("extra_slide", ""))
        slide = re.sub(r"(immagini/[^)\s]+)\.svg", r"\1.png", slide) if any((singoli / "immagini").rglob("*.png")) else slide
        testa, resto = slide.split("---\n", 2)[1], slide.split("---\n", 2)[2]
        meta_slide = yaml.safe_load(testa)
        meta_slide.update({"lang": "it", "format": {
            "revealjs": {"embed-resources": True, "theme": "simple", "slide-number": True, "scrollable": True,
                         "css": ["stile/font.css", "stile/slide.css"], "output-file": f"{base}-slide.html"},
            "pptx": {"output-file": f"{base}.pptx"}}})
        (singoli / f"{base}-slide.qmd").write_text("---\n" + yaml.safe_dump(meta_slide, allow_unicode=True, sort_keys=False) + "---\n" + resto, encoding="utf-8")
        quarto_render(singoli, f"{base}-slide.qmd")
        for f in (f"{base}-slide.html", f"{base}.pptx"):
            if (singoli / f).exists():
                shutil.copy2(singoli / f, scarica / f)
        for s in c.get("schede", []):
            pdf(s["nome"], s["titolo"], s["corpo"])
        tutto.append(f"# {titolo}\n\n" + re.sub(r"^## ", "### ", re.sub(r"^# ", "## ", corpo, flags=re.M), flags=re.M))
    # libro intero ad alta leggibilità
    pdf("libro-alta-leggibilita", info.get("titolo", "Libro"), "\n\n".join(tutto), {**TYPST_ALTA, "toc": True})
    pdf("libro-dislessia", info.get("titolo", "Libro"), "\n\n".join(tutto), {**TYPST_DISLESSIA, "toc": True})
    # eserciziari: per lo studente e per il docente (con le soluzioni)
    if extra.get("esercizi_studente"):
        pdf("eserciziario", f"Esercizi — {info.get('titolo', 'Libro')}", extra["esercizi_studente"])
        pdf("eserciziario-soluzioni", f"Esercizi con soluzioni — {info.get('titolo', 'Libro')}", extra["esercizi_docente"])
    if extra.get("gift"):
        (scarica / "esercizi-moodle.gift").write_text(extra["gift"], encoding="utf-8")
    # PDF ed EPUB del libro prodotti da Quarto
    for est in ("pdf", "epub"):
        for f in (out / "_libro").glob(f"*.{est}"):
            shutil.copy2(f, scarica / f"libro.{est}")


def barra_scarica(base: str) -> str:
    return ("::: {.content-visible when-format=\"html\"}\n::: {.el-scarica}\n"
            f"[PDF del capitolo](../scarica/{base}.pdf) "
            f"[PDF alta leggibilità](../scarica/{base}-alta-leggibilita.pdf) "
            f"[PDF per la dislessia](../scarica/{base}-dislessia.pdf) "
            f"[Slide](../scarica/{base}-slide.html) "
            f"[PowerPoint](../scarica/{base}.pptx)\n:::\n:::\n\n")


def componi_libro(manifest_path: Path, catalogo: dict, mappe: dict, rendi: bool) -> Path:
    man = leggi_manifest(manifest_path, catalogo, mappe)
    curr = mappe.get(man.get("curricolo"))
    nome = re.sub(r"[^a-z0-9]+", "-", (man.get("id") or manifest_path.stem).lower()).strip("-")
    out = ROOT / "build" / nome
    if out.exists():
        shutil.rmtree(out)
    (out / "capitoli").mkdir(parents=True)
    shutil.copytree(ROOT / "stile", out / "stile")
    soluzioni_html = bool(man.get("soluzioni_nel_libro"))

    capitoli_quarto, provenienze, crediti_img, coperti, inclusi, avvisi, n = [], [], [], set(), set(), [], 0
    esterni: list[tuple[str, dict]] = []
    date_libro: list[str] = []
    capitoli, gift_righe, es_stud, es_doc = [], [], [], []
    for parte in man["parti"]:
        voci = []
        for voce in parte.get("moduli") or []:
            n += 1
            if "testo" in voce:  # testo d'autore come capitolo (antologie)
                mid, _, tid = voce["testo"].rpartition("/")
                meta, testo = leggi_variante(catalogo[mid]["_testi"][tid]["_file"])
                sotto = f"{mid.replace('/', '-')}-{tid}"
                testo = prepara_immagini(testo, catalogo[mid]["_dir"] / "immagini", mid.replace("/", "-"), out)
                testo = testo_senza_riquadro(meta, testo)
                prov, mod_meta, dir_img = f"{mid}/testi/{tid}", {}, catalogo[mid]["_dir"] / "immagini"
                variante_testo = testo
            else:
                meta, testo, prov, dir_img, mid = risolvi_voce(voce, catalogo, manifest_path.parent)
                sotto = mid.replace("/", "-")
                testo = prepara_immagini(testo, dir_img, sotto, out)
                variante_testo = testo
            for pre in catalogo.get(mid, {}).get("prerequisiti", []):
                if pre not in inclusi:
                    avvisi.append(f"'{mid}' presuppone '{pre}', che non lo precede nel libro")
            inclusi.add(mid)
            coperti.update(meta.get("codici", []))
            altre = [d for d in meta.get("discipline", []) if d != man["disciplina"]]
            if mid.split("/")[0] not in ("locale", man["disciplina"]) or altre:
                avvisi.append(f"'{meta['titolo']}' è interdisciplinare ({', '.join(meta.get('discipline', []))})")
            titolo = voce.get("titolo") or meta["titolo"]
            base = f"{n:02d}-{sotto}"
            crediti_cap = [(titolo, Path(i["file"]).name, i["autore"], i["licenza"], i["fonte"]) for i in meta.get("immagini", [])]
            note_extra, fine, schede, extra_slide = [], {"approfondimenti": [], "testi": []}, [], ""

            # approfondimenti e testi d'autore agganciati al capitolo
            for cart in ("approfondimenti", "testi"):
                for eid in voce.get(cart) or []:
                    em, et = leggi_variante(catalogo[mid][f"_{cart}"][eid]["_file"])
                    et = prepara_immagini(et, dir_img, sotto, out)
                    et_note, defs = rinomina_note(et, em, eid)
                    note_extra.append(defs)
                    scheda = f"scheda-{base}-{eid}"
                    blocco = (blocco_approfondimento(em, et_note, scheda) if cart == "approfondimenti"
                              else blocco_testo(em, et_note, scheda))
                    coll = em.get("collocazione", "fine")
                    nuovo = inserisci_dopo(testo, coll[5:].strip(), blocco) if coll.startswith("dopo:") else None
                    if coll.startswith("dopo:") and nuovo is None:
                        avvisi.append(f"'{em['titolo']}': la sezione «{coll[5:].strip()}» non c'è in questa variante, va in fondo al capitolo")
                    if nuovo is not None:
                        testo = nuovo
                    else:
                        fine[cart].append(blocco)
                    corpo_scheda = (aggiungi_note(et.strip(), em) if cart == "approfondimenti"
                                    else testo_senza_riquadro(em, et))
                    autori_e = ", ".join(em.get("autori", []))
                    corpo_scheda += f"\n\n---\n\n*{em['titolo']} — {autori_e}, licenza CC BY-SA 4.0. Da Edizioni Libere ({mid}/{cart}/{eid}).*\n"
                    schede.append({"nome": scheda, "titolo": em["titolo"], "corpo": carte_osm(corpo_scheda, out)})
                    crediti_cap += [(em["titolo"], Path(i["file"]).name, i["autore"], i["licenza"], i["fonte"]) for i in em.get("immagini", [])]
                    esterni += [(em["titolo"], t) for t in em.get("testi_esterni", [])]
                    provenienze.append((f"{'Approfondimento' if cart == 'approfondimenti' else 'Testo'}: {em['titolo']}",
                                        f"{mid}/{cart}/{eid}", autori_e, NOMI_LICENZE.get(em.get("licenza", ""), em.get("licenza", "")),
                                        data_estesa(date_git([catalogo[mid][f"_{cart}"][eid]["_file"]])[1])))
                    coperti.update(em.get("codici", []))
                    extra_slide += (slide_testo(em, et) if cart == "testi" else "")
            titoli_ap = [catalogo[mid]["_approfondimenti"][e]["titolo"] for e in voce.get("approfondimenti") or []]
            if titoli_ap:
                extra_slide += "\n## Per saperne di più\n\n" + "\n".join(f"- {t}" for t in titoli_ap) + "\n"

            # esercizi
            sel = voce.get("esercizi")
            disponibili = catalogo.get(mid, {}).get("_esercizi", {})
            ids = (sorted((e for e, em in disponibili.items() if man["classe"] in em.get("classe", [])),
                          key=lambda e: (disponibili[e].get("difficolta", 1), e)) if sel == "tutti" else (sel or []))
            blocchi_es, blocchi_stud, blocchi_doc = [], [], []
            for k, eid in enumerate(ids, 1):
                em, et = leggi_variante(disponibili[eid]["_file"])
                et = prepara_immagini(et, dir_img, sotto, out)
                et, defs = rinomina_note(et, em, f"es-{eid}")
                note_extra.append(defs)
                blocchi_es.append(blocco_esercizio(k, em, et, soluzioni_html))
                blocchi_stud.append(blocco_esercizio(k, em, et, False))
                blocchi_doc.append(blocco_esercizio(k, em, et, False, soluzione_stampa=True))
                gift_righe.append(f"// {mid}/esercizi/{eid}\n" + gift(em, et))
                coperti.update(em.get("codici", []))
                crediti_cap += [(f"Esercizio {k}", Path(i["file"]).name, i["autore"], i["licenza"], i["fonte"]) for i in em.get("immagini", [])]
            if ids:
                gift_righe.insert(len(gift_righe) - len(ids), f"$CATEGORY: Edizioni Libere/{info_titolo(man)}/{titolo}")
                es_stud.append(f"# {titolo}\n\n" + "\n\n".join(blocchi_stud))
                es_doc.append(f"# {titolo}\n\n" + "\n\n".join(blocchi_doc))

            crediti_img += crediti_cap
            fname = f"capitoli/{base}.qmd"
            nota = (f"::: {{.callout-note title=\"Nota del docente\"}}\n{voce['nota_docente']}\n:::\n\n"
                    if voce.get("nota_docente") else "")
            corpo = nota + aggiungi_note(testo.strip(), meta)
            if fine["approfondimenti"]:
                corpo += "\n\n## Per saperne di più\n\n" + "\n\n".join(fine["approfondimenti"])
            if fine["testi"]:
                corpo += "\n\n## Testi e documenti\n\n" + "\n\n".join(fine["testi"])
            if blocchi_es:
                corpo += "\n\n## Esercizi\n\n" + "\n\n".join(blocchi_es)
            corpo += "\n\n" + "\n".join(d for d in note_extra if d) + "\n"
            corpo = carte_osm(corpo, out)
            prima, ultima = date_git(file_della_voce(voce, catalogo, manifest_path.parent))
            date_libro.append(ultima)
            riga = f"[{riga_date(prima, ultima)}]{{.el-date}}\n\n"
            (out / fname).write_text(f"---\ntitle: {json.dumps(titolo, ensure_ascii=False)}\n---\n\n"
                                     + riga + barra_scarica(base) + corpo, encoding="utf-8")
            autori = ", ".join(meta.get("autori", []))
            coda = f"\n\n---\n\n*Testo di {autori}, licenza CC BY-SA 4.0. Da Edizioni Libere ({prov}).*"
            if meta.get("testi_esterni"):
                coda += "\n\n*Contiene testo adattato da:* " + "; ".join(credito_esterno(t) for t in meta["testi_esterni"]) + "."
                esterni += [(titolo, t) for t in meta["testi_esterni"]]
            if crediti_cap:
                coda += "\n\n*Immagini:* " + "; ".join(f"{f} — {a}, {NOMI_LICENZE.get(l, l)}, {s}" for _, f, a, l, s in crediti_cap) + "."
            capitoli.append({"base": base, "titolo": titolo, "corpo": corpo, "coda": coda + "\n",
                             "testo_slide": variante_testo, "meta": meta, "schede": schede, "extra_slide": extra_slide})
            voci.append(fname)
            provenienze.append((titolo, prov, autori, NOMI_LICENZE.get(meta.get("licenza", ""), meta.get("licenza", "")), data_estesa(ultima)))
        capitoli_quarto.append({"part": parte["titolo"], "chapters": voci})

    info = man.get("libro", {})
    commit = commit_corrente()
    idx = [f"# {info.get('titolo', 'Libro')} {{.unnumbered}}\n"]
    for chiave, etichetta in (("classe", "Classe"), ("scuola", "Scuola"), ("anno_scolastico", "Anno scolastico"), ("docente", "Composto da")):
        if info.get(chiave):
            idx.append(f"**{etichetta}:** {info[chiave]}  ")
    m_prima, _ = date_git([manifest_path])
    ultima_libro = max(date_libro + [m_prima])
    idx.append(f"\n[Composto il {data_estesa(m_prima)}. Ultimo aggiornamento dei contenuti: {data_estesa(ultima_libro)}."
               + (f" Versione del catalogo: `{man['versione_catalogo'][:7]}`, fissata dal docente." if man.get("versione_catalogo") else "")
               + "]{.el-date}\n")
    if info.get("presentazione"):
        idx.append("\n" + info["presentazione"].strip() + "\n")
    url_libro = f"https://edizionilibere.eu/libri/{nome}/"
    f_doi = ROOT / "build" / "zenodo" / f"{nome}.json"
    doi = json.loads(f_doi.read_text()).get("doi") if f_doi.exists() else None
    if doi:
        idx.append(f"\n**DOI:** [{doi}](https://doi.org/{doi}) — per citare questa edizione.\n")
    try:
        import qrcode
        import qrcode.image.svg
        qrcode.make(url_libro, image_factory=qrcode.image.svg.SvgPathImage, border=1).save(str(out / "stile" / "qr-libro.svg"))
        qr = "![](stile/qr-libro.svg){fig-alt=\"Codice QR che apre questo libro\" width=\"120px\"}"
    except ImportError:
        qr = ""
    idx.append(f"\n::: {{.el-studenti}}\n{qr}\n\n**Indirizzo del libro per gli studenti**  \n<{url_libro}>  \n"
               "Da qui si legge e si scarica esattamente questa edizione.\n:::\n")
    link = ("[PDF del libro](scarica/libro.pdf) [PDF alta leggibilità](scarica/libro-alta-leggibilita.pdf) "
            "[PDF per la dislessia](scarica/libro-dislessia.pdf) [EPUB](scarica/libro.epub)")
    if es_stud:
        link += (" [Eserciziario](scarica/eserciziario.pdf) [Eserciziario con soluzioni](scarica/eserciziario-soluzioni.pdf)"
                 " [Esercizi per Moodle (GIFT)](scarica/esercizi-moodle.gift)")
    idx.append("\n::: {.content-visible when-format=\"html\"}\n::: {.el-scarica}\n" + link + "\n:::\n:::\n")
    idx.append("\nOgni capitolo si scarica anche da solo, in PDF, PDF ad alta leggibilità, PDF per la dislessia, slide web e PowerPoint. "
               "Il pulsante **Aa Lettura** in basso a destra cambia carattere, dimensione, spaziatura e contrasto, "
               "e legge il testo ad alta voce.\n")
    (out / "index.qmd").write_text("\n".join(idx) + "\n", encoding="utf-8")

    colore = connettori.colore_libro(nome, info.get("colore"))
    autori_libro = []
    for _, _, a, _, _ in provenienze:
        autori_libro += [x.strip() for x in a.split(",") if x.strip() and x.strip() not in autori_libro]
    (out / "info.json").write_text(json.dumps({
        "id": nome, "tipo": "scolastico", "titolo": info.get("titolo", nome), "sottotitolo": info.get("sottotitolo"),
        "descrizione": (info.get("presentazione") or "").strip(), "autori": autori_libro, "docente": info.get("docente"),
        "colore": colore, "composto": m_prima, "aggiornato": ultima_libro, "doi": doi,
        "versione_catalogo": man.get("versione_catalogo"), "url": url_libro}, ensure_ascii=False), encoding="utf-8")
    (out / "stile" / "colore.html").write_text(f"<style>:root {{ --el-colore: {colore}; }}</style>\n", encoding="utf-8")
    traguardi = {k: v for k, v in (curr or {}).get("codici", {}).items() if v["tipo"] == "traguardo"}
    col = ["# Fonti e licenze {.unnumbered}\n",
           f"Libro composto il {date.today().strftime('%d/%m/%Y')} con *Edizioni Libere*"
           + (f", versione del catalogo `{commit}`" if commit else "") + ". "
           "Tutti i testi sono rilasciati con licenza [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.it); "
           "i testi d'autore riprodotti sono in pubblico dominio e le loro traduzioni sono originali.\n",
           "## Testi\n", "| Capitolo | Provenienza | Autori | Licenza | Aggiornato il |", "|---|---|---|---|---|"]
    col += [f"| {t} | {p} | {a} | {l} | {d} |" for t, p, a, l, d in provenienze]
    if esterni:
        col += ["\n## Testi di altri adattati\n", "| Capitolo | Testo | Autori | Licenza | Modifiche |", "|---|---|---|---|---|"]
        col += [f"| {c} | [{t['titolo']}]({t.get('revisione') or t['url']}) ({t.get('sito', '')}) | {t['autori']} | {NOMI_LICENZE.get(t['licenza'], t['licenza'])} | {t.get('modifiche', '')} |" for c, t in esterni]
    if crediti_img:
        col += ["\n## Immagini\n", "| Capitolo | File | Autore | Licenza | Fonte |", "|---|---|---|---|---|"]
        col += [f"| {t} | {f} | {a} | {NOMI_LICENZE.get(l, l)} | {s} |" for t, f, a, l, s in crediti_img]
    if curr:
        col.append(f"\n## Copertura dei traguardi ({curr['riferimento']['norma']})\n")
        col.append("Testo ufficiale delle Indicazioni nazionali.\n")
        col += [f"- {'✅' if k in coperti else '⬜'} **{k}** — {v['testo']}" for k, v in traguardi.items()]
    (out / "fonti-e-licenze.qmd").write_text("\n".join(col) + "\n", encoding="utf-8")

    formati_base = {
        "html": {"theme": "cosmo", "toc": True, "css": ["stile/font.css", "stile/lettura.css", "stile/libro.css", "stile/leaflet/leaflet.css"],
                 "include-in-header": ["stile/colore.html"],
                 "include-after-body": ["stile/lettura.html", "stile/mappe.html"]},
        "epub": {},
    }
    formati = {}
    for f in (man.get("formati") or ["html", "pdf", "epub"]):
        if f == "pdf":
            formati["typst"] = {**TYPST_STANDARD, "toc": True}  # PDF con Typst: niente LaTeX da installare
        else:
            formati[f] = formati_base[f]
    libro = {"title": info.get("titolo", "Libro"), "subtitle": info.get("sottotitolo"), "author": info.get("docente"),
             "favicon": "stile/favicon.svg", "sidebar": {"logo": "stile/logo-marchio.svg"},
             "chapters": ["index.qmd", *capitoli_quarto], "appendices": ["fonti-e-licenze.qmd"]}
    quarto = {"project": {"type": "book", "output-dir": "_libro", "resources": ["stile/font/**", "stile/leaflet/**"]},
              "book": {k: v for k, v in libro.items() if v},
              "lang": "it",
              "format": formati}
    (out / "_quarto.yml").write_text(yaml.safe_dump(quarto, allow_unicode=True, sort_keys=False), encoding="utf-8")

    mancanti = sorted(set(traguardi) - coperti)
    print(f"Libro '{info.get('titolo', nome)}': {n} capitoli in {len(capitoli_quarto)} parti → build/{nome}")
    if curr:
        print(f"  Traguardi coperti: {', '.join(sorted(set(traguardi) & coperti)) or 'nessuno'}"
              + (f" | non coperti: {', '.join(mancanti)}" if mancanti else ""))
    if es_stud:
        print(f"  Esercizi: {sum(1 for r in gift_righe if r.startswith('//'))}")
    for a in avvisi:
        print(f"  ⚠ {a}")
    extra = {"esercizi_studente": "\n\n".join(es_stud), "esercizi_docente": "\n\n".join(es_doc),
             "gift": ("\n\n".join(gift_righe) + "\n") if gift_righe else ""}
    if rendi:
        if not shutil.which("quarto"):
            print("  (Quarto non installato: progetto generato ma non reso.)")
            return out
        if quarto_render(out):
            esporta_singoli(out, capitoli, info, extra)
            print(f"  Scaricabili: {len(list((out / '_libro' / 'scarica').iterdir()))} file in _libro/scarica")
    return out


def info_titolo(man: dict) -> str:
    return (man.get("libro") or {}).get("titolo", man.get("id", "Libro")).replace("/", "-")


# ---------------------------------------------------------------- CLI

def anteprime(catalogo: dict) -> None:
    """Una pagina di lettura per ogni versione di ogni argomento: build/anteprime/<disciplina>/<modulo>/<versione>/."""
    import tempfile
    base = ROOT / "build" / "anteprime"
    if base.exists():
        shutil.rmtree(base)
    for mid, m in catalogo.items():
        for vid, v in m["_varianti"].items():
            dest = base / mid / vid
            dest.mkdir(parents=True)
            meta, testo = leggi_variante(v["_file"])
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                testo = prepara_immagini(testo, m["_dir"] / "immagini", "v", out)
                testo = carte_osm(aggiungi_note(testo.strip(), meta), out)
                if (out / "capitoli" / "immagini").exists():
                    shutil.copytree(out / "capitoli" / "immagini", dest / "immagini")
            # nell'anteprima basta la carta statica
            testo = re.sub(r'::: \{\.content-visible when-format="html"\}\n```\{=html\}.*?```\n:::\n', "", testo, flags=re.S)
            testo = re.sub(r'::: \{\.content-hidden when-format="html"\}\n(.*?)\n:::\n', r"\1\n", testo, flags=re.S)
            html = subprocess.run([*(["pandoc"] if shutil.which("pandoc") else ["quarto", "pandoc"]), "-f", "markdown", "-t", "html5", "--wrap=none"], input=testo,
                                  capture_output=True, text=True, check=True).stdout
            (dest / "corpo.html").write_text(html, encoding="utf-8")
    print(f"Anteprime scritte in {base.relative_to(ROOT)}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("valida")
    sub.add_parser("catalogo")
    sub.add_parser("cms")
    sub.add_parser("anteprime")
    pl = sub.add_parser("libro")
    pl.add_argument("manifest", type=Path, nargs="+")
    pl.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    mappe, codici = carica_curricoli()
    catalogo = carica_catalogo()
    errori = valida(catalogo, codici, mappe)
    if errori:
        print("Errori di validazione:")
        for e in errori:
            print("  ✗", e)
        return 1

    if args.cmd == "valida":
        nv = sum(len(m["_varianti"]) for m in catalogo.values())
        senza = [f"{mid}/{vid}" for mid, m in catalogo.items() for vid, v in m["_varianti"].items() if not v.get("fonti")]
        for s in senza:
            print(f"  ⚠ {s}: nessuna fonte dichiarata")
        print(f"OK: {len(mappe)} mappe curricolari, {len(catalogo)} moduli, {nv} varianti, "
              f"{len(list(MANIFEST.glob('*.yaml')))} libri.")
    elif args.cmd == "catalogo":
        print(f"Catalogo scritto in {esporta_catalogo(catalogo, mappe).relative_to(ROOT)}")
    elif args.cmd == "anteprime":
        anteprime(catalogo)
    elif args.cmd == "cms":
        print(f"Configurazione del CMS scritta in {genera_cms(catalogo, mappe, codici).relative_to(ROOT)}")
    elif args.cmd == "libro":
        for m in args.manifest:
            sha = (yaml.safe_load(Path(m).read_text(encoding="utf-8")) or {}).get("versione_catalogo")
            cat = catalogo_fissato(str(sha)) if sha else catalogo
            componi_libro(m, cat, mappe, rendi=not args.no_render)
    return 0


if __name__ == "__main__":
    sys.exit(main())
