#!/usr/bin/env python3
"""Costruisce il sito pubblico di Edizioni Libere nella cartella sito/.

    python tools/sito.py            dopo `python tools/componi.py libro manifest/*.yaml`

Pagine: iniziale (scaffale dei libri, come funziona, manifesto in breve), manifesto completo,
elenco dei libri, compositore, area docenti. I libri composti sono presi da build/<id>/_libro.
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

import markdown
import yaml
from urllib.parse import quote
import sys
sys.path.insert(0, str(Path(__file__).parent))
import connettori  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITO = ROOT / "sito"
REPO = "https://github.com/edizioni-libere/edizioni-libere"

# colore del dorso per disciplina (contrasto AA con testo bianco)
COLORI = {
    "geografia": "#1f5f73", "storia": "#8b3a2b", "scienze": "#4a7336", "educazione-civica": "#8a5a0b",
    "italiano": "#2f3e8f", "latino": "#6b3f7a", "greco": "#24655f", "filosofia": "#3c4650",
}

MENU = [("", "Inizio"), ("catalogo/", "Catalogo"), ("componi/", "Componi"), ("narrativa/", "Narrativa"), ("indicazioni/", "Indicazioni"), ("guida/", "Guida"), ("manifesto/", "Manifesto"), ("admin/", "Area docenti")]

e = html.escape


def testata(attiva: str, radice: str) -> str:
    voci = "".join(
        f'<li><a href="{radice}{href or "./"}"{" aria-current=page" if href == attiva else ""}>{nome}</a></li>'
        for href, nome in MENU[1:])
    return (f'<a class="salta" href="#contenuto">Vai al contenuto</a>\n'
            f'<header class="testata"><div class="wrap">'
            f'<a class="marchio" href="{radice or "./"}"><img src="{radice}stile/logo-marchio.svg" alt="" width="40" height="40">Edizioni Libere</a>'
            f'<nav aria-label="Sezioni del sito"><ul class="menu">{voci}</ul></nav></div></header>\n')


def piede(radice: str) -> str:
    return (f'<footer class="piede"><div class="wrap">'
            f'<div><p>I testi sono in <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.it">CC BY-SA 4.0</a>, '
            f'il codice in licenza MIT, i caratteri in SIL OFL.</p>'
            f'<p>Ogni libro indica autori, fonti e licenze di ogni capitolo e immagine.</p></div>'
            f'<div><p><a href="{radice}manifesto/">Manifesto</a></p><p><a href="{REPO}">Il progetto su GitHub</a></p>'
            f'<p><a href="{REPO}/blob/main/CONTRIBUTING.md">Come contribuire</a></p></div>'
            f'</div></footer>\n')


def pagina(titolo: str, descrizione: str, corpo: str, attiva: str, radice: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titolo)}</title>
<meta name="description" content="{e(descrizione)}">
<link rel="icon" href="{radice}stile/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{radice}stile/font.css">
<link rel="stylesheet" href="{radice}stile/sito.css">
</head>
<body>
{testata(attiva, radice)}<main id="contenuto">
{corpo}
</main>
{piede(radice)}</body>
</html>
"""


def leggi_libri(indice: dict) -> list[dict]:
    nomi = {d["id"]: d["nome"] for d in indice["discipline"]}
    libri = []
    for f in sorted((ROOT / "manifest").glob("*.yaml")):
        m = yaml.safe_load(f.read_text(encoding="utf-8"))
        cartella = ROOT / "build" / m["id"] / "_libro"
        if not cartella.is_dir():
            continue
        capitoli = sum(len(p.get("moduli", [])) for p in m.get("parti", []))
        scarica = cartella / "scarica"
        formati = [(n, f"scarica/{p}") for n, p in [("PDF", "libro.pdf"), ("PDF alta leggibilità", "libro-alta-leggibilita.pdf"),
                                                    ("PDF per la dislessia", "libro-dislessia.pdf"),
                                                    ("EPUB", "libro.epub"), ("Eserciziario", "eserciziario.pdf")]
                   if (scarica / p).exists()]
        info = json.loads((ROOT / "build" / m["id"] / "info.json").read_text()) if (ROOT / "build" / m["id"] / "info.json").exists() else {}
        libri.append({"id": m["id"], "libro": m["libro"], "disciplina": m["disciplina"], "manifest": m, "info": info,
                      "colore": info.get("colore") or connettori.colore_libro(m["id"], m["libro"].get("colore")),
                      "nome_disciplina": nomi.get(m["disciplina"], m["disciplina"]),
                      "capitoli": capitoli, "formati": formati, "cartella": cartella})
    return libri


MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def data_it(iso: str | None) -> str:
    if not iso:
        return ""
    a, m, g = iso.split("-")
    return f"{int(g)} {MESI[int(m) - 1]} {a}"


def descrizione_libro(b: dict) -> str:
    L = b["libro"]
    return f'{L["titolo"]}, classe {L.get("classe", "")}, anno scolastico {L.get("anno_scolastico", "")}'


