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
import sys
from datetime import date
from pathlib import Path

import yaml

try:
    import jsonschema
except ImportError:  # la validazione dello schema è facoltativa
    jsonschema = None

ROOT = Path(__file__).resolve().parent.parent
MODULI = ROOT / "moduli"
CURRICOLI = ROOT / "curricoli"
MANIFEST = ROOT / "manifest"
SCHEMA = json.loads((ROOT / "schema" / "variante.schema.json").read_text(encoding="utf-8"))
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


def leggi_variante(path: Path) -> tuple[dict, str]:
    m = FM.match(path.read_text(encoding="utf-8"))
    if not m:
        raise Errore(f"{path.relative_to(ROOT)}: manca il blocco di metadati YAML iniziale")
    return _date_in_testo(yaml.safe_load(m.group(1)) or {}), m.group(2)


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


def carica_catalogo() -> dict:
    """Moduli per id completo 'disciplina/modulo'."""
    catalogo = {}
    for ddir in sorted(p for p in MODULI.iterdir() if p.is_dir()):
        for mdir in sorted(p for p in ddir.iterdir() if p.is_dir()):
            meta = yaml.safe_load((mdir / "modulo.yaml").read_text(encoding="utf-8"))
            meta["_dir"] = mdir
            meta["_id"] = f"{ddir.name}/{mdir.name}"
            meta["_varianti"] = {}
            for vfile in sorted((mdir / "varianti").glob("*.md")):
                vmeta, _ = leggi_variante(vfile)
                vmeta["_file"] = vfile
                meta["_varianti"][vfile.stem] = vmeta
            catalogo[meta["_id"]] = meta
    return catalogo


def commit_corrente() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


def pubblico(v: dict) -> dict:
    return {k: val for k, val in v.items() if not k.startswith("_")}


# ---------------------------------------------------------------- validazione

def valida_variante(vid: str, v: dict, testo: str, dir_modulo: Path | None, codici: dict, catalogo: dict) -> list[str]:
    errori = []
    discipline = {d["id"] for d in INDICE["discipline"]}
    if jsonschema:
        for e in jsonschema.Draft202012Validator(SCHEMA).iter_errors(pubblico(v)):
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
    if dir_modulo is not None:
        for nome in dichiarate:
            if not (dir_modulo / "immagini" / nome).exists():
                errori.append(f"{vid}: immagine dichiarata ma non trovata: immagini/{nome}")
    return errori


def valida(catalogo: dict, codici: dict, mappe: dict) -> list[str]:
    errori = []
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


# ---------------------------------------------------------------- manifest

def leggi_manifest(path: Path, catalogo: dict, mappe: dict) -> dict:
    man = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for campo in ("disciplina", "ordine", "classe", "curricolo", "parti"):
        if campo not in man:
            raise Errore(f"manca il campo '{campo}'")
    if man["curricolo"] not in mappe:
        raise Errore(f"curricolo sconosciuto '{man['curricolo']}'")
    for parte in man["parti"]:
        for voce in parte.get("moduli") or []:
            if "file" in voce:
                if not (path.parent / voce["file"]).exists():
                    raise Errore(f"file locale non trovato: {voce['file']}")
                continue
            mid, var = voce.get("modulo"), voce.get("variante", "base")
            if mid not in catalogo:
                raise Errore(f"modulo sconosciuto '{mid}' (usa la forma disciplina/modulo)")
            if var not in catalogo[mid]["_varianti"]:
                raise Errore(f"variante sconosciuta {mid}/{var} (disponibili: {', '.join(catalogo[mid]['_varianti'])})")
    return man


# ---------------------------------------------------------------- catalogo per il compositore web

