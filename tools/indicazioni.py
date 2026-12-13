#!/usr/bin/env python3
"""Ricava le mappe curricolari dal testo ufficiale delle Indicazioni nazionali 2025.

    python tools/indicazioni.py

Legge curricoli/fonti/dm-221-2025.txt (DM 9 dicembre 2025, n. 221, come pubblicato nella
GU Serie Generale n. 21 del 27 gennaio 2026) e scrive una mappa per ogni disciplina e ordine
di scuola in curricoli/primo-ciclo-2025/. Il testo delle voci è quello ufficiale: gli atti
ufficiali dello Stato non sono protetti dal diritto d'autore (art. 5 L. 633/1941).

Codici:
  <SIGLA>-<ORD>.T<n>          competenze attese (traguardi): P = fine quinta, S1 = fine terza media
  <SIGLA>-<ORD><cl>.<NUC>     obiettivi di apprendimento per nucleo tematico (cl = 3 o 5 in primaria)
  <SIGLA>-<ORD><cl>.O<n>      obiettivi senza nucleo
  <SIGLA>-<ORD>.K<n>          conoscenze
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
FONTE = ROOT / "curricoli" / "fonti" / "dm-221-2025.txt"
DEST = ROOT / "curricoli" / "primo-ciclo-2025"

# titolo nel testo ufficiale -> (id disciplina, sigla, nome)
DISCIPLINE = {
    "L'ITALIANO": ("italiano", "ITA", "Italiano"),
    "IL LATINO": ("latino", "LAT", "Latino per l'educazione linguistica"),
    "LA LINGUA INGLESE": ("inglese", "ING", "Lingua inglese"),
    "LA SECONDA LINGUA COMUNITARIA": ("seconda-lingua", "SLC", "Seconda lingua comunitaria"),
    "LA STORIA": ("storia", "STO", "Storia"),
    "LA GEOGRAFIA": ("geografia", "GEO", "Geografia"),
    "LA MATEMATICA": ("matematica", "MAT", "Matematica"),
    "SCIENZE": ("scienze", "SCI", "Scienze"),
    "TECNOLOGIA": ("tecnologia", "TEC", "Tecnologia"),
    "LA MUSICA": ("musica", "MUS", "Musica"),
    "LO STRUMENTO MUSICALE": ("strumento-musicale", "STM", "Strumento musicale (percorsi a indirizzo musicale)"),
    "ARTE E IMMAGINE": ("arte-immagine", "ART", "Arte e immagine"),
    "EDUCAZIONE MOTORIA E FISICA": ("educazione-fisica", "EMF", "Educazione motoria e fisica"),
}
ORDINI = {"SCUOLA PRIMARIA": ("primaria", "P", [1, 2, 3, 4, 5]),
          "SCUOLA SECONDARIA DI PRIMO GRADO": ("secondaria-1", "S1", [1, 2, 3])}
RIFERIMENTO = {
    "norma": "DM 9 dicembre 2025, n. 221",
    "gazzetta": "GU Serie Generale n. 21 del 27 gennaio 2026",
    "url": "https://www.gazzettaufficiale.it/eli/id/2026/01/27/26G00021/sg",
    "in_vigore": "2026-02-11",
    "applicazione": "dalle classi prime di primaria e secondaria di primo grado, a.s. 2026/27",
}
PAROLE_VUOTE = {"il", "lo", "la", "i", "gli", "le", "l", "e", "di", "del", "della", "dei", "delle"}


def accenti(t: str) -> str:
    """Il testo della Gazzetta scrive le vocali accentate con l'apostrofo (citta', perche')."""
    t = re.sub(r"\b([Pp]erch|[Pp]oich|[Aa]ffinch|[Bb]ench|[Nn]onch|[Ss]icch|[Gg]iacch|[Ff]inch|[Cc]osicch)e'", r"\1é", t)
    t = re.sub(r"\b([Nn]|[Ss])e'(?=\W)", lambda m: m.group(1) + "é", t)  # né, sé
    for v, a in zip("aeiouAEIOU", "àèìòùÀÈÌÒÙ"):
        t = re.sub(rf"(?<=\w){v}'(?=[\s.,;:)\]!?\"-]|$)", a, t)
    t = re.sub(r"\bE'(?=\s)", "È", t)
    return t