def scaffale(libri: list[dict], indice: dict) -> str:
    dorsi = []
    for b in libri:
        L = b["libro"]
        n = b["capitoli"]
        dorsi.append(
            f'<a class="dorso" href="libri/{e(b["id"])}/" style="--colore:{b["colore"]};'
            f'--altezza:{min(250 + 18 * n, 340)}px;--spessore:{min(54 + 5 * n, 84)}px" aria-label="{e(descrizione_libro(b))}">'
            f'<span class="titolo">{e(L["titolo"])}</span><span class="etichetta">{e(L.get("classe", ""))}</span></a>')
    con_libri = {b["disciplina"] for b in libri}
    altezze = [290, 262, 312, 276, 300, 254, 284, 268]
    for i, d in enumerate(x for x in indice["discipline"] if x["id"] not in con_libri):
        dorsi.append(f'<span class="dorso vuoto" style="--altezza:{altezze[i % len(altezze)]}px;--spessore:42px">'
                     f'<span class="titolo">{e(d["nome"])}</span></span>')
    return f'<div class="scaffale" role="list">{"".join(dorsi)}</div>'.replace('<a class="dorso"', '<a role="listitem" class="dorso"').replace(
        '<span class="dorso vuoto"', '<span role="listitem" aria-label="in preparazione" class="dorso vuoto"')


def principi(md: str) -> tuple[str, list[tuple[str, str]]]:
    premessa = re.search(r"## Premessa\s+(.+?)\n\n", md, re.S).group(1).strip()
    blocco = re.search(r"## Principi\s+(.+?)\n## ", md, re.S).group(1)
    voci = re.findall(r"^\d+\.\s+\*\*(.+?)\*\*\s*(.*)$", blocco, re.M)
    return premessa, voci


def home(libri: list[dict], indice: dict, md: str) -> str:
    premessa, voci = principi(md)
    lista = "".join(f'<li><span class="n" aria-hidden="true">{i}</span><div><strong>{e(t)}</strong><br>{e(r)}</div></li>'
                    for i, (t, r) in enumerate(voci, 1))
    n = len(libri)
    corpo = f"""<section class="apertura" aria-labelledby="titolo">
<div class="wrap">
<div class="testo">
<h1 id="titolo">Se i libri di testo costano troppo, l'unica soluzione è l'open access.</h1>
<p class="intro">Libri di scuola liberi, scritti dai docenti. Ogni docente compone il libro della sua classe scegliendo i capitoli e le versioni che preferisce, e lo condivide con gli studenti con un link e un codice QR. Si legge gratis, senza registrazione, con la stessa licenza di Wikipedia.</p>
<div class="pulsanti"><a class="pulsante pieno" href="componi/">Componi un libro</a><a class="pulsante" href="manifesto/">Leggi il manifesto</a></div>
<a class="licenza" href="https://creativecommons.org/licenses/by-sa/4.0/deed.it" rel="license">
<span class="sigla" aria-hidden="true"><b>CC</b><b>BY</b><b>SA</b><b>4.0</b></span>
<span class="spiega"><strong>Creative Commons BY-SA 4.0.</strong> Puoi copiare, stampare, adattare e ridistribuire i testi, citando gli autori e mantenendo la stessa licenza. <u>Leggi la licenza</u></span>
</a>
</div>
<div>
{scaffale(libri, indice)}
<p class="didascalia">{"Un libro composto" if n == 1 else f"{n} libri composti"} finora. Le altre discipline sono in preparazione. <a href="{REPO}/blob/main/CONTRIBUTING.md">Scrivile con noi</a>.</p>
</div>
</div>
</section>

<section class="sezione" aria-labelledby="come">
<div class="wrap">
<h2 id="come">Come nasce il libro di una classe</h2>
<p class="sotto">Ogni argomento può avere più versioni, scritte da docenti diversi. Il docente sceglie quelle che gli servono e le mette in ordine.</p>
<ol class="passi">
<li><h3>Scegli i capitoli</h3><p>Dal catalogo della tua disciplina e della tua classe, leggendo le versioni di ogni argomento e i traguardi delle Indicazioni nazionali che sviluppano.</p></li>
<li><h3>Scrivi la tua versione</h3><p>Se nessuna ti convince, parti da una esistente e modificala. La tua versione entra nel catalogo e la possono usare anche gli altri.</p></li>
<li><h3>Componi il libro</h3><p>Metti in ordine i capitoli e aggiungi esercizi e approfondimenti. Il libro resta com'è anche se qualcuno cambia i testi dopo.</p></li>
<li><h3>Dallo agli studenti</h3><p>Un link e un codice QR. Gli studenti lo leggono online o lo scaricano in PDF, in EPUB, in un PDF ad alta leggibilità o in un PDF per la dislessia.</p></li>
</ol>
</div>
</section>

<section class="sezione" aria-labelledby="man">
<div class="wrap manifesto-breve">
<div>
<h2 id="man">Il manifesto</h2>
<p class="premessa">{e(premessa)}</p>
<a class="pulsante" href="manifesto/">Leggi il manifesto completo</a>
</div>
<ol class="principi">{lista}</ol>
</div>
</section>

<section class="sezione" aria-labelledby="amici">
<div class="wrap">
<h2 id="amici">Altri libri liberi</h2>
<p class="sotto">Progetti con la nostra stessa idea di scuola: testi scritti dai docenti, con licenza libera. I loro testi in CC BY-SA si possono riusare anche qui, citando gli autori.</p>
<ul class="amici">
  <li><a href="https://www.matematicalibera.it/">Matematica Libera</a><span>Manuale di matematica per le superiori, scritto a più mani. Prosegue <a href="https://www.matematicadolce.eu/">Matematica Dolce</a>.</span></li>
  <li><a href="https://it.wikibooks.org/">Wikibooks</a><span>Libri di testo e manuali liberi, scritti in collaborazione.</span></li>
  <li><a href="https://it.wikiversity.org/">Wikiversità</a><span>Lezioni e materiali didattici liberi, per ogni età.</span></li>
</ul>
</div>
</section>

<section class="sezione partecipa" aria-labelledby="part">
<div class="wrap">
<div>
<h2 id="part">Insegni? Scrivi con noi.</h2>
<p class="sotto">Entri nell'area docenti con un account GitHub e scrivi senza conoscere Git. Puoi proporre una correzione, una nuova versione di un argomento o il libro della tua classe. Ogni proposta si pubblica dopo i controlli automatici e porta il nome di chi l'ha scritta, che ne è responsabile.</p>
</div>
<div class="pulsanti"><a class="pulsante pieno" href="admin/">Entra nell'area docenti</a><a class="pulsante" href="{REPO}">Il progetto su GitHub</a></div>
</div>
</section>"""
    return pagina("Edizioni Libere — libri di scuola liberi",
                  "Libri di testo open access in CC BY-SA 4.0, scritti e composti dai docenti: ogni classe ha la sua edizione.",
                  corpo, "", "")