def esporta_catalogo(catalogo: dict, mappe: dict) -> Path:
    out = {
        "generato": date.today().isoformat(),
        "commit": commit_corrente(),
        "ordini": INDICE["ordini"],
        "discipline": INDICE["discipline"],
        "curricoli": [{k: c[k] for k in ("id", "disciplina", "ordine", "classi", "riferimento", "codici")} for c in mappe.values()],
        "moduli": [],
    }
    for mid, m in sorted(catalogo.items(), key=lambda kv: (kv[0].split("/")[0], kv[1].get("ordine_suggerito", 99))):
        out["moduli"].append({
            "id": mid, "disciplina": m["disciplina"], "titolo": m["titolo"],
            "descrizione": m.get("descrizione", ""), "prerequisiti": m.get("prerequisiti", []),
            "varianti": [{k: val for k, val in pubblico(v).items() if k != "immagini"} for v in m["_varianti"].values()],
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


def genera_cms(catalogo: dict, mappe: dict, codici: dict) -> Path:
    base = yaml.safe_load((ROOT / "admin" / "config.base.yml").read_text(encoding="utf-8"))
    ordini = opzioni((o["id"], o["nome"]) for o in INDICE["ordini"])
    discipline = opzioni((d["id"], d["nome"]) for d in INDICE["discipline"])
    tutti_moduli = opzioni((mid, f"{mid} — {m['titolo']}") for mid, m in sorted(catalogo.items()))
    profili = opzioni([("base", "Base"), ("semplificato", "Semplificata (BES/DSA)"), ("approfondimento", "Approfondimento"),
                       ("locale", "Locale"), ("clil", "CLIL"), ("laboratorio", "Laboratorio")])
    licenze_img = opzioni([("propria-CC-BY-4.0", "Mia, rilasciata in CC BY 4.0"), ("CC0-1.0", "CC0"),
                           ("pubblico-dominio", "Pubblico dominio"), ("CC-BY-4.0", "CC BY 4.0"),
                           ("CC-BY-SA-4.0", "CC BY-SA 4.0 (resta CC BY-SA, indicata nei crediti)")])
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
        codici_d = opzioni((k, f"{k} — {v['testo'][:90]}") for k, (cid, v) in sorted(codici.items())
                           if mappe[cid]["disciplina"] == d["id"])
        collezioni.append({
            "name": d["id"], "label": d["nome"], "label_singular": f"variante di {d['nome'].lower()}",
            "folder": f"moduli/{d['id']}", "path": "{{modulo}}/varianti/{{variante}}",
            "slug": "{{variante}}", "extension": "md", "format": "frontmatter",
            "create": True,
            "media_folder": "../immagini", "public_folder": "../immagini",
            "summary": "{{modulo}} · {{variante}} — {{titolo}}",
            "sortable_fields": ["modulo", "variante", "titolo"],
            "view_groups": [{"label": "Modulo", "field": "modulo"}],
            "fields": [
                {"label": "Modulo", "name": "modulo", "widget": "select", "options": moduli_d,
                 "hint": "Un nuovo modulo lo creano i curatori: chiedilo con una segnalazione."},
                {"label": "Nome della variante", "name": "variante", "widget": "string",
                 "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini (es. locale-vicenza)"]},
                {"label": "Titolo", "name": "titolo", "widget": "string"},
                {"label": "Descrizione breve", "name": "descrizione", "widget": "string", "required": False},
                {"label": "Discipline", "name": "discipline", "widget": "select", "multiple": True, "options": discipline,
                 "default": [d["id"]], "hint": f"La prima deve essere {d['nome']}; aggiungine altre se il modulo è interdisciplinare."},
                {"label": "Ordine di scuola", "name": "ordine", "widget": "select", "options": ordini},
                {"label": "Classi", "name": "classe", "widget": "select", "multiple": True,
                 "options": [{"label": f"{i}ª", "value": i} for i in range(1, 6)]},
                {"label": "Lingua", "name": "lingua", "widget": "select", "default": "it",
                 "options": opzioni([("it", "Italiano"), ("en", "Inglese"), ("fr", "Francese"), ("de", "Tedesco"), ("es", "Spagnolo")])},
                {"label": "Durata (ore)", "name": "durata_ore", "widget": "number", "value_type": "float", "min": 0.5},
                {"label": "Profilo", "name": "profilo", "widget": "select", "options": profili},
                {"label": "Luogo (solo varianti locali)", "name": "luogo", "widget": "string", "required": False},
                {"label": "Autori", "name": "autori", "widget": "list", "field": {"label": "Autore", "name": "autore", "widget": "string"}},
                {"label": "Licenza del testo", "name": "licenza", "widget": "select", "default": "CC-BY-4.0",
                 "options": opzioni([("CC-BY-4.0", "CC BY 4.0")]),
                 "hint": "Tutti i testi di Edizioni Libere sono in CC BY 4.0: non inserire brani di testi non liberi."},
                {"label": "Codici delle Indicazioni nazionali", "name": "codici", "widget": "select", "multiple": True,
                 "options": codici_d, "hint": "Traguardi (T), obiettivi per nucleo e conoscenze (K) che la variante sviluppa."},
                {"label": "Prerequisiti", "name": "prerequisiti", "widget": "select", "multiple": True, "required": False, "options": tutti_moduli},
                {"label": "Deriva da (disciplina/modulo/variante)", "name": "deriva_da", "widget": "string", "required": False},
                {"label": "Immagini e crediti", "name": "immagini", "widget": "list", "required": False,
                 "hint": f"Ogni immagine usata nel testo va caricata qui con i crediti. Massimo {MAX_IMG_KB} KB; formati SVG, WebP, PNG, JPG.",
                 "summary": "{{fields.file}}",
                 "fields": [
                     {"label": "File", "name": "file", "widget": "image"},
                     {"label": "Testo alternativo (per chi non vede l'immagine)", "name": "alt", "widget": "string"},
                     {"label": "Autore", "name": "autore", "widget": "string"},
                     {"label": "Licenza", "name": "licenza", "widget": "select", "options": licenze_img},
                     {"label": "Fonte (link o descrizione)", "name": "fonte", "widget": "string"},
                 ]},
                {"label": "Fonti", "name": "fonti", "widget": "list", "required": False, "summary": "{{fields.id}} — {{fields.titolo}}",
                 "hint": "Ogni dato o affermazione non ovvia va richiamato nel testo con [^identificativo]. Le note vengono scritte come su Wikipedia.",
                 "fields": campi_fonte},
                {"label": "Testo", "name": "body", "widget": "markdown"},
            ],
        })
    collezioni.append({
        "name": "libri", "label": "Libri delle classi", "label_singular": "libro",
        "folder": "manifest", "extension": "yaml", "format": "yaml", "create": True,
        "slug": "{{fields.id}}", "identifier_field": "id",
        "summary": "{{libro.titolo}} — {{libro.classe}} {{libro.anno_scolastico}}",
        "fields": [
            {"label": "Identificativo (scuola-anno-classe-disciplina)", "name": "id", "widget": "string",
             "pattern": ["^[a-z0-9-]+$", "Solo minuscole, numeri e trattini"]},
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
                    {"label": "Titolo del capitolo (se diverso)", "name": "titolo", "widget": "string", "required": False},
                    {"label": "Nota del docente", "name": "nota_docente", "widget": "text", "required": False},
                ]},
            ]},
        ],
    })
    config = {**base, "collections": collezioni}
    dest = ROOT / "admin" / "config.yml"
    intestazione = "# GENERATO da tools/componi.py cms — non modificare a mano: modifica admin/config.base.yml\n"
    dest.write_text(intestazione + yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=200), encoding="utf-8")
    return dest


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
              "include-in-header": {"text": "#set par(leading: 1.15em, justify: false, spacing: 1.8em)\n#set text(tracking: 0.02em)"}}


