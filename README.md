# Libro aperto di geografia

Un libro di geografia per la scuola secondaria di primo grado, **open access** e **componibile**.
Ogni argomento esiste in più **varianti** (base, semplificata, approfondimento, locale, CLIL, laboratorio).
Ogni docente compone il **proprio libro** scegliendo moduli, varianti e ordine, e ne ottiene una versione web, PDF ed EPUB.
Il progetto è gestito con Git: ogni modifica è tracciata, ogni contributo è attribuito, ogni libro è riproducibile.

I contenuti sono allineati alle **Indicazioni nazionali 2025** (DM 9 dicembre 2025, n. 221), che si applicano dalle classi prime nell'a.s. 2026/27.

---

## L'idea in tre righe

1. **Moduli atomici**: un argomento = una cartella. Dentro ci sono le varianti, ognuna in un file Markdown con metadati.
2. **Il libro è una ricetta**: un file *manifest* elenca quali moduli, in quale variante e in quale ordine. Il docente non tocca i testi del catalogo.
3. **Fork e pull request**: chi vuole scrivere una variante nuova la crea nel proprio fork. Se è buona, la propone al catalogo comune.

```
moduli/                      catalogo condiviso
  paesaggio-pianura/
    modulo.yaml              metadati comuni del modulo
    varianti/
      base.md                versione di riferimento
      approfondimento.md     transcalarità e fonti statistiche
      locale-padova.md       caso di studio sul territorio
manifest/                    ricette dei libri
  esempi/prima-padova.yaml
curricolo/
  indicazioni-2025.yaml      traguardi, obiettivi e conoscenze codificati (T1–T4, ORI…ORG, K1–K7)
tools/componi.py             valida il catalogo e compone i libri
compositore/                 interfaccia web per comporre il libro senza usare Git
```

## Perché le varianti sono file e non branch

I branch di Git servono per lavori **temporanei** che prima o poi rientrano nel ramo principale. Le varianti didattiche invece devono **convivere per sempre**. Se le tenessimo in branch paralleli, ogni correzione (un refuso, un dato aggiornato) andrebbe riportata a mano in ciascun branch, e nel giro di un anno divergerebbero.

Per questo:

| Concetto Git | Uso nel progetto |
|---|---|
| **file** in `varianti/` | le varianti permanenti di un argomento |
| **branch** | lavori in corso: una nuova variante, una revisione, un aggiornamento alle Indicazioni |
| **fork** | lo spazio di un docente o di una scuola |
| **pull request** | proporre una variante o una correzione al catalogo comune, con revisione |
| **tag** (`v2026.1`) | versione stabile del catalogo per un anno scolastico |
| `deriva_da` nei metadati | la "genealogia" della variante: da quale testo nasce |

Un manifest può fissare la versione del catalogo (tag): il libro di una classe resta identico per tutto l'anno anche se il catalogo evolve.

## Per i docenti

**Senza Git**: apri il compositore web, scegli moduli e varianti, scarica il file `.yaml`. Chi gestisce il repository genera il libro.

**Con Git** (o con l'editor web di GitHub/GitLab):

1. Fai un fork del repository.
2. Copia un esempio da `manifest/esempi/` e modificalo.
3. Se vuoi un capitolo tuo, scrivilo in un file Markdown accanto al manifest e richiamalo con `file:` (vedi `terza-clil-laboratorio.yaml`).
4. Al push, l'automazione genera il libro e lo pubblica.

Il libro generato contiene sempre una pagina **Fonti e licenze** con l'attribuzione di ogni capitolo e la copertura dei traguardi delle Indicazioni nazionali.

## Per chi sviluppa

```bash
pip install pyyaml jsonschema
python tools/componi.py valida                          # controlla metadati, codici curricolari, prerequisiti
python tools/componi.py catalogo                        # aggiorna compositore/catalogo.json
python tools/componi.py libro manifest/esempi/prima-padova.yaml   # genera build/prima-padova/ e lo rende con Quarto
```

Serve [Quarto](https://quarto.org) per generare HTML, PDF ed EPUB (`pip install quarto-cli` è il modo più rapido).

## Il catalogo oggi (prototipo)

| Modulo | Varianti | Traguardi |
|---|---|---|
| Orientarsi e leggere le carte | base · semplificata · clil-en | T1 |
| Il paesaggio di pianura | base · approfondimento · locale-padova | T1, T2, T3 |
| Il clima che cambia | base · semplificata · laboratorio-dati | T1, T3 |

## Riferimenti normativi

- **DM 9 dicembre 2025, n. 221**, *Regolamento recante Indicazioni nazionali per il curricolo della scuola dell'infanzia e del primo ciclo d'istruzione*, GU Serie Generale n. 21 del 27/01/2026.
- Applicazione graduale dalle classi prime nell'a.s. 2026/27. Le Indicazioni 2012 (DM 254/2012) valgono per le classi già avviate e cessano per la secondaria di primo grado dall'a.s. 2028/29.
- `curricolo/indicazioni-2025.yaml` contiene **sintesi parafrasate** con codici del progetto: per i documenti ufficiali di programmazione fa fede il testo in Gazzetta.

## Licenze

Contenuti: **CC BY-SA 4.0**. Codice: **MIT**. Dettagli in [LICENSE.md](LICENSE.md).