def pagina_md(md: str, titolo: str, descr: str, attiva: str) -> str:
    conv = markdown.Markdown(extensions=["tables", "toc", "sane_lists"],
                             extension_configs={"toc": {"slugify": lambda t, s: re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")}})
    h1 = re.match(r"^# (.+)\n", md).group(1)
    testo = conv.convert(re.sub(r"^# .+\n", "", md, count=1))
    testo = testo.replace("<table>", '<div class="tabella"><table>').replace("</table>", "</table></div>")
    voci = "".join(f'<li><a href="#{t["id"]}">{e(t["name"])}</a></li>' for t in conv.toc_tokens)
    corpo = f"""<div class="pagina"><div class="wrap">
<article class="articolo"><h1>{e(h1)}</h1>
{testo}
</article>
<nav class="indice" aria-labelledby="ind"><h2 id="ind">In questa pagina</h2><ol>{voci}</ol></nav>
</div></div>"""
    return pagina(titolo, descr, corpo, attiva, "../")


def manifesto(md: str) -> str:
    return pagina_md(md, "Manifesto — Edizioni Libere", "Principi, licenze e regole sui contenuti di Edizioni Libere.", "manifesto/")


def elenco_libri(libri: list[dict]) -> str:
    righe = []
    for b in libri:
        L = b["libro"]
        formati = "".join(f'<a href="{e(b["id"])}/{p}">{n}</a>' for n, p in b["formati"])
        righe.append(
            f'<tr><td><a class="t" href="{e(b["id"])}/">{e(L["titolo"])}</a>'
            f'<small><span class="disc" style="--colore:{b["colore"]}" aria-hidden="true"></span>'
            f'{e(b["nome_disciplina"])}, {b["capitoli"]} capitoli'
            f'{", aggiornato il " + data_it(b["info"].get("aggiornato")) if b["info"].get("aggiornato") else ""}'
            f'{f" · DOI <a href=\"https://doi.org/{e(b["info"]["doi"])}\">{e(b["info"]["doi"])}</a>" if b["info"].get("doi") else ""}</small></td>'
            f'<td>{e(L.get("classe", ""))}<small>{e(L.get("anno_scolastico", ""))}</small></td>'
            f'<td>{e(L.get("scuola", ""))}<small>{e(L.get("docente", ""))}</small></td>'
            f'<td class="formati">{formati}</td></tr>')
    corpo = f"""<div class="pagina"><div class="wrap" style="display:block">
<h1>I libri delle classi</h1>
<p class="articolo" style="margin:-12px 0 0">Ogni libro è stato composto da un docente per la propria classe. Si leggono online o si scaricano, e si possono stampare e riusare citando autori e fonte. Il <a href="piano-geografia-medie/">piano del libro di geografia per le medie</a> mostra i capitoli già scritti e quelli da scrivere.</p>
<table class="libri"><thead><tr><th>Libro</th><th>Classe</th><th>Scuola e docente</th><th>Scarica</th></tr></thead>
<tbody>{"".join(righe)}</tbody></table>
</div></div>"""
    return pagina("I libri delle classi — Edizioni Libere", "Elenco dei libri composti con Edizioni Libere.", corpo, "catalogo/", "../")


PROFILI = {"base": "Base", "semplificato": "Semplificata", "approfondimento": "Approfondimento", "locale": "Locale",
           "clil": "CLIL", "laboratorio": "Laboratorio"}


def capitoli_nei_libri(libri: list[dict]) -> dict[str, list[tuple[dict, str, str]]]:
    """modulo -> [(libro, variante, indirizzo del capitolo)] per ogni libro che lo contiene."""
    out: dict[str, list] = {}
    for b in libri:
        cap = b["cartella"] / "capitoli"
        for voce in (v for parte in b["manifest"].get("parti", []) for v in parte.get("moduli", [])):
            mid = voce.get("modulo")
            if not mid:
                continue
            nome = mid.replace("/", "-")
            trovati = sorted(cap.glob(f"*-{nome}.html")) if cap.exists() else []
            if trovati:
                out.setdefault(mid, []).append((b, voce.get("variante", ""), f"../libri/{b['id']}/capitoli/{trovati[0].name}"))
    return out


def pagina_catalogo(libri: list[dict], indice: dict) -> str:
    cat = json.loads((ROOT / "compositore" / "catalogo.json").read_text(encoding="utf-8"))
    nomi_disc = {d["id"]: d["nome"] for d in indice["discipline"]}
    ordini = indice["ordini"]
    dove = capitoli_nei_libri(libri)
    # disciplina -> ordine -> classe -> {"libri": [...], "moduli": [...]}
    albero: dict = {}
    for b in libri:
        m = b["manifest"]
        albero.setdefault(m["disciplina"], {}).setdefault(m["ordine"], {}).setdefault(m["classe"], {"libri": [], "moduli": []})["libri"].append(b)
    for mod in cat["moduli"]:
        posti = set()
        for v in mod["varianti"]:
            for c in v.get("classe", []):
                posti.add((v["ordine"], c))
        for o, c in posti:
            albero.setdefault(mod["disciplina"], {}).setdefault(o, {}).setdefault(c, {"libri": [], "moduli": []})["moduli"].append(mod)

    def scheda_modulo(mod: dict, o: str, c: int) -> str:
        vv = [v for v in mod["varianti"] if v["ordine"] == o and c in v.get("classe", [])]
        versioni = "".join(f'<li><a href="{e(mod["id"])}/{e(v["variante"])}/">{e(PROFILI.get(v["profilo"], v["profilo"]))}{" · " + e(v["luogo"]) if v.get("luogo") else ""}'
                           f'<small>{e(str(v.get("durata_ore", "")))} ore · agg. {e(data_it(v.get("aggiornato")))}</small></a></li>' for v in vv)
        nomi_v = {v["variante"] for v in vv}
        letto = [x for x in dove.get(mod["id"], []) if x[1] in nomi_v]
        link = "".join(f'<a href="{e(u)}">Leggilo in «{e(b["libro"]["titolo"])}»</a>' for b, _, u in letto[:2])
        extra = []
        if mod.get("esercizi"):
            n = len(mod["esercizi"]); extra.append(f'{n} esercizi' if n > 1 else '1 esercizio')
        if mod.get("approfondimenti"):
            n = len(mod["approfondimenti"]); extra.append(f'{n} approfondimenti' if n > 1 else '1 approfondimento')
        if mod.get("testi"):
            n = len(mod["testi"]); extra.append(f'{n} testi d\'autore' if n > 1 else "1 testo d'autore")
        return (f'<li class="argomento"><h4>{e(mod["titolo"])}</h4><p>{e(mod.get("descrizione", ""))}</p>'
                f'<ul class="versioni" aria-label="Versioni">{versioni}</ul>'
                f'<p class="dettagli">{e(", ".join(extra))}</p><p class="azioni">{link}'
                f'<a href="../componi/?aggiungi={e(mod["id"])}:{e(vv[0]["variante"])}">Aggiungi al mio libro</a></p></li>')

    def scheda_libro(b: dict) -> str:
        L = b["libro"]
        return (f'<li class="libro-scheda" style="--colore:{b["colore"]}">'
                f'<a href="../libri/{e(b["id"])}/"><span class="tit">{e(L["titolo"])}</span>'
                f'<small>{e(L.get("classe", ""))} · {e(L.get("scuola", ""))} · {b["capitoli"]} capitoli'
                f'{" · aggiornato il " + data_it(b["info"].get("aggiornato")) if b["info"].get("aggiornato") else ""}</small></a></li>')

    sezioni = []
    for did in [d["id"] for d in indice["discipline"] if d["id"] in albero]:
        blocchi = []
        for o in [x for x in ordini if x["id"] in albero[did]]:
            for c in sorted(albero[did][o["id"]]):
                g = albero[did][o["id"]][c]
                libri_html = f'<h4 class="sotto">Libri composti</h4><ul class="libri-schede">{"".join(scheda_libro(b) for b in g["libri"])}</ul>' if g["libri"] else ""
                mods = sorted(g["moduli"], key=lambda m: m.get("ordine_suggerito", 99))
                mod_html = (f'<h4 class="sotto">Argomenti ({len(mods)})</h4><ul class="argomenti">{"".join(scheda_modulo(m, o["id"], c) for m in mods)}</ul>'
                            if mods else "")
                blocchi.append(f'<section class="fascia" data-ordine="{o["id"]}" data-classe="{c}">'
                               f'<h3>{e(o["nome"])}, classe {c}ª</h3>{libri_html}{mod_html}</section>')
        sezioni.append(f'<section class="disciplina" data-disciplina="{did}" aria-labelledby="d-{did}">'
                       f'<h2 id="d-{did}"><span class="disc" style="--colore:{COLORI.get(did, "#1f5f73")}" aria-hidden="true"></span>{e(nomi_disc.get(did, did))}</h2>'
                       + "".join(blocchi) + "</section>")
    vuote = [d["nome"] for d in indice["discipline"] if d["id"] not in albero]
    opz_disc = "".join(f'<option value="{did}">{e(nomi_disc[did])}</option>' for did in nomi_disc if did in albero)
    opz_ord = "".join(f'<option value="{o["id"]}">{e(o["nome"])}</option>' for o in ordini)
    corpo = f"""<div class="pagina catalogo"><div class="wrap" style="display:block">
<h1>Catalogo</h1>
<p class="articolo" style="margin:-12px 0 0">Tutti i libri composti e tutti gli argomenti disponibili, per disciplina, ordine di scuola e classe. Ogni argomento esiste in una o più versioni: con il <a href="../componi/">compositore</a> le scegli e ne fai il libro della tua classe.</p>
<form class="filtri" aria-label="Filtra il catalogo">
<label>Disciplina<select id="f-d"><option value="">Tutte</option>{opz_disc}</select></label>
<label>Ordine di scuola<select id="f-o"><option value="">Tutti</option>{opz_ord}</select></label>
<label>Classe<select id="f-c"><option value="">Tutte</option>{"".join(f'<option>{i}</option>' for i in range(1, 6))}</select></label>
</form>
<p class="nessuno" hidden>Nessun argomento per questa scelta, per ora. <a href="../guida/">Scrivilo con noi</a>.</p>
{"".join(sezioni)}
<p class="nota">In preparazione: {e(", ".join(vuote))}. Vedi anche l'<a href="../libri/">elenco dei libri</a> e il <a href="../libri/piano-geografia-medie/">piano del libro di geografia per le medie</a>.</p>
</div></div>
<script>
(function () {{
  const f = id => document.getElementById(id);
  function filtra() {{
    const d = f("f-d").value, o = f("f-o").value, c = f("f-c").value;
    let visibili = 0;
    document.querySelectorAll(".disciplina").forEach(s => {{
      let n = 0;
      s.querySelectorAll(".fascia").forEach(x => {{
        const ok = (!o || x.dataset.ordine === o) && (!c || x.dataset.classe === c);
        x.hidden = !ok; if (ok) n++;
      }});
      s.hidden = (d && s.dataset.disciplina !== d) || n === 0;
      if (!s.hidden) visibili++;
    }});
    document.querySelector(".nessuno").hidden = visibili > 0;
    const q = new URLSearchParams({{d, o, c}}); history.replaceState(null, "", "?" + q.toString().replace(/[^&]+=(&|$)/g, ""));
  }}
  const q = new URLSearchParams(location.search);
  ["d", "o", "c"].forEach(k => {{ if (q.get(k)) f("f-" + k).value = q.get(k); f("f-" + k).addEventListener("change", filtra); }});
  filtra();
}})();
</script>"""
    return pagina("Catalogo — Edizioni Libere", "Libri e argomenti di Edizioni Libere per disciplina, ordine di scuola e classe.", corpo, "catalogo/", "../")


ORDINI_NOMI = {"primaria": "Scuola primaria", "secondaria-1": "Scuola secondaria di primo grado"}


def mappe_ufficiali() -> dict[str, list[dict]]:
    per_disc: dict[str, list[dict]] = {}
    for f in sorted((ROOT / "curricoli" / "primo-ciclo-2025").glob("*.yaml")):
        m = yaml.safe_load(f.read_text(encoding="utf-8"))
        if m.get("testo_ufficiale"):
            per_disc.setdefault(m["disciplina"], []).append(m)
    for v in per_disc.values():
        v.sort(key=lambda m: list(ORDINI_NOMI).index(m["ordine"]))
    return per_disc


def html_mappa(m: dict) -> str:
    c = m["codici"]
    tr = [(k, v) for k, v in c.items() if v["tipo"] == "traguardo"]
    ob = [(k, v) for k, v in c.items() if v["tipo"] == "obiettivo"]
    co = [(k, v) for k, v in c.items() if v["tipo"] == "conoscenza"]
    out = [f'<h2 id="{m["ordine"]}">{ORDINI_NOMI[m["ordine"]]}</h2>']
    fine = "quinta" if m["ordine"] == "primaria" else "terza"
    out.append(f"<h3>Competenze attese al termine della classe {fine}</h3><ol class=\"voci\">")
    out += [f'<li><span class="codice">{k}</span> {e(v["testo"])}</li>' for k, v in tr]
    out.append("</ol>")
    gruppi: dict[str, list] = {}
    for k, v in ob:
        gruppi.setdefault(str(v.get("entro_classe", "")), []).append((k, v))
    for entro, voci in gruppi.items():
        tit = f"al termine della classe {'terza' if entro == '3' else 'quinta' if entro == '5' else fine}"
        out.append(f"<h3>Obiettivi di apprendimento {tit}</h3>")
        for k, v in voci:
            if v.get("voci"):
                out.append(f'<h4><span class="codice">{k}</span> {e(v["testo"])}</h4><ul class="voci">'
                           + "".join(f"<li>{e(x)}</li>" for x in v["voci"]) + "</ul>")
            else:
                out.append(f'<p><span class="codice">{k}</span> {e(v["testo"])}</p>')
    if co:
        out.append("<h3>Conoscenze</h3><ul class=\"voci\">")
        out += [f'<li><span class="codice">{k}</span> {e(v["testo"])}</li>' for k, v in co]
        out.append("</ul>")
    return "\n".join(out)


def pagine_indicazioni(indice: dict) -> dict[str, str]:
    nomi = {d["id"]: d["nome"] for d in indice["discipline"]}
    rif = yaml.safe_load((ROOT / "curricoli" / "riferimenti.yml").read_text(encoding="utf-8"))
    per_disc = mappe_ufficiali()
    pagine = {}
    for did, mappe in per_disc.items():
        nome = nomi.get(did, did)
        salti = "".join(f'<li><a href="#{m["ordine"]}">{ORDINI_NOMI[m["ordine"]]}</a></li>' for m in mappe)
        corpo = f"""<div class="pagina"><div class="wrap">
<article class="articolo indicazioni"><h1>{e(nome)}</h1>
<p class="nota">Testo ufficiale delle Indicazioni nazionali 2025 (DM 9 dicembre 2025, n. 221, <a href="{RIF_PRIMO}">Gazzetta Ufficiale n. 21 del 27 gennaio 2026</a>). Accanto a ogni voce c'è il codice che i moduli di Edizioni Libere usano per dichiarare cosa sviluppano.</p>
{"".join(html_mappa(m) for m in mappe)}
</article>
<nav class="indice" aria-labelledby="ind"><h2 id="ind">Ordini di scuola</h2><ol>{salti}<li><a href="../">Tutte le discipline</a></li></ol></nav>
</div></div>"""
        pagine[did] = pagina(f"{nome}: Indicazioni nazionali — Edizioni Libere", f"Indicazioni nazionali 2025 per {nome}: competenze, obiettivi e conoscenze.", corpo, "indicazioni/", "../../")
    elenco = "".join(f'<li><a href="{did}/">{e(nomi.get(did, did))}</a><small>{", ".join(ORDINI_NOMI[m["ordine"]] for m in mappe)}</small></li>'
                     for did, mappe in sorted(per_disc.items(), key=lambda kv: list(nomi).index(kv[0]) if kv[0] in nomi else 99))

    def voce_rif(r: dict) -> str:
        tit = f'<a href="{e(r["url"])}">{e(r["titolo"])}</a>' if r.get("url") else e(r["titolo"])
        return (f'<li><strong>{tit}</strong><small>{e(r["atto"])}{", " + e(r["gazzetta"]) if r.get("gazzetta") else ""}</small>'
                f'<p>{e(r["stato"])}</p></li>')
    corpo = f"""<div class="pagina"><div class="wrap" style="display:block">
<h1>Indicazioni e linee guida</h1>
<p class="articolo" style="margin:-12px 0 0">I testi ufficiali del Ministero a cui rispondono i moduli. Per il primo ciclo il testo integrale delle Indicazioni nazionali 2025 è riportato qui, disciplina per disciplina: gli atti ufficiali dello Stato non sono coperti dal diritto d'autore.</p>
<div class="indicazioni-elenco">
<section><h2>Primo ciclo, per disciplina</h2><ul class="discipline">{elenco}</ul></section>
<section><h2>Riferimenti normativi</h2><ul class="riferimenti">{"".join(voce_rif(r) for r in rif["primo_ciclo"] + rif["secondo_ciclo"])}</ul>
<p class="nota">Stato verificato il {rif["verificato_il"].strftime("%d/%m/%Y") if hasattr(rif["verificato_il"], "strftime") else rif["verificato_il"]}.</p></section>
</div>
</div></div>"""
    pagine[""] = pagina("Indicazioni e linee guida — Edizioni Libere", "Testi ufficiali delle Indicazioni nazionali e delle linee guida per disciplina.", corpo, "indicazioni/", "../")
    return pagine


RIF_PRIMO = "https://www.gazzettaufficiale.it/eli/id/2026/01/27/26G00021/sg"


def compositore() -> str:
    src = (ROOT / "compositore" / "index.html").read_text(encoding="utf-8")
    return src.replace("<!-- TESTATA -->", testata("componi/", "../"), 1).replace("<!-- PIEDE -->", piede("../"), 1)


def pagine_versioni(indice: dict) -> None:
    """catalogo/<disciplina>/<modulo>/<versione>/: il testo intero di ogni versione, con date e pulsante per aggiungerla."""
    cat = json.loads((ROOT / "compositore" / "catalogo.json").read_text(encoding="utf-8"))
    ordini = {o["id"]: o["nome"] for o in indice["ordini"]}
    nomi_disc = {d["id"]: d["nome"] for d in indice["discipline"]}
    repo = "https://github.com/edizioni-libere/edizioni-libere"
    for mod in cat["moduli"]:
        for v in mod["varianti"]:
            sorgente = ROOT / "build" / "anteprime" / mod["id"] / v["variante"]
            if not (sorgente / "corpo.html").exists():
                continue
            dest = SITO / "catalogo" / mod["id"] / v["variante"]
            dest.mkdir(parents=True, exist_ok=True)
            if (sorgente / "immagini").exists():
                shutil.copytree(sorgente / "immagini", dest / "immagini", dirs_exist_ok=True)
            altre = "".join(
                f'<li><a href="../{e(w["variante"])}/"{" aria-current=page" if w is v else ""}>{e(PROFILI.get(w["profilo"], w["profilo"]))}'
                f'{" · " + e(w["luogo"]) if w.get("luogo") else ""}</a><small>{e(ordini.get(w["ordine"], w["ordine"]))}, '
                f'classe {e(", ".join(map(str, w.get("classe", []))))}</small></li>' for w in mod["varianti"])
            date = (f'Scritta il {data_it(v["scritto"])}' + (f', aggiornata il {data_it(v["aggiornato"])}' if v["aggiornato"] != v["scritto"] else "")
                    if v.get("scritto") else "")
            corpo = f"""<div class="pagina versione-pag"><div class="wrap versione">
<aside class="versione-lato" aria-label="La versione">
  <p class="disc-nome"><a href="../../../?d={e(mod["disciplina"])}">{e(nomi_disc.get(mod["disciplina"], mod["disciplina"]))}</a></p>
  <h1>{e(v["titolo"])}</h1>
  <dl>
    <dt>Versione</dt><dd>{e(PROFILI.get(v["profilo"], v["profilo"]))}{" · " + e(v["luogo"]) if v.get("luogo") else ""}</dd>
    <dt>Per</dt><dd>{e(ordini.get(v["ordine"], v["ordine"]))}, classe {e(", ".join(map(str, v.get("classe", []))))}</dd>
    <dt>Durata</dt><dd>{e(str(v.get("durata_ore", "")))} ore</dd>
    <dt>Autori</dt><dd>{e(", ".join(v.get("autori", [])))}</dd>
    <dt>Date</dt><dd>{e(date)}</dd>
  </dl>
  <a class="bottone" href="../../../../componi/?aggiungi={e(mod["id"])}:{e(v["variante"])}">Aggiungi al mio libro</a>
  <p class="piccolo"><a href="{repo}/commits/main/{e(v["file"])}">Storia delle modifiche</a> · <a href="{repo}/blob/main/{e(v["file"])}">Sorgente</a> · <a href="{repo}/issues/new?title={quote("Segnalazione: " + mod["id"] + "/" + v["variante"])}">Segnala un problema</a></p>
  <p class="piccolo">Pubblicata dopo i controlli automatici. Gli autori sono responsabili del testo.</p>
  <h2>Versioni di questo argomento</h2>
  <ul class="altre">{altre}</ul>
</aside>
<article class="versione-testo articolo">
{(sorgente / "corpo.html").read_text(encoding="utf-8")}
<p class="piccolo">Testo con licenza <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.it" rel="license">CC BY-SA 4.0</a>. Questa è un'anteprima del catalogo. Nel libro composto il capitolo ha anche esercizi, approfondimenti, slide e PDF.</p>
</article>
</div></div>"""
            (dest / "index.html").write_text(
                pagina(f'{v["titolo"]} ({PROFILI.get(v["profilo"], v["profilo"])}) — Edizioni Libere', mod.get("descrizione", ""),
                       corpo, "catalogo/", "../../../../"), encoding="utf-8")


def pagine_narrativa() -> None:
    """/narrativa/: le opere a più mani. Per ogni opera: l'edizione principale, le altre edizioni e la pagina delle stesure."""
    import narrativa as N
    opere = N.carica_opere()
    radice = SITO / "narrativa"
    radice.mkdir(parents=True, exist_ok=True)
    repo = "https://github.com/edizioni-libere/edizioni-libere"
    schede = []
    for oid, o in opere.items():
        eds = N.edizioni(o)
        info = {}
        for ed in eds:
            cart = ROOT / "build" / N.nome_build(oid, ed["id"])
            if (cart / "_libro").is_dir():
                dest = radice / oid if ed["id"] == "principale" else radice / oid / ed["id"]
                shutil.copytree(cart / "_libro", dest, dirs_exist_ok=True)
                if ed["id"] == "principale" and (cart / "info.json").exists():
                    info = json.loads((cart / "info.json").read_text())
        colore = info.get("colore") or connettori.colore_libro(f"narrativa-{oid}", o.get("colore"))
        n_stesure = sum(len(v) for v in o["_capitoli"].values())
        schede.append(f'<li class="libro-scheda" style="--colore:{colore}"><a href="{e(oid)}/"><span class="tit">{e(o["titolo"])}</span>'
                      f'<small>{e(o.get("genere", "Narrativa"))} · {len(o["_capitoli"])} capitoli, {n_stesure} stesure · '
                      f'{e(N.STATI.get(o["stato"], o["stato"]))}{" · aggiornato il " + data_it(info.get("aggiornato")) if info.get("aggiornato") else ""}</small></a></li>')
        # pagina delle stesure
        righe = []
        for num in sorted(o["_capitoli"]):
            st = []
            for vid, m in sorted(o["_capitoli"][num].items()):
                prev = ROOT / "build" / "anteprime-narrativa" / oid / m["_file"].stem
                if not (prev / "corpo.html").exists():
                    continue
                pi = json.loads((prev / "info.json").read_text())
                dest = radice / oid / "stesure" / m["_file"].stem
                dest.mkdir(parents=True, exist_ok=True)
                corpo = f"""<div class="pagina versione-pag"><div class="wrap versione">
<aside class="versione-lato" aria-label="La stesura">
  <p class="disc-nome"><a href="../">{e(o["titolo"])}</a></p>
  <h1>{int(num)}. {e(m["titolo"])}</h1>
  <dl><dt>Stesura</dt><dd>{e(vid)}{" (principale)" if m.get("principale") else ""}</dd>
  <dt>Autori</dt><dd>{e(", ".join(m["autori"]))}</dd>
  <dt>Date</dt><dd>Scritta il {e(data_it(pi["scritto"]))}{", aggiornata il " + e(data_it(pi["aggiornato"])) if pi["aggiornato"] != pi["scritto"] else ""}</dd></dl>
  <p class="piccolo"><a href="{repo}/commits/main/{e(pi["file"])}">Storia delle modifiche</a> · <a href="{repo}/blob/main/{e(pi["file"])}">Sorgente</a></p>
</aside>
<article class="versione-testo articolo">{(prev / "corpo.html").read_text(encoding="utf-8")}
<p class="piccolo">Testo con licenza <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.it" rel="license">CC BY-SA 4.0</a>.</p></article></div></div>"""
                (dest / "index.html").write_text(pagina(f'{m["titolo"]} ({vid}) — {o["titolo"]}', o["descrizione"], corpo, "narrativa/", "../../../../"), encoding="utf-8")
                st.append(f'<li><a href="{e(m["_file"].stem)}/">{e(vid)}{" ★" if m.get("principale") else ""}</a>'
                          f'<small>{e(", ".join(m["autori"]))} · agg. {e(data_it(pi["aggiornato"]))}</small></li>')
            titoli = {m["titolo"] for m in o["_capitoli"][num].values()}
            righe.append(f'<li class="argomento" id="c{e(num)}"><h4>{int(num)}. {e(" / ".join(sorted(titoli)))}</h4>'
                         f'<ul class="versioni" aria-label="Stesure">{"".join(st)}</ul></li>')
        link_eds = "".join(f'<li><a href="../{"" if ed["id"] == "principale" else e(ed["id"]) + "/"}">{e(ed.get("titolo", ed["id"]))}</a></li>' for ed in eds)
        corpo = f"""<div class="pagina"><div class="wrap" style="display:block">
<h1>{e(o["titolo"])}: le stesure</h1>
<div class="articolo" style="margin-top:-12px">
<p>{e(o["descrizione"])}</p>
<p>Ogni capitolo può avere più stesure, scritte da autori diversi. L'edizione principale usa quella segnata con ★; un'edizione può sceglierne altre. A cura di {e(", ".join(o["curatori"]))}.</p>
<p><a class="bottone" href="../../../admin/#/collections/narrativa-{e(oid)}">Scrivi una stesura</a></p>
<h2>Edizioni</h2><ul>{link_eds}</ul>
<h2>Capitoli</h2>
</div>
<ul class="argomenti">{"".join(righe)}</ul>
</div></div>"""
        (radice / oid / "stesure").mkdir(parents=True, exist_ok=True)
        (radice / oid / "stesure" / "index.html").write_text(pagina(f'{o["titolo"]}: le stesure — Edizioni Libere', o["descrizione"], corpo, "narrativa/", "../../../"), encoding="utf-8")

    elenco = f'<ul class="libri-schede">{"".join(schede)}</ul>' if schede else (
        '<p class="articolo"><strong>Non c\'è ancora nessuna opera.</strong> Proponi la tua: bastano un titolo, '
        'un\'idea e il primo capitolo.</p>')
    corpo = f"""<div class="pagina"><div class="wrap" style="display:block">
<h1>Narrativa a più mani</h1>
<div class="articolo" style="margin-top:-12px">
<p>Romanzi e racconti scritti insieme da più autori, con lo stesso sistema dei libri di scuola. Ogni capitolo può avere più stesure; i curatori scelgono quella dell'edizione principale, ma tutte restano leggibili. Ogni edizione si legge online, si scarica in PDF ed EPUB e ha un indirizzo fisso.</p>
<p>Tutti i testi sono in <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.it" rel="license">CC BY-SA 4.0</a>. Si possono leggere in classe, stampare e adattare citando gli autori.</p>
</div>
{elenco}
<div class="articolo"><h2>Come proporre un'opera o un capitolo</h2>
<ol><li>Entra nell'<a href="../admin/">area docenti</a> con un account GitHub.</li>
<li>Per un'opera nuova scegli <b>Opere di narrativa</b> e compila titolo, descrizione e curatori.</li>
<li>Per un capitolo scegli l'opera e scrivi una stesura: numero del capitolo, un nome per la stesura (di solito il tuo), titolo e testo.</li>
<li>La stesura si pubblica da sola dopo i controlli automatici, con il tuo nome. I curatori dell'opera scelgono quale stesura entra nell'edizione principale.</li></ol></div>
</div></div>"""
    (radice / "index.html").write_text(pagina("Narrativa a più mani — Edizioni Libere",
                                              "Romanzi e racconti scritti a più mani, con licenza libera.", corpo, "narrativa/", "../"), encoding="utf-8")


def main() -> None:
    indice = yaml.safe_load((ROOT / "curricoli" / "indice.yaml").read_text(encoding="utf-8"))
    md = (ROOT / "MANIFESTO.md").read_text(encoding="utf-8")
    libri = leggi_libri(indice)
    if not libri:
        raise SystemExit("nessun libro composto in build/: lancia prima tools/componi.py libro")
    if SITO.exists():
        shutil.rmtree(SITO)
    for sotto in ["libri", "manifesto", "componi", "admin", "indicazioni", "guida", "catalogo"]:
        (SITO / sotto).mkdir(parents=True)
    shutil.copytree(ROOT / "stile", SITO / "stile", ignore=shutil.ignore_patterns("*.ttf", "*.otf", "lettura.*", "slide.css"))
    (SITO / "index.html").write_text(home(libri, indice, md), encoding="utf-8")
    (SITO / "manifesto" / "index.html").write_text(manifesto(md), encoding="utf-8")
    (SITO / "libri" / "piano-geografia-medie").mkdir(parents=True, exist_ok=True)
    piano = (ROOT / "docs" / "libro-geografia-medie.md").read_text(encoding="utf-8")
    (SITO / "libri" / "piano-geografia-medie" / "index.html").write_text(
        pagina_md(piano, "Piano del libro di geografia per le medie — Edizioni Libere", "Indice dei tre anni del libro di geografia.", "catalogo/").replace('href="../', 'href="../../').replace('src="../', 'src="../../'),
        encoding="utf-8")
    guida = (ROOT / "docs" / "guida-docenti.md").read_text(encoding="utf-8")
    (SITO / "guida" / "index.html").write_text(pagina_md(guida, "Guida per i docenti — Edizioni Libere",
                                                         "Come scrivere e pubblicare su Edizioni Libere senza conoscere Git.", "guida/"), encoding="utf-8")
    (SITO / "libri" / "index.html").write_text(elenco_libri(libri), encoding="utf-8")
    (SITO / "catalogo" / "index.html").write_text(pagina_catalogo(libri, indice), encoding="utf-8")
    pagine_versioni(indice)
    pagine_narrativa()
    for did, html_ in pagine_indicazioni(indice).items():
        dest = SITO / "indicazioni" / did / "index.html" if did else SITO / "indicazioni" / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(html_, encoding="utf-8")
    (SITO / "componi" / "index.html").write_text(compositore(), encoding="utf-8")
    shutil.copy2(ROOT / "compositore" / "catalogo.json", SITO / "componi" / "catalogo.json")
    for b in libri:
        shutil.copytree(b["cartella"], SITO / "libri" / b["id"])
    for f in ["index.html", "config.yml", "collezioni.js", "anteprima.css"]:
        shutil.copy2(ROOT / "admin" / f, SITO / "admin" / f)
    (SITO / "CNAME").write_text("edizionilibere.eu\n", encoding="utf-8")
    print(f"Sito scritto in {SITO.relative_to(ROOT)}: {len(libri)} libri")


if __name__ == "__main__":
    main()
