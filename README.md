# Edizioni Libere — libri di testo liberi, scritti e composti dai docenti

**Edizioni Libere** è una piattaforma FOSS per scrivere, condividere e comporre libri di testo open access per più discipline, ordini di scuola e classi. Leggi il [manifesto](MANIFESTO.md).

Ogni argomento è un **modulo** che esiste in più **varianti**: base, semplificata, approfondimento, locale, CLIL, laboratorio. Ogni docente compone l'**edizione** della propria classe scegliendo le varianti che le servono. Chi scrive una variante migliore la restituisce al catalogo comune.

Il primo catalogo è la **geografia della secondaria di primo grado**. Il sito è **[edizionilibere.eu](https://edizionilibere.eu)**, allineato alle Indicazioni nazionali 2025 (DM 9 dicembre 2025, n. 221).

Tutti i testi sono in **CC BY-SA 4.0**, la licenza di Wikipedia. Il codice è **MIT**.

---

## Che cosa produce ogni libro

| Formato | Dove | Note |
|---|---|---|
| Sito web | `libri/<id>/` | con il pannello **Aa Lettura**: carattere ad alta leggibilità o per la dislessia, dimensione, spaziatura, contrasto, lettura ad alta voce |
| PDF del libro | `scarica/libro.pdf` | reso con Typst, carattere Atkinson Hyperlegible |
| PDF ad alta leggibilità | `scarica/libro-alta-leggibilita.pdf` | corpo 14 pt, interlinea ampia, testo non giustificato |
| EPUB | `scarica/libro.epub` | per lettori di ebook |
| Per ogni capitolo | `scarica/NN-...` | PDF, PDF ad alta leggibilità, slide web (reveal.js) e PowerPoint modificabile |

Le **slide** si generano da sole dal capitolo: restano titoli, elenchi, tabelle, immagini e riquadri; i paragrafi si riducono alla prima frase; le fonti e la licenza vanno nelle ultime slide. Il PowerPoint si apre anche con LibreOffice Impress e Google Presentazioni, e il docente lo adatta come vuole.

## Come funziona

| Pezzo | Dove | A che cosa serve |
|---|---|---|
| Catalogo dei moduli | `moduli/<disciplina>/<modulo>/varianti/*.md` | i testi, in Markdown con metadati |
| Immagini | `moduli/<disciplina>/<modulo>/immagini/` | figure del modulo, con crediti obbligatori |
| Mappe curricolari | `curricoli/<ciclo>/<disciplina>-<ordine>.yaml` | traguardi, obiettivi e conoscenze codificati (es. `GEO-S1.T3`) |
| Indice | `curricoli/indice.yaml` | discipline e ordini di scuola gestiti |
| Libri delle classi | `manifest/*.yaml` | la "ricetta": moduli, varianti, ordine, mappa curricolare |
| Motore | `tools/componi.py` | valida tutto, genera libri, PDF, slide, catalogo e CMS |
| Stile e accessibilità | `stile/` | caratteri liberi, pannello di lettura, stile delle slide |
| Area docenti | `admin/` | editor web (Decap CMS): si scrive senza usare Git |
| Compositore | `compositore/` | pagina per comporre un libro e copiarne il manifest |

### Varianti, branch e pull request

Le varianti sono **file**, non branch: devono convivere per sempre. I branch servono solo per i lavori in corso.

| Concetto Git | Uso in Edizioni Libere |
|---|---|
| file in `varianti/` | le varianti permanenti di un modulo |
| branch / fork | lavoro in corso di un docente (il CMS li crea da solo) |
| pull request | proposta di una variante o di un libro, con revisione |
| `CODEOWNERS` | curatori, per disciplina (per le modifiche ai testi di altri) |
| tag (`v2026.1`) | versione stabile del catalogo per un anno scolastico |
| `deriva_da` | da quale variante nasce un testo |

## Oltre ai capitoli: approfondimenti, testi d'autore, esercizi

Ogni modulo può avere, accanto alle varianti, tre cartelle di contenuti che il docente aggancia ai capitoli nel manifest:

| Cartella | Che cos'è | Nel libro | Altre uscite |
|---|---|---|---|
| `approfondimenti/` | box tematici (con `tema` e `collocazione`) | riquadro dopo una sezione scelta o in «Per saperne di più» | scheda PDF da stampare, slide |
| `testi/` | testi d'autore in pubblico dominio, con traduzione originale | originale e traduzione affiancati | scheda PDF, slide a due colonne; anche come capitolo di un'antologia |
| `esercizi/` | scelta multipla, vero/falso, completamento, risposta aperta, problema | sezione «Esercizi»; sul sito le domande chiuse si correggono da sole | eserciziario PDF, eserciziario con soluzioni, file GIFT per Moodle |

```yaml
parti:
  - titolo: Gli strumenti del geografo
    moduli:
      - modulo: geografia/orientamento-carte
        variante: base
        testi: [cesare-gallia]
        approfondimenti: []
        esercizi: tutti          # oppure un elenco di nomi
      - testo: geografia/orientamento-carte/cesare-gallia   # un testo come capitolo (antologie)
soluzioni_nel_libro: false       # true: soluzioni a scomparsa nel sito
```

**Testi d'autore**: si pubblicano solo autori morti da più di 70 anni (la piattaforma controlla l'anno di morte), da edizioni in pubblico dominio. Le traduzioni le fa chi scrive la scheda, anche con l'aiuto di strumenti automatici, e le firma: non si copiano traduzioni altrui. Dettagli nel [manifesto](MANIFESTO.md).