def prima_frase(par: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", " ".join(par.split()))
    return m.group(1) if m else " ".join(par.split())


def scaletta(testo: str, titolo: str, meta: dict) -> str:
    """Trasforma un capitolo in slide: titoli, elenchi, tabelle, immagini e riquadri restano;
    i paragrafi si riducono alla prima frase; le note diventano una slide finale 'Fonti'."""
    testo = NOTA_DEF.sub("", testo)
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
        elif re.match(r"^(\s*[-*] |\s*\d+\. |\||!\[|>)", primo):
            slide.append("\n".join(b) + "\n")
        else:
            slide.append(prima_frase(" ".join(b)) + "\n")
        conta += 1
    fonti = meta.get("fonti", [])
    if fonti:
        slide.append("\n## Fonti\n\n" + "\n".join(f"- {formatta_fonte(f)}" for f in fonti) + "\n")
    autori = ", ".join(meta.get("autori", []))
    slide.append(f"\n## Licenza\n\nTesto di {autori}, licenza CC BY 4.0. Da *Edizioni Libere*.\n")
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


def esporta_singoli(out: Path, capitoli: list[dict], info: dict) -> None:
    """PDF standard e ad alta leggibilità, slide web e PowerPoint per ogni capitolo, PDF alta leggibilità del libro."""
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

    tutto = []
    for c in capitoli:
        base, titolo, corpo, coda = c["base"], c["titolo"], c["corpo"], c["coda"]
        (singoli / f"{base}.qmd").write_text(fm(titolo, {"typst": TYPST_STANDARD}) + corpo + coda, encoding="utf-8")
        (singoli / f"{base}-alta-leggibilita.qmd").write_text(fm(titolo, {"typst": TYPST_ALTA}) + corpo + coda, encoding="utf-8")
        slide = scaletta(c["testo_slide"], titolo, c["meta"])
        slide = re.sub(r"(immagini/[^)\s]+)\.svg", r"\1.png", slide) if any((singoli / "immagini").rglob("*.png")) else slide
        slide = slide.replace("---\n\n", "---\n\n", 1)
        testa, resto = slide.split("---\n", 2)[1], slide.split("---\n", 2)[2]
        meta_slide = yaml.safe_load(testa)
        meta_slide.update({"lang": "it", "format": {
            "revealjs": {"embed-resources": True, "theme": "simple", "slide-number": True, "scrollable": True,
                         "css": ["stile/font.css", "stile/slide.css"], "output-file": f"{base}-slide.html"},
            "pptx": {"output-file": f"{base}.pptx"}}})
        (singoli / f"{base}-slide.qmd").write_text("---\n" + yaml.safe_dump(meta_slide, allow_unicode=True, sort_keys=False) + "---\n" + resto, encoding="utf-8")
        for f in (f"{base}.qmd", f"{base}-alta-leggibilita.qmd", f"{base}-slide.qmd"):
            quarto_render(singoli, f)
        for f in (f"{base}.pdf", f"{base}-alta-leggibilita.pdf", f"{base}-slide.html", f"{base}.pptx"):
            if (singoli / f).exists():
                shutil.copy2(singoli / f, scarica / f)
        tutto.append(f"# {titolo}\n\n" + re.sub(r"^## ", "### ", re.sub(r"^# ", "## ", corpo, flags=re.M), flags=re.M))
    # libro intero ad alta leggibilità
    (singoli / "libro-alta-leggibilita.qmd").write_text(
        fm(info.get("titolo", "Libro"), {"typst": {**TYPST_ALTA, "toc": True}}) + "\n\n".join(tutto), encoding="utf-8")
    if quarto_render(singoli, "libro-alta-leggibilita.qmd"):
        shutil.copy2(singoli / "libro-alta-leggibilita.pdf", scarica / "libro-alta-leggibilita.pdf")
    # PDF ed EPUB del libro prodotti da Quarto
    for est in ("pdf", "epub"):
        for f in (out / "_libro").glob(f"*.{est}"):
            shutil.copy2(f, scarica / f"libro.{est}")


def barra_scarica(base: str) -> str:
    return ("::: {.content-visible when-format=\"html\"}\n::: {.el-scarica}\n"
            f"[PDF del capitolo](../scarica/{base}.pdf) "
            f"[PDF alta leggibilità](../scarica/{base}-alta-leggibilita.pdf) "
            f"[Slide](../scarica/{base}-slide.html) "
            f"[PowerPoint](../scarica/{base}.pptx)\n:::\n:::\n\n")


def componi_libro(manifest_path: Path, catalogo: dict, mappe: dict, rendi: bool) -> Path:
    man = leggi_manifest(manifest_path, catalogo, mappe)
    curr = mappe[man["curricolo"]]
    nome = re.sub(r"[^a-z0-9]+", "-", (man.get("id") or manifest_path.stem).lower()).strip("-")
    out = ROOT / "build" / nome
    if out.exists():
        shutil.rmtree(out)
    (out / "capitoli").mkdir(parents=True)
    shutil.copytree(ROOT / "stile", out / "stile")

    capitoli_quarto, provenienze, crediti_img, coperti, inclusi, avvisi, n = [], [], [], set(), set(), [], 0
    capitoli = []
    for parte in man["parti"]:
        voci = []
        for voce in parte.get("moduli") or []:
            meta, testo, prov, dir_img, mid = risolvi_voce(voce, catalogo, manifest_path.parent)
            n += 1
            for pre in catalogo.get(mid, {}).get("prerequisiti", []):
                if pre not in inclusi:
                    avvisi.append(f"'{mid}' presuppone '{pre}', che non lo precede nel libro")
            inclusi.add(mid)
            coperti.update(meta.get("codici", []))
            altre = [d for d in meta.get("discipline", []) if d != man["disciplina"]]
            if mid.split("/")[0] not in ("locale", man["disciplina"]) or altre:
                avvisi.append(f"'{meta['titolo']}' è interdisciplinare ({', '.join(meta.get('discipline', []))})")
            # immagini: copia nella cartella del libro e riscrive i percorsi
            sotto = mid.replace("/", "-")
            if dir_img.exists() and IMG_REF.search(testo):
                dest = out / "capitoli" / "immagini" / sotto
                dest.mkdir(parents=True, exist_ok=True)
                for nome_img in set(IMG_REF.findall(testo)):
                    shutil.copy2(dir_img / nome_img, dest / nome_img)
                testo = testo.replace("../immagini/", f"immagini/{sotto}/")
            titolo = voce.get("titolo") or meta["titolo"]
            crediti_cap = [(titolo, Path(i["file"]).name, i["autore"], i["licenza"], i["fonte"]) for i in meta.get("immagini", [])]
            crediti_img += crediti_cap
            base = f"{n:02d}-{sotto}"
            fname = f"capitoli/{base}.qmd"
            nota = (f"::: {{.callout-note title=\"Nota del docente\"}}\n{voce['nota_docente']}\n:::\n\n"
                    if voce.get("nota_docente") else "")
            corpo = nota + aggiungi_note(testo.strip(), meta)
            (out / fname).write_text(f"---\ntitle: {json.dumps(titolo, ensure_ascii=False)}\n---\n\n"
                                     + barra_scarica(base) + corpo, encoding="utf-8")
            autori = ", ".join(meta.get("autori", []))
            coda = f"\n\n---\n\n*Testo di {autori}, licenza CC BY 4.0. Da Edizioni Libere ({prov}).*"
            if crediti_cap:
                coda += "\n\n*Immagini:* " + "; ".join(f"{f} — {a}, {l}, {s}" for _, f, a, l, s in crediti_cap) + "."
            capitoli.append({"base": base, "titolo": titolo, "corpo": corpo, "coda": coda + "\n",
                             "testo_slide": testo, "meta": meta})
            voci.append(fname)
            provenienze.append((titolo, prov, autori, meta.get("licenza", "")))
        capitoli_quarto.append({"part": parte["titolo"], "chapters": voci})

    info = man.get("libro", {})
    commit = commit_corrente()
    idx = [f"# {info.get('titolo', 'Libro')} {{.unnumbered}}\n"]
    for chiave, etichetta in (("classe", "Classe"), ("scuola", "Scuola"), ("anno_scolastico", "Anno scolastico"), ("docente", "Composto da")):
        if info.get(chiave):
            idx.append(f"**{etichetta}:** {info[chiave]}  ")
    if info.get("presentazione"):
        idx.append("\n" + info["presentazione"].strip() + "\n")
    idx.append("\n::: {.content-visible when-format=\"html\"}\n::: {.el-scarica}\n"
               "[PDF del libro](scarica/libro.pdf) [PDF alta leggibilità](scarica/libro-alta-leggibilita.pdf) "
               "[EPUB](scarica/libro.epub)\n:::\n:::\n")
    idx.append("\nOgni capitolo si scarica anche da solo, in PDF, PDF ad alta leggibilità, slide web e PowerPoint. "
               "Il pulsante **Aa Lettura** in basso a destra cambia carattere, dimensione, spaziatura e contrasto, "
               "e legge il testo ad alta voce.\n")
    (out / "index.qmd").write_text("\n".join(idx) + "\n", encoding="utf-8")

    traguardi = {k: v for k, v in curr["codici"].items() if v["tipo"] == "traguardo"}
    col = ["# Fonti e licenze {.unnumbered}\n",
           f"Libro composto il {date.today().strftime('%d/%m/%Y')} con *Edizioni Libere*"
           + (f", versione del catalogo `{commit}`" if commit else "") + ". "
           "Tutti i testi sono rilasciati con licenza [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.it).\n",
           "## Testi\n", "| Capitolo | Provenienza | Autori | Licenza |", "|---|---|---|---|"]
    col += [f"| {t} | {p} | {a} | {l} |" for t, p, a, l in provenienze]
    if crediti_img:
        col += ["\n## Immagini\n", "| Capitolo | File | Autore | Licenza | Fonte |", "|---|---|---|---|---|"]
        col += [f"| {t} | {f} | {a} | {l} | {s} |" for t, f, a, l, s in crediti_img]
    col.append(f"\n## Copertura dei traguardi ({curr['riferimento']['norma']})\n")
    col.append("Codici e sintesi del progetto, non testo ufficiale.\n")
    col += [f"- {'✅' if k in coperti else '⬜'} **{k}** — {v['testo']}" for k, v in traguardi.items()]
    (out / "fonti-e-licenze.qmd").write_text("\n".join(col) + "\n", encoding="utf-8")

    formati_base = {
        "html": {"theme": "cosmo", "toc": True, "css": ["stile/font.css", "stile/lettura.css"],
                 "include-after-body": ["stile/lettura.html"]},
        "epub": {},
        "pdf": None,  # reso con Typst: niente LaTeX da installare
    }
    formati = {}
    for f in (man.get("formati") or ["html", "pdf", "epub"]):
        if f == "pdf":
            formati["typst"] = {**TYPST_STANDARD, "toc": True}
        else:
            formati[f] = formati_base[f]
    libro = {"title": info.get("titolo", "Libro"), "subtitle": info.get("sottotitolo"), "author": info.get("docente"),
             "chapters": ["index.qmd", *capitoli_quarto], "appendices": ["fonti-e-licenze.qmd"]}
    quarto = {"project": {"type": "book", "output-dir": "_libro", "resources": ["stile/font/**"]},
              "book": {k: v for k, v in libro.items() if v},
              "lang": "it",
              "format": formati}
    (out / "_quarto.yml").write_text(yaml.safe_dump(quarto, allow_unicode=True, sort_keys=False), encoding="utf-8")

    mancanti = sorted(set(traguardi) - coperti)
    print(f"Libro '{info.get('titolo', nome)}': {n} capitoli in {len(capitoli_quarto)} parti → build/{nome}")
    print(f"  Traguardi coperti: {', '.join(sorted(set(traguardi) & coperti)) or 'nessuno'}"
          + (f" | non coperti: {', '.join(mancanti)}" if mancanti else ""))
    for a in avvisi:
        print(f"  ⚠ {a}")
    if rendi:
        if not shutil.which("quarto"):
            print("  (Quarto non installato: progetto generato ma non reso.)")
            return out
        if quarto_render(out):
            esporta_singoli(out, capitoli, info)
            print(f"  Scaricabili: {', '.join(sorted(p.name for p in (out / '_libro' / 'scarica').iterdir()))}")
    return out


# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("valida")
    sub.add_parser("catalogo")
    sub.add_parser("cms")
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
    elif args.cmd == "cms":
        print(f"Configurazione del CMS scritta in {genera_cms(catalogo, mappe, codici).relative_to(ROOT)}")
    elif args.cmd == "libro":
        for m in args.manifest:
            componi_libro(m, catalogo, mappe, rendi=not args.no_render)
    return 0


if __name__ == "__main__":
    sys.exit(main())
