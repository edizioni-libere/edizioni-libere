#!/usr/bin/env python3
"""Compositore del Libro aperto di geografia.

Comandi:
  python tools/componi.py valida                 valida tutti i moduli e le varianti
  python tools/componi.py catalogo               genera compositore/catalogo.json
  python tools/componi.py libro MANIFEST.yaml    genera un progetto Quarto in build/<nome>/
                                                 (e lo rende in HTML/PDF/EPUB se Quarto è installato)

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
CURRICOLO = yaml.safe_load((ROOT / "curricolo" / "indicazioni-2025.yaml").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "modulo.schema.json").read_text(encoding="utf-8"))
FM = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.S)


class Errore(Exception):
    pass


# ---------------------------------------------------------------- lettura

def leggi_variante(path: Path) -> tuple[dict, str]:
    m = FM.match(path.read_text(encoding="utf-8"))
    if not m:
        raise Errore(f"{path}: manca il blocco di metadati YAML iniziale")
    return yaml.safe_load(m.group(1)), m.group(2)


def carica_catalogo() -> dict:
    catalogo = {}
    for mdir in sorted(p for p in MODULI.iterdir() if p.is_dir()):
        meta = yaml.safe_load((mdir / "modulo.yaml").read_text(encoding="utf-8"))
        meta["_varianti"] = {}
        for vfile in sorted((mdir / "varianti").glob("*.md")):
            vmeta, _ = leggi_variante(vfile)
            vmeta["_file"] = vfile
            meta["_varianti"][vfile.stem] = vmeta
        catalogo[meta["id"]] = meta
    return catalogo


def commit_corrente() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None


# ---------------------------------------------------------------- validazione

def valida(catalogo: dict) -> list[str]:
    errori = []
    codici_t = set(CURRICOLO["traguardi"])
    codici_k = set(CURRICOLO["conoscenze"])
    for mid, m in catalogo.items():
        dichiarate = set(m.get("varianti", []))
        trovate = set(m["_varianti"])
        if dichiarate != trovate:
            errori.append(f"{mid}: varianti in modulo.yaml {sorted(dichiarate)} ≠ file trovati {sorted(trovate)}")
        for p in m.get("prerequisiti", []):
            if p not in catalogo:
                errori.append(f"{mid}: prerequisito sconosciuto '{p}'")
        for vid, v in m["_varianti"].items():
            dati = {k: val for k, val in v.items() if not k.startswith("_")}
            if jsonschema:
                for e in jsonschema.Draft202012Validator(SCHEMA).iter_errors(dati):
                    errori.append(f"{mid}/{vid}: {e.message}")
            if v.get("modulo") != mid or v.get("variante") != vid:
                errori.append(f"{mid}/{vid}: 'modulo'/'variante' nei metadati non corrispondono al percorso")
            for t in v.get("traguardi", []):
                if t not in codici_t:
                    errori.append(f"{mid}/{vid}: traguardo sconosciuto {t}")
            for k in v.get("conoscenze", []):
                if k not in codici_k:
                    errori.append(f"{mid}/{vid}: conoscenza sconosciuta {k}")
            d = v.get("deriva_da")
            if d:
                dm, _, dv = d.partition("/")
                if dm not in catalogo or dv not in catalogo[dm]["_varianti"]:
                    errori.append(f"{mid}/{vid}: deriva_da punta a una variante inesistente ({d})")
    return errori


# ---------------------------------------------------------------- catalogo per il compositore web

def esporta_catalogo(catalogo: dict) -> Path:
    out = {
        "generato": date.today().isoformat(),
        "commit": commit_corrente(),
        "curricolo": {k: CURRICOLO[k] for k in ("riferimento", "traguardi", "obiettivi", "conoscenze")},
        "moduli": [],
    }
    for mid, m in sorted(catalogo.items(), key=lambda kv: kv[1].get("ordine_suggerito", 99)):
        out["moduli"].append({
            "id": mid, "titolo": m["titolo"], "nucleo": m.get("nucleo"),
            "descrizione": m.get("descrizione", ""), "prerequisiti": m.get("prerequisiti", []),
            "varianti": [{k: val for k, val in v.items() if not k.startswith("_")}
                         for v in m["_varianti"].values()],
        })
    dest = ROOT / "compositore" / "catalogo.json"
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    # incorpora il catalogo anche nella pagina, così funziona aprendola come file singolo
    pagina = ROOT / "compositore" / "index.html"
    html = pagina.read_text(encoding="utf-8")
    dati = json.dumps(out, ensure_ascii=False).replace("</", "<\\/")
    blocco = ('<!-- CATALOGO:INIZIO -->\n<script type="application/json" id="catalogo-dati">'
              + dati + '</script>\n<!-- CATALOGO:FINE -->')
    html = re.sub(r"<!-- CATALOGO:INIZIO -->.*?<!-- CATALOGO:FINE -->", lambda _: blocco, html, flags=re.S)
    pagina.write_text(html, encoding="utf-8")
    return dest


# ---------------------------------------------------------------- composizione del libro

def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def risolvi_voce(voce: dict, catalogo: dict, base_manifest: Path) -> tuple[dict, str, str]:
    """Restituisce (metadati, testo, provenienza) per una voce del manifest."""
    if "file" in voce:  # variante scritta dal docente, fuori dal catalogo
        path = (base_manifest / voce["file"]).resolve()
        if not path.exists():
            raise Errore(f"file locale non trovato: {voce['file']}")
        meta, testo = leggi_variante(path)
        return meta, testo, f"variante locale del docente ({voce['file']})"
    mid, vid = voce.get("modulo"), voce.get("variante", "base")
    if mid not in catalogo:
        raise Errore(f"modulo sconosciuto: {mid}")
    if vid not in catalogo[mid]["_varianti"]:
        raise Errore(f"variante sconosciuta: {mid}/{vid} (disponibili: {', '.join(catalogo[mid]['_varianti'])})")
    meta, testo = leggi_variante(catalogo[mid]["_varianti"][vid]["_file"])
    return meta, testo, f"catalogo: {mid}/{vid}"


def componi_libro(manifest_path: Path, catalogo: dict, rendi: bool) -> Path:
    man = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    nome = slug(man.get("id") or manifest_path.stem)
    out = ROOT / "build" / nome
    if out.exists():
        shutil.rmtree(out)
    (out / "capitoli").mkdir(parents=True)

    capitoli_quarto, provenienze, coperti_t, coperti_k = [], [], set(), set()
    inclusi, avvisi, n = set(), [], 0

    for parte in man["parti"]:
        voci_quarto = []
        for voce in parte["moduli"]:
            meta, testo, prov = risolvi_voce(voce, catalogo, manifest_path.parent)
            n += 1
            mid = meta.get("modulo", f"locale-{n}")
            for pre in catalogo.get(mid, {}).get("prerequisiti", []):
                if pre not in inclusi:
                    avvisi.append(f"'{mid}' ha come prerequisito '{pre}', che non lo precede nel libro")
            inclusi.add(mid)
            coperti_t.update(meta.get("traguardi", []))
            coperti_k.update(meta.get("conoscenze", []))
            titolo = voce.get("titolo") or meta["titolo"]
            fname = f"capitoli/{n:02d}-{mid}.qmd"
            nota = voce.get("nota_docente")
            corpo = f"---\ntitle: \"{titolo}\"\n---\n\n"
            if nota:
                corpo += f"::: {{.callout-note title=\"Nota del docente\"}}\n{nota}\n:::\n\n"
            corpo += testo.strip() + "\n"
            (out / fname).write_text(corpo, encoding="utf-8")
            voci_quarto.append(fname)
            provenienze.append((titolo, prov, ", ".join(meta.get("autori", [])), meta.get("licenza", "")))
        capitoli_quarto.append({"part": parte["titolo"], "chapters": voci_quarto})

    # pagina iniziale e colophon con attribuzioni (obbligatorie per CC BY-SA)
    info = man.get("libro", {})
    commit = commit_corrente()
    idx = [f"# {info.get('titolo', 'Geografia')} {{.unnumbered}}\n"]
    for chiave, etichetta in (("classe", "Classe"), ("scuola", "Scuola"), ("anno_scolastico", "Anno scolastico"), ("docente", "Composto da")):
        if info.get(chiave):
            idx.append(f"**{etichetta}:** {info[chiave]}  ")
    if info.get("presentazione"):
        idx.append("\n" + info["presentazione"].strip() + "\n")
    (out / "index.qmd").write_text("\n".join(idx) + "\n", encoding="utf-8")

    col = ["# Fonti e licenze {.unnumbered}\n",
           f"Libro composto il {date.today().strftime('%d/%m/%Y')} dal *Libro aperto di geografia*"
           + (f", versione del catalogo `{commit}`" if commit else "") + ".\n",
           "| Capitolo | Provenienza | Autori | Licenza |", "|---|---|---|---|"]
    col += [f"| {t} | {p} | {a} | {l} |" for t, p, a, l in provenienze]
    col.append("\n## Copertura delle Indicazioni nazionali\n")
    col.append(f"Riferimento: {CURRICOLO['riferimento']['norma']}. Codici e sintesi del progetto, non testo ufficiale.\n")
    for codice, testo in CURRICOLO["traguardi"].items():
        segno = "✅" if codice in coperti_t else "⬜"
        col.append(f"- {segno} **{codice}** — {testo}")
    (out / "fonti-e-licenze.qmd").write_text("\n".join(col) + "\n", encoding="utf-8")

    quarto = {
        "project": {"type": "book", "output-dir": "_libro"},
        "book": {
            "title": info.get("titolo", "Geografia"),
            "subtitle": info.get("sottotitolo"),
            "author": info.get("docente"),
            "language": "it",
            "chapters": ["index.qmd", *capitoli_quarto],
            "appendices": ["fonti-e-licenze.qmd"],
        },
        "lang": "it",
        "format": {"html": {"theme": "cosmo", "toc": True}, "epub": {}, "pdf": {"documentclass": "scrbook"}},
    }
    quarto["book"] = {k: v for k, v in quarto["book"].items() if v}
    formati = man.get("formati")
    if formati:
        quarto["format"] = {f: quarto["format"].get(f, {}) for f in formati}
    (out / "_quarto.yml").write_text(yaml.safe_dump(quarto, allow_unicode=True, sort_keys=False), encoding="utf-8")

    # rapporto per il docente
    mancanti_t = sorted(set(CURRICOLO["traguardi"]) - coperti_t)
    print(f"Libro '{info.get('titolo', nome)}': {n} capitoli in {len(capitoli_quarto)} parti → {out.relative_to(ROOT)}")
    print(f"  Traguardi coperti: {', '.join(sorted(coperti_t)) or 'nessuno'}"
          + (f" | non coperti: {', '.join(mancanti_t)}" if mancanti_t else ""))
    print(f"  Conoscenze coperte: {', '.join(sorted(coperti_k)) or 'nessuna'}")
    for a in avvisi:
        print(f"  ⚠ {a}")

    if rendi:
        if shutil.which("quarto"):
            subprocess.run(["quarto", "render"], cwd=out, check=True)
        else:
            print("  (Quarto non installato: progetto generato ma non reso. Installa Quarto ed esegui 'quarto render' nella cartella.)")
    return out


# ---------------------------------------------------------------- CLI

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("valida")
    sub.add_parser("catalogo")
    pl = sub.add_parser("libro")
    pl.add_argument("manifest", type=Path, nargs="+")
    pl.add_argument("--no-render", action="store_true")
    args = ap.parse_args()

    catalogo = carica_catalogo()
    errori = valida(catalogo)
    if errori:
        print("Errori di validazione:")
        for e in errori:
            print("  ✗", e)
        return 1

    if args.cmd == "valida":
        nv = sum(len(m["_varianti"]) for m in catalogo.values())
        print(f"OK: {len(catalogo)} moduli, {nv} varianti valide.")
    elif args.cmd == "catalogo":
        print(f"Catalogo scritto in {esporta_catalogo(catalogo).relative_to(ROOT)}")
    elif args.cmd == "libro":
        try:
            for m in args.manifest:
                componi_libro(m, catalogo, rendi=not args.no_render)
        except Errore as e:
            print("✗", e)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
