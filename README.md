# Innesti — libri scolastici aperti e componibili

**Innesti** è una piattaforma per scrivere, condividere e comporre libri di testo open access per più discipline, ordini di scuola e classi.

Ogni argomento è un **modulo** che esiste in più **varianti**: base, semplificata, approfondimento, locale, CLIL, laboratorio. Ogni docente **innesta** sul percorso della propria classe le varianti che gli servono e ottiene il libro in versione web, PDF ed EPUB. Chi scrive una variante migliore la restituisce al catalogo comune.

Il primo catalogo è la **geografia della secondaria di primo grado**, allineato alle Indicazioni nazionali 2025 (DM 9 dicembre 2025, n. 221).

---

## Come funziona

| Pezzo | Dove | A che cosa serve |
|---|---|---|
| Catalogo dei moduli | `moduli/<disciplina>/<modulo>/varianti/*.md` | i testi, in Markdown con metadati |
| Immagini | `moduli/<disciplina>/<modulo>/immagini/` | figure del modulo, con crediti obbligatori |
| Mappe curricolari | `curricoli/<ciclo>/<disciplina>-<ordine>.yaml` | traguardi, obiettivi e conoscenze codificati (es. `GEO-S1.T3`) |
| Indice | `curricoli/indice.yaml` | discipline e ordini di scuola gestiti |
| Libri delle classi | `manifest/*.yaml` | la "ricetta": moduli, varianti, ordine, mappa curricolare |
| Motore | `tools/componi.py` | valida tutto, genera i libri con Quarto, il catalogo e il CMS |
| Area docenti | `admin/` | editor web (Decap CMS): si scrive senza usare Git |
| Compositore | `compositore/` | pagina per comporre un libro e copiarne il manifest |

### Varianti, branch e pull request

Le varianti sono **file**, non branch: devono convivere per sempre. I branch servono solo per i lavori in corso.

| Concetto Git | Uso in Innesti |
|---|---|
| file in `varianti/` | le varianti permanenti di un modulo |
| branch / fork | lavoro in corso di un docente (il CMS li crea da solo) |
| pull request | proposta di una variante o di un libro, con revisione |
| `CODEOWNERS` | chi approva, per disciplina |
| tag (`v2026.1`) | versione stabile del catalogo per un anno scolastico |
| `deriva_da` | da quale variante nasce un testo |

## Per i docenti

1. Crea un account GitHub gratuito.
2. Apri l'**area docenti** (`/admin` del sito) e accedi con GitHub.
3. Scrivi una nuova variante o un nuovo libro con i moduli del CMS. Le immagini si caricano nella voce **Immagini e crediti**.
4. Quando è pronta, segnala la voce come pronta per la revisione: diventa una pull request.
5. Un revisore della disciplina approva, e il libro viene rigenerato e pubblicato.

## Per chi gestisce il progetto

```bash
pip install pyyaml jsonschema quarto-cli
python tools/componi.py valida      # curricoli, moduli, varianti, immagini, libri
python tools/componi.py cms         # rigenera admin/config.yml dopo nuove discipline, moduli o codici
python tools/componi.py catalogo    # aggiorna il compositore web
python tools/componi.py libro manifest/*.yaml
```

La messa in linea (GitHub Pages + login dell'area docenti) è descritta in [docs/messa-in-linea.md](docs/messa-in-linea.md).

### Aggiungere una disciplina

1. Una voce in `curricoli/indice.yaml`.
2. Una mappa in `curricoli/` con un prefisso proprio (es. `STO-S1`), dopo averla confrontata con il testo ufficiale.
3. Una cartella `moduli/<disciplina>/` con il primo modulo (`modulo.yaml` + `varianti/base.md`).
4. I revisori in `.github/CODEOWNERS`.
5. `python tools/componi.py cms`: l'area docenti mostra la nuova raccolta.

### Regole sulle immagini

- Formati SVG, WebP, PNG o JPG, massimo 500 KB.
- Ogni file in `immagini/` deve avere nei metadati di almeno una variante: testo alternativo, autore, licenza (CC0, pubblico dominio, CC BY, CC BY-SA o opera propria in CC BY-SA) e fonte.
- I controlli automatici bloccano la pull request se manca qualcosa. I crediti finiscono da soli nella pagina "Fonti e licenze" del libro.

## Riferimenti normativi

- **DM 9 dicembre 2025, n. 221**, Indicazioni nazionali per il curricolo della scuola dell'infanzia e del primo ciclo d'istruzione (GU Serie Generale n. 21 del 27/01/2026). Applicazione graduale dalle classi prime nell'a.s. 2026/27.
- Le mappe in `curricoli/` contengono **sintesi parafrasate** con codici del progetto: per i documenti ufficiali fa fede il testo in Gazzetta.
- Sull'uso di materiali prodotti dalle scuole al posto o accanto ai libri adottati: legge 128/2013, art. 6, e nota MIUR prot. 2581 del 9 aprile 2014. Da verificare con la scuola caso per caso.

## Licenze

Contenuti **CC BY-SA 4.0**, codice **MIT**. Dettagli in [LICENSE.md](LICENSE.md).
