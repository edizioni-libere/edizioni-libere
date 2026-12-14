#!/usr/bin/env python3
"""Pubblica da sola una proposta (pull request) dei docenti, se passa i controlli.

Uso (dal workflow .github/workflows/pubblica-proposte.yml):  python tools/proposte.py <numero>

Regole:
  1. la proposta tocca solo manifest/, moduli/ e narrativa/;
  2. ogni file è nuovo, oppure chi propone ha già scritto quel file (è tra gli autori dei suoi commit);
  3. con i file della proposta, catalogo, libri e narrativa passano la validazione.
Se tutto va bene la proposta viene unita al ramo principale e il sito si ricostruisce.
Altrimenti resta aperta con un commento che spiega perché.

Il codice eseguito è sempre quello del ramo principale; dalla proposta si copiano solo file di dati.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from urllib.parse import quote
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = os.environ.get("GITHUB_REPOSITORY", "edizioni-libere/edizioni-libere")
CARTELLE = ("manifest/", "moduli/", "narrativa/")
MAX_BYTE = 1_000_000


def gh(*args: str, dati: dict | None = None) -> object:
    cmd = ["gh", "api", *args]
    if dati is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=json.dumps(dati) if dati is not None else None,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh api {' '.join(args)}: {r.stderr.strip()}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def commenta(n: int, testo: str) -> None:
    gh(f"repos/{REPO}/issues/{n}/comments", "-X", "POST", dati={"body": testo})


def autori_del_file(percorso: str) -> set[str]:
    commit = gh(f"repos/{REPO}/commits?path={quote(percorso)}&per_page=100")
    return {(c.get("author") or {}).get("login") for c in commit} - {None}


def main(n: int) -> int:
    pr = gh(f"repos/{REPO}/pulls/{n}")
    if pr.get("state") != "open" or pr.get("draft"):
        return 0
    etichette = {l["name"] for l in pr.get("labels", [])}
    if "decap-cms/draft" in etichette:  # bozza dell'area docenti: non ancora inviata
        print("Bozza dell'area docenti: niente da fare.")
        return 0
    chi = pr["user"]["login"]
    testa_repo, testa_sha = pr["head"]["repo"]["full_name"], pr["head"]["sha"]
    file = gh(f"repos/{REPO}/pulls/{n}/files?per_page=100")

    fuori, altrui = [], []
    for f in file:
        nome = f["filename"]
        if not nome.startswith(CARTELLE) or ".." in nome:
            fuori.append(nome)
        elif f["status"] in ("modified", "removed", "renamed") and chi not in autori_del_file(f.get("previous_filename") or nome):
            altrui.append(nome)
    if fuori:
        commenta(n, "Questa proposta tocca file fuori da libri, catalogo e narrativa:\n\n"
                 + "\n".join(f"- `{x}`" for x in fuori)
                 + "\n\nResta aperta: la controlla a mano chi cura il progetto.")
        return 0
    if altrui:
        commenta(n, "Questa proposta modifica testi scritti da altri:\n\n" + "\n".join(f"- `{x}`" for x in altrui)
                 + "\n\nResta aperta finché l'autore o un curatore non la accetta. "
                 "Se vuoi una tua versione dello stesso argomento, creane una nuova: si pubblica subito.")
        return 0

    # si applicano i file della proposta alla copia del ramo principale e si valida
    for f in file:
        nome = f["filename"]
        if f["status"] == "renamed" and f.get("previous_filename"):
            (ROOT / f["previous_filename"]).unlink(missing_ok=True)
        if f["status"] == "removed":
            (ROOT / nome).unlink(missing_ok=True)
            continue
        c = gh(f"repos/{testa_repo}/contents/{quote(nome)}?ref={testa_sha}")
        dati = base64.b64decode(c["content"]) if c.get("encoding") == "base64" else b""
        if c.get("size", 0) > MAX_BYTE or not dati and c.get("size", 0):
            commenta(n, f"Il file `{nome}` è troppo grande (più di 1 MB). Riduci le immagini e riprova.")
            return 0
        dest = ROOT / nome
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(dati)

    esiti = []
    for cmd in (["python", "tools/componi.py", "valida"], ["python", "tools/narrativa.py", "valida"]):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        esiti.append((r.returncode, (r.stdout + r.stderr).strip()))
    if any(code for code, _ in esiti):
        errori = "\n".join(t for code, t in esiti if code)
        commenta(n, "La proposta non passa i controlli automatici, quindi non è stata pubblicata.\n\n"
                 f"```\n{errori[-3500:]}\n```\n\nCorreggi i punti segnalati: la proposta si ricontrolla da sola.")
        return 0

    try:
        unisci(n, pr, chi, testa_sha)
    except RuntimeError as e:
        commenta(n, f"La proposta passa i controlli ma non si è potuta pubblicare in automatico ({e}). "
                 "Di solito succede quando nel frattempo qualcuno ha cambiato gli stessi file: la controlla a mano chi cura il progetto.")
        return 0
    libri = [f["filename"] for f in file if f["filename"].startswith("manifest/") and f["status"] != "removed"]
    dove = ""
    if libri:
        import yaml
        ids = [(yaml.safe_load((ROOT / l).read_text(encoding="utf-8")) or {}).get("id") for l in libri]
        dove = "\n\nTra pochi minuti il libro è online:\n" + "\n".join(f"- https://edizionilibere.eu/libri/{i}/" for i in ids if i)
    commenta(n, "Pubblicata. Il sito si sta aggiornando e sarà pronto in pochi minuti." + dove)
    return 0


def unisci(n: int, pr: dict, chi: str, testa_sha: str) -> None:
    gh(f"repos/{REPO}/pulls/{n}/merge", "-X", "PUT",
       dati={"merge_method": "squash", "sha": testa_sha,
             "commit_title": f"{pr['title']} (#{n})",
             "commit_message": f"Pubblicata automaticamente. Proposta di @{chi}, che ne è responsabile."})
    # un'unione fatta dal workflow non fa ripartire la costruzione del sito: la si avvia a mano
    gh(f"repos/{REPO}/actions/workflows/libri.yml/dispatches", "-X", "POST", dati={"ref": "main"})


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1])))
