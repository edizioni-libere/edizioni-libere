#!/usr/bin/env python3
"""Narrativa di Edizioni Libere: romanzi e racconti scritti a più mani.

Struttura di un'opera:

    narrativa/<opera>/opera.yaml               titolo, descrizione, curatori, stato, edizioni
    narrativa/<opera>/capitoli/NN--<versione>.md
                                               un capitolo in una sua stesura (più stesure per lo stesso numero)
    narrativa/<opera>/immagini/                illustrazioni (facoltative)

Un'edizione sceglie una stesura per ogni capitolo; l'edizione «principale» usa le stesure marcate
`principale: true` o, se manca, la prima scritta. Le edizioni si possono fissare a un commit
(`versione: <sha>`), come i libri delle classi.

Comandi:
    python tools/narrativa.py valida
    python tools/narrativa.py componi [--no-render]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import componi as C  # noqa: E402
import connettori  # noqa: E402

ROOT = C.ROOT
NARRATIVA = ROOT / "narrativa"
NOME_CAP = re.compile(r"^(\d{2})--([a-z0-9-]+)\.md$")
OBBLIGATORI_OPERA = ("titolo", "descrizione", "curatori", "stato")
OBBLIGATORI_CAP = ("capitolo", "versione", "titolo", "autori")
STATI = {"in-scrittura": "In scrittura", "completa": "Completa", "sospesa": "Sospesa"}


class Errore(Exception):
    pass


def carica_opere(base: Path = NARRATIVA) -> dict:
    opere = {}
    if not base.exists():
        return opere
    for d in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))):
        if not (d / "opera.yaml").exists():
            continue
        o = yaml.safe_load((d / "opera.yaml").read_text(encoding="utf-8")) or {}
        o["_id"], o["_dir"], o["_capitoli"] = d.name, d, {}
        for f in sorted((d / "capitoli").glob("*.md")) if (d / "capitoli").exists() else []:
            meta, testo = C.leggi_variante(f)
            meta["_file"], meta["_testo"] = f, testo
            o["_capitoli"].setdefault(str(meta.get("capitolo", "")).zfill(2), {})[str(meta.get("versione", f.stem))] = meta
        opere[d.name] = o
    return opere


def valida(opere: dict) -> list[str]:
    errori = []
    for oid, o in opere.items():
        if not re.fullmatch(r"[a-z0-9-]+", oid):
            errori.append(f"narrativa/{oid}: il nome della cartella usa solo minuscole, numeri e trattini")
        for k in OBBLIGATORI_OPERA:
            if not o.get(k):
                errori.append(f"narrativa/{oid}/opera.yaml: manca '{k}'")
        if o.get("stato") and o["stato"] not in STATI:
            errori.append(f"narrativa/{oid}/opera.yaml: stato '{o['stato']}' non valido ({', '.join(STATI)})")
        for num, stesure in o["_capitoli"].items():
            principali = [v for v, m in stesure.items() if m.get("principale")]
            if len(principali) > 1:
                errori.append(f"narrativa/{oid}: il capitolo {num} ha più stesure principali ({', '.join(principali)})")
            for vid, m in stesure.items():
                nome = m["_file"].relative_to(ROOT)
                for k in OBBLIGATORI_CAP:
                    if not m.get(k):
                        errori.append(f"{nome}: manca '{k}'")
                atteso = f"{str(m.get('capitolo', '')).zfill(2)}--{m.get('versione', '')}.md"
                if m["_file"].name != atteso:
                    errori.append(f"{nome}: il nome del file deve essere {atteso}")
                if m.get("licenza", "CC-BY-SA-4.0") != "CC-BY-SA-4.0":
                    errori.append(f"{nome}: i testi di Edizioni Libere sono in CC BY-SA 4.0")
        for ed in o.get("edizioni") or []:
            for num, vid in (ed.get("capitoli") or {}).items():
                if vid not in o["_capitoli"].get(str(num).zfill(2), {}):
                    errori.append(f"narrativa/{oid}: l'edizione '{ed.get('id')}' chiede la stesura '{vid}' del capitolo {num}, che non esiste")
    return errori


def scelta(o: dict, ed: dict) -> list[tuple[str, dict]]:
    """[(numero, stesura)] per un'edizione, in ordine di capitolo."""
    fissate = {str(k).zfill(2): v for k, v in (ed.get("capitoli") or {}).items()}
    out = []
    for num in sorted(o["_capitoli"]):
        stesure = o["_capitoli"][num]
        if num in fissate:
            vid = fissate[num]
        else:
            princ = [v for v, m in stesure.items() if m.get("principale")]
            vid = princ[0] if princ else min(stesure, key=lambda v: C.date_git([stesure[v]["_file"]])[0])
        out.append((num, stesure[vid]))
    return out


def edizioni(o: dict) -> list[dict]:
    eds = [dict(e) for e in (o.get("edizioni") or [])]
    if not any(e.get("id") == "principale" for e in eds):
        eds.insert(0, {"id": "principale", "titolo": "Edizione principale"})
    return eds