def pulisci(righe: list[str]) -> str:
    t = " ".join(r.strip() for r in righe)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^(•|-|\d+\.)\s*", "", t)
    return accenti(t)


def sigla_nucleo(nome: str, usate: set[str]) -> str:
    parole = [p for p in re.findall(r"[A-Za-zÀ-ÿ']+", unicodedata.normalize("NFKD", nome)) if p.lower().strip("'") not in PAROLE_VUOTE]
    base = re.sub(r"[^A-Z]", "", unicodedata.normalize("NFKD", (parole[0] if parole else nome)).upper())[:3] or "NUC"
    s, i = base, 2
    while s in usate:
        s, i = f"{base}{i}", i + 1
    usate.add(s)
    return s


def blocchi(righe: list[str]) -> list[tuple[int, int, str]]:
    """Inizio e fine di ogni disciplina nell'allegato, a partire dai titoli 'PERCHE' SI STUDIA ...'."""
    inizi = [(i, m.group(1).strip()) for i, r in enumerate(righe) if (m := re.match(r"^PERCHE' SI STUDIA (.+)$", r))]
    fine_testo = next(i for i, r in enumerate(righe) if re.match(r"^\(1\) Nel testo si troveranno", r))
    return [(a, inizi[k + 1][0] if k + 1 < len(inizi) else fine_testo, nome) for k, (a, nome) in enumerate(inizi)]


TITOLO = re.compile(r"^\f?(COMPETENZE ATTESE|OBIETTIVI SPECIFICI DI APPRENDIMENTO|CONOSCENZE)\b(.*)$")


def fine_parte(righe: list[str], i: int) -> bool:
    """Vero se alla riga i comincia un testo che non fa più parte della disciplina:
    un titolo centrato in maiuscolo o un titolo di paragrafo isolato tra righe vuote."""
    s = righe[i].strip("\f")
    if re.match(r"^ {6,}[A-Z][A-Z' ]+$", s):
        return True
    t = s.strip()
    prima = righe[i - 1].strip() if i else ""
    dopo = righe[i + 1].strip() if i + 1 < len(righe) else ""
    return bool(t) and not prima and not dopo and len(t) < 80 and not t.endswith((".", ";", ":", ",")) and not t.startswith("•")


def sezioni(righe: list[str]) -> list[tuple[str, str, list[str]]]:
    """Divide un ordine di scuola in sezioni (tipo, periodo, righe)."""
    out, cur = [], None
    for i, r in enumerate(righe):
        if cur and cur[2] and fine_parte(righe, i) and not TITOLO.match(r.strip("\f").strip()):
            cur = None
            continue
        m = TITOLO.match(r.strip("\f").strip())
        if m:
            periodo = "5" if "QUINTA" in m.group(2) else "3" if "TERZA" in m.group(2) else ""
            cur = (m.group(1), periodo, [])
            out.append(cur)
        elif cur:
            cur[2].append(r.rstrip())
    return out


def voci(righe: list[str], senza_pallino: bool = True) -> list[tuple[str | None, str]]:
    """Voci (nucleo, testo).

    Una voce comincia con un rientro (con o senza pallino). Un nucleo tematico è una riga breve,
    senza punto finale, seguita da una voce più rientrata. Nel testo della Gazzetta alcune voci
    hanno perso il pallino e cominciano a margine: le si riconosce perché la voce precedente
    è chiusa da un punto e la riga comincia con la maiuscola.
    """
    righe = [r.replace("\f", "") for r in righe]
    out: list[tuple[str | None, list[str]]] = []
    nucleo, in_titolo = None, False

    def rientro(r: str) -> int:
        return len(r) - len(r.lstrip(" "))

    def seguente(i: int) -> str | None:
        return next((r for r in righe[i + 1:] if r.strip()), None)

    for i, r in enumerate(righe):
        if not r.strip():
            in_titolo = False
            continue
        t, rin = r.strip(), rientro(r)
        nxt = seguente(i)
        nxt_rin = rientro(nxt) if nxt else 0
        nxt_puntato = bool(nxt) and nxt.strip().startswith("•")
        breve = len(t) < 80 and not t.endswith((".", ";", ",")) and "." not in t.rstrip(".") and t[0].isupper()
        if breve and not t.startswith("•") and nxt and nxt_rin > rin and (nxt_puntato or nxt_rin >= 4):
            nucleo, in_titolo = pulisci([t]).rstrip(":"), True
        elif in_titolo and rin in (1, 2, 3) and not out_after(out, nucleo):
            nucleo = pulisci([nucleo, t]).rstrip(":")
        elif rin >= 4 or t.startswith("•"):
            out.append((nucleo, [t]))
            in_titolo = False
        elif senza_pallino and rin == 0 and t[0].isupper() and out and out[-1][1][-1].rstrip().endswith(".") and not in_titolo:
            out.append((nucleo, [t]))
        elif out:
            out[-1][1].append(t)
        in_titolo = in_titolo and rin < 4
    return [(n, pulisci(t)) for n, t in out]