**Formule**: si scrivono in LaTeX, `$...$` nella riga e `$$...$$` a parte. Funzionano nel sito, nei PDF, nelle slide e nel PowerPoint (come equazioni modificabili); l'area docenti le mostra nell'anteprima.

## Fonti in stile Wikimedia

Ogni variante dichiara le sue fonti nei metadati, con i campi del template *Cita web* di Wikipedia (`titolo`, `url`, `autore`, `sito`, `editore`, `data`, `accesso`, `lingua`), e le richiama nel testo con `[^identificativo]`:

```yaml
fonti:
  - id: ipcc-2023
    tipo: web
    autore: IPCC
    titolo: "Climate Change 2023: Synthesis Report. Summary for Policymakers"
    url: https://www.ipcc.ch/report/ar6/syr/summary-for-policymakers/
    sito: ipcc.ch
    editore: Intergovernmental Panel on Climate Change
    data: "2023"
    accesso: "2026-12-13"
    lingua: en
```

Il motore numera le note e le scrive come su Wikipedia. Una nota senza fonte o una fonte non richiamata bloccano la pubblicazione; un sito senza data di consultazione anche.

## Per i docenti

1. Crea un account GitHub gratuito.
2. Apri l'**area docenti** (`/admin` del sito) e accedi con GitHub.
3. Scrivi una nuova variante o un nuovo libro con i moduli del CMS. Immagini e fonti hanno le loro schede.
4. Quando è pronta, imposta lo stato su «In revisione»: diventa una pull request.
5. Il workflow `pubblica-proposte.yml` la controlla e, se passa, la pubblica da solo. Chi propone ne è responsabile.

## Per chi gestisce il progetto

```bash
pip install pyyaml jsonschema cairosvg markdown pillow quarto-cli
python tools/componi.py valida      # curricoli, moduli, varianti, fonti, immagini, libri
python tools/componi.py cms         # rigenera admin/config.yml dopo nuove discipline, moduli o codici
python tools/componi.py catalogo    # aggiorna il compositore web
python tools/componi.py libro manifest/*.yaml
python tools/sito.py                # sito pubblico in sito/: pagina iniziale, libri, compositore, manifesto
```

I PDF si generano con Typst, incluso in Quarto: non serve installare LaTeX. La messa in linea (GitHub Pages + login dell'area docenti) è in [docs/messa-in-linea.md](docs/messa-in-linea.md).

### Aggiungere una disciplina

1. Una voce in `curricoli/indice.yaml`.
2. Una mappa in `curricoli/` con un prefisso proprio (es. `STO-S1`), dopo averla confrontata con il testo ufficiale.
3. Una cartella `moduli/<disciplina>/` con il primo modulo (`modulo.yaml` + `varianti/base.md`).
4. I revisori in `.github/CODEOWNERS`.
5. `python tools/componi.py cms`: l'area docenti mostra la nuova raccolta.

## Riferimenti normativi

- **DM 9 dicembre 2025, n. 221**, Indicazioni nazionali per il curricolo della scuola dell'infanzia e del primo ciclo d'istruzione (GU Serie Generale n. 21 del 27/01/2026). Applicazione graduale dalle classi prime nell'a.s. 2026/27.
- Le mappe in `curricoli/` contengono **sintesi parafrasate** con codici del progetto: per i documenti ufficiali fa fede il testo in Gazzetta.
- Sull'uso di materiali prodotti dalle scuole al posto o accanto ai libri adottati: legge 128/2013, art. 6, e nota MIUR prot. 2581 del 9 aprile 2014. Da verificare con la scuola caso per caso.

## Licenze

Testi **CC BY-SA 4.0**, codice **MIT**, caratteri **SIL OFL 1.1**. Dettagli in [LICENSE.md](LICENSE.md).

## DOI con Zenodo

Il workflow deposita su Zenodo i libri nuovi o cambiati e ne prenota il DOI prima di comporli, così il DOI compare nel libro.
Per attivarlo:

1. crea un account su [zenodo.org](https://zenodo.org) (si entra anche con GitHub) e un token personale con i permessi `deposit:write` e `deposit:actions`;
2. in GitHub, *Settings → Secrets and variables → Actions*, aggiungi il secret `ZENODO_TOKEN`;
3. facoltativo: la variabile `ZENODO_COMMUNITY` con l'identificativo di una community Zenodo «Edizioni Libere»; per le prove la variabile `ZENODO_URL=https://sandbox.zenodo.org` (con un token del sandbox).

Senza il secret non succede nulla. I libri con `doi: false` sono esclusi. Lo stato dei depositi è solo su Zenodo.

## Narrativa

`narrativa/` contiene le opere scritte a più mani: vedi [narrativa/README.md](narrativa/README.md). Si compongono con
`python tools/narrativa.py componi`.