def nome_build(oid: str, eid: str) -> str:
    return f"narrativa-{oid}" + ("" if eid == "principale" else f"-{eid}")


def url_edizione(oid: str, eid: str) -> str:
    return f"https://edizionilibere.eu/narrativa/{oid}/" + ("" if eid == "principale" else f"{eid}/")


def impronta(oid: str, ed: dict) -> str:
    """Cambia quando cambia il testo dell'edizione: serve a capire quando depositare una nuova versione."""
    rif = ed.get("versione") or "HEAD"
    try:
        albero = subprocess.run(["git", "rev-parse", f"{rif}:narrativa/{oid}"], cwd=ROOT,
                                capture_output=True, text=True, check=True).stdout.strip()
    except subprocess.CalledProcessError:
        albero = "non-registrato"
    return f"{albero}:{json.dumps(ed.get('capitoli') or {}, sort_keys=True)}"


def doi_prenotato(nome: str) -> str | None:
    f = ROOT / "build" / "zenodo" / f"{nome}.json"
    return json.loads(f.read_text())["doi"] if f.exists() else None


def componi_edizione(o: dict, ed: dict, rendi: bool) -> Path:
    oid, eid = o["_id"], ed["id"]
    if ed.get("versione"):  # edizione fissata a un commit: si rilegge l'opera com'era allora
        dest = ROOT / "build" / "_versioni" / ed["versione"]
        if not (dest / "narrativa" / oid).exists():
            arch = subprocess.run(["git", "archive", ed["versione"], f"narrativa/{oid}"], cwd=ROOT, capture_output=True)
            if arch.returncode:
                raise Errore(f"narrativa/{oid}: versione '{ed['versione']}' non trovata nella storia del repository")
            dest.mkdir(parents=True, exist_ok=True)
            subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.stdout, check=True)
        C.FISSATI[dest] = ed["versione"]
        o = {**carica_opere(dest / "narrativa")[oid], "edizioni": o.get("edizioni")}
    nome = nome_build(oid, eid)
    out = ROOT / "build" / nome
    if out.exists():
        shutil.rmtree(out)
    (out / "capitoli").mkdir(parents=True)
    shutil.copytree(ROOT / "stile", out / "stile")
    if (o["_dir"] / "immagini").exists():
        shutil.copytree(o["_dir"] / "immagini", out / "capitoli" / "immagini")

    capitoli, righe_crediti, autori, ultime = [], [], [], []
    for num, m in scelta(o, ed):
        prima, ultima = C.date_git([m["_file"]])
        ultime.append(ultima)
        chi = ", ".join(m["autori"])
        autori += [a for a in m["autori"] if a not in autori]
        testo = m["_testo"].strip().replace("../immagini/", "immagini/")
        altre = len(o["_capitoli"][num]) - 1
        pagina = f"https://edizionilibere.eu/narrativa/{oid}/stesure/#c{num}"
        nota = (f"\n\n[Questo capitolo ha altre {altre} stesure: [leggile]({pagina}).]{{.el-date}}"
                if altre > 1 else f"\n\n[Questo capitolo ha un'altra stesura: [leggila]({pagina}).]{{.el-date}}" if altre else "")
        f = f"capitoli/{num}.qmd"
        (out / f).write_text(f"---\ntitle: {json.dumps(m['titolo'], ensure_ascii=False)}\n---\n\n"
                             f"[di {chi}. {C.riga_date(prima, ultima)}]{{.el-date}}\n\n{testo}{nota}\n", encoding="utf-8")
        capitoli.append(f)
        righe_crediti.append(f"| {int(num)}. {m['titolo']} | {chi} | {m['versione']} | {C.data_estesa(ultima)} |")

    colore = connettori.colore_libro(nome, o.get("colore"))
    url = url_edizione(oid, eid)
    doi = doi_prenotato(nome)
    ultima_opera = max(ultime) if ultime else None
    (out / "stile" / "colore.html").write_text(f"<style>:root {{ --el-colore: {colore}; }}</style>\n", encoding="utf-8")
    try:
        import qrcode
        import qrcode.image.svg
        qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=1).save(str(out / "stile" / "qr-libro.svg"))
        qr = "![](stile/qr-libro.svg){fig-alt=\"Codice QR che apre questa edizione\" width=\"110px\"}\n\n"
    except ImportError:
        qr = ""
    idx = [f"# {o['titolo']} {{.unnumbered}}\n",
           f"*{o.get('genere', 'Narrativa')}*, scritto a più mani. {ed.get('titolo', '')}.\n",
           o["descrizione"].strip() + "\n",
           f"**Autori:** {', '.join(autori) or '—'}  ",
           f"**A cura di:** {', '.join(o['curatori'])}  ",
           f"**Stato:** {STATI.get(o['stato'], o['stato'])}\n",
           f"[Ultimo aggiornamento: {C.data_estesa(ultima_opera)}." if ultima_opera else "[",
           ]
    idx[-1] += (f" Testo fissato alla versione `{ed['versione'][:7]}`." if ed.get("versione") else "") + "]{.el-date}\n"
    if doi:
        idx.append(f"**DOI:** [{doi}](https://doi.org/{doi})\n")
    idx.append("::: {.content-visible when-format=\"html\"}\n::: {.el-scarica}\n"
               "[PDF](scarica/libro.pdf) [EPUB](scarica/libro.epub)\n:::\n:::\n")
    idx.append(f"::: {{.el-studenti}}\n{qr}**Indirizzo di questa edizione**  \n<{url}>\n:::\n")
    (out / "index.qmd").write_text("\n".join(idx) + "\n", encoding="utf-8")
    (out / "crediti.qmd").write_text(
        "# Autori e licenza {.unnumbered}\n\n"
        f"Un'opera di narrativa di *Edizioni Libere*, scritta a più mani. Testi con licenza "
        "[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.it): si possono copiare, stampare e "
        "adattare citando gli autori e mantenendo la stessa licenza.\n\n"
        "| Capitolo | Autori | Stesura | Aggiornato il |\n|---|---|---|---|\n" + "\n".join(righe_crediti) + "\n"
        + (f"\nDOI di questa edizione: [{doi}](https://doi.org/{doi}).\n" if doi else ""), encoding="utf-8")

    quarto = {
        "project": {"type": "book", "output-dir": "_libro", "resources": ["stile/font/**"]},
        "book": {k: v for k, v in {
            "title": o["titolo"], "subtitle": o.get("sottotitolo"), "author": autori or None,
            "favicon": "stile/favicon.svg", "sidebar": {"logo": "stile/logo-marchio.svg"},
            "chapters": ["index.qmd", *capitoli], "appendices": ["crediti.qmd"]}.items() if v},
        "lang": o.get("lingua", "it"),
        "format": {
            "html": {"theme": "cosmo", "toc": True, "css": ["stile/font.css", "stile/lettura.css", "stile/libro.css"],
                     "include-in-header": ["stile/colore.html"], "include-after-body": ["stile/lettura.html"]},
            "typst": {**C.TYPST_STANDARD, "toc": True},
            "epub": {},
        },
    }
    (out / "_quarto.yml").write_text(yaml.safe_dump(quarto, allow_unicode=True, sort_keys=False), encoding="utf-8")
    info = {"id": nome, "tipo": "narrativa", "titolo": o["titolo"], "sottotitolo": ed.get("titolo"),
            "descrizione": o["descrizione"].strip(), "autori": autori, "curatori": o["curatori"],
            "colore": colore, "aggiornato": ultima_opera, "url": url, "doi": doi,
            "impronta": impronta(oid, ed), "lingua": o.get("lingua", "it")}
    (out / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    print(f"Narrativa '{o['titolo']}' ({eid}): {len(capitoli)} capitoli → build/{nome}")
    if rendi and shutil.which("quarto") and C.quarto_render(out):
        scarica = out / "_libro" / "scarica"
        scarica.mkdir(exist_ok=True)
        for est in ("pdf", "epub"):
            for f in (out / "_libro").glob(f"*.{est}"):
                shutil.copy2(f, scarica / f"libro.{est}")
    return out


def anteprime_stesure(opere: dict) -> None:
    """build/anteprime-narrativa/<opera>/<NN--versione>/corpo.html: ogni stesura da leggere nella pagina dell'opera."""
    base = ROOT / "build" / "anteprime-narrativa"
    if base.exists():
        shutil.rmtree(base)
    pandoc = ["pandoc"] if shutil.which("pandoc") else ["quarto", "pandoc"]
    for oid, o in opere.items():
        for num, stesure in o["_capitoli"].items():
            for vid, m in stesure.items():
                dest = base / oid / m["_file"].stem
                dest.mkdir(parents=True)
                html = subprocess.run([*pandoc, "-f", "markdown", "-t", "html5", "--wrap=none"],
                                      input=m["_testo"].replace("../immagini/", "../../immagini/"),
                                      capture_output=True, text=True, check=True).stdout
                (dest / "corpo.html").write_text(html, encoding="utf-8")
                prima, ultima = C.date_git([m["_file"]])
                (dest / "info.json").write_text(json.dumps({"scritto": prima, "aggiornato": ultima,
                                                            "file": str(m["_file"].relative_to(ROOT))}), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("valida")
    pc = sub.add_parser("componi")
    pc.add_argument("--no-render", action="store_true")
    args = ap.parse_args()
    opere = carica_opere()
    errori = valida(opere)
    for e in errori:
        print(f"  ✗ {e}")
    if errori:
        return 1
    if args.cmd == "valida":
        n = sum(len(s) for o in opere.values() for s in o["_capitoli"].values())
        print(f"OK narrativa: {len(opere)} opere, {n} stesure di capitoli.")
    elif args.cmd == "componi":
        for o in opere.values():
            for ed in edizioni(o):
                componi_edizione(o, ed, rendi=not args.no_render)
        anteprime_stesure(opere)
    return 0


if __name__ == "__main__":
    sys.exit(main())