def out_after(out: list, nucleo: str | None) -> bool:
    """Vero se dopo il titolo del nucleo è già iniziata una voce."""
    return bool(out) and out[-1][0] == nucleo


def mappa(disc: tuple, ordine: tuple, secs: list) -> dict:
    did, sigla, nome = disc
    oid, osig, classi = ordine
    pref = f"{sigla}-{osig}"
    codici: dict[str, dict] = {}
    for tipo, periodo, righe in secs:
        vv = voci(righe, senza_pallino=tipo == "OBIETTIVI SPECIFICI DI APPRENDIMENTO")
        if tipo == "COMPETENZE ATTESE":
            for i, (nuc, t) in enumerate(vv, 1):
                codici[f"{pref}.T{i}"] = {"tipo": "traguardo", "testo": t, **({"nucleo": nuc} if nuc else {})}
        elif tipo == "CONOSCENZE":
            for i, (_, t) in enumerate(vv, 1):
                codici[f"{pref}.K{i}"] = {"tipo": "conoscenza", "testo": t}
        else:
            entro = int(periodo) if osig == "P" and periodo else None
            p = f"{pref}{periodo if osig == 'P' else ''}"
            usate: set[str] = set()
            per_nucleo: dict[str, list[str]] = {}
            senza = []
            for nuc, t in vv:
                (per_nucleo.setdefault(nuc, []) if nuc else senza).append(t)
            for nuc, elenco in per_nucleo.items():
                v = {"tipo": "obiettivo", "testo": nuc, "voci": elenco}
                if entro:
                    v["entro_classe"] = entro
                codici[f"{p}.{sigla_nucleo(nuc, usate)}"] = v
            for i, t in enumerate(senza, 1):
                v = {"tipo": "obiettivo", "testo": t}
                if entro:
                    v["entro_classe"] = entro
                codici[f"{p}.O{i}"] = v
    return {"id": f"primo-ciclo-2025/{did}-{oid}", "disciplina": did, "ordine": oid, "classi": classi,
            "prefisso": pref, "testo_ufficiale": True, "riferimento": RIFERIMENTO, "codici": codici}


def main() -> None:
    righe = FONTE.read_text(encoding="utf-8").split("\n")
    scritte = []
    for a, b, titolo in blocchi(righe):
        if titolo not in DISCIPLINE:
            raise SystemExit(f"disciplina non riconosciuta nel testo: {titolo}")
        disc = DISCIPLINE[titolo]
        corpo = righe[a:b]
        # divide per ordine di scuola; latino, seconda lingua e strumento musicale hanno solo la secondaria
        tagli = [(i, ORDINI[r.strip()]) for i, r in enumerate(corpo) if r.strip() in ORDINI]
        if not tagli:
            tagli = [(0, ORDINI["SCUOLA SECONDARIA DI PRIMO GRADO"])]
        for k, (i, ordine) in enumerate(tagli):
            j = tagli[k + 1][0] if k + 1 < len(tagli) else len(corpo)
            m = mappa(disc, ordine, sezioni(corpo[i:j]))
            dest = DEST / f"{disc[0]}-{ordine[0]}.yaml"
            intest = (f"# Mappa curricolare — {disc[2]}, {ordine[0].replace('-', ' ')}\n"
                      f"# Testo ufficiale del DM 9 dicembre 2025, n. 221 (GU n. 21 del 27 gennaio 2026), ricavato\n"
                      f"# automaticamente da curricoli/fonti/dm-221-2025.txt con tools/indicazioni.py: non modificare a mano.\n\n")
            dest.write_text(intest + yaml.dump(m, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")
            scritte.append((dest.name, len(m["codici"])))
    for n, c in scritte:
        print(f"{n}: {c} voci")


if __name__ == "__main__":
    main()
