# Come contribuire

Il modo più semplice è l'**area docenti** (`/admin` del sito): si accede con un account GitHub e ogni contributo diventa una pull request da revisionare. Chi preferisce può lavorare direttamente con Git.

## Che cosa si può proporre

| Contributo | Come |
|---|---|
| Correggere un errore o aggiornare un dato | modifica della variante |
| Nuova variante di un modulo | nuova voce nella raccolta della disciplina |
| Libro per la propria classe | nuova voce in **Libri delle classi** |
| Nuovo modulo o nuova disciplina | segnalazione (issue) ai curatori |

## Regole per le varianti

Le regole complete sono nel [manifesto](MANIFESTO.md). In sintesi:

1. **Licenza**: ogni testo è rilasciato in **CC BY-SA 4.0**. Non si inseriscono brani di testi non liberi, nemmeno brevi: si riformula con parole proprie e si cita la fonte. Si possono invece adattare testi liberi compatibili, come le voci di Wikipedia: si dichiarano nella scheda **Testi di altri riusati** (titolo, indirizzo, autori, licenza, cosa hai cambiato).
2. **Fonti in stile Wikimedia**: ogni dato o affermazione non ovvia ha una nota. Le fonti si dichiarano nella scheda **Fonti** (campi del template *Cita web*: titolo, url, autore, sito, editore, data, data di consultazione) e si richiamano nel testo con `[^identificativo]`. Un dato non si cita a Wikipedia: si cita la fonte originale che la voce riporta, dopo averla letta.
3. **Immagini**: solo CC0, pubblico dominio, CC BY, CC BY-SA (indicata come tale) o opera propria rilasciata in CC BY-SA 4.0, con testo alternativo, autore, licenza e fonte. Massimo 500 KB.
4. **Nome della variante**: minuscole e trattini (`locale-vicenza`). È anche il nome del file.
5. **Metadati completi**: lo schema è in `schema/variante.schema.json`; i codici curricolari vengono dalle mappe in `curricoli/`.
6. **Genealogia**: se la variante nasce da un'altra, indica `deriva_da: disciplina/modulo/variante`.
7. **Un profilo per variante**: base, semplificato, approfondimento, locale, CLIL, laboratorio.
8. **Varianti semplificate**: frasi brevi, una idea per paragrafo, parole chiave in grassetto. Stessi obiettivi della base, meno testo.
9. **Varianti locali**: indica `luogo`. Devono essere un esempio di metodo replicabile altrove.
10. **Moduli interdisciplinari**: aggiungi le altre discipline in `discipline`, dopo quella della cartella.
11. **Testi d'autore**: solo autori morti da più di 70 anni, da edizioni in pubblico dominio (le edizioni critiche sono protette per 20 anni). La traduzione la fai tu, anche partendo da una bozza di traduzione automatica o AI, e la rivedi: indicalo con `assistita_da_ai`. Non copiare traduzioni di altri.
12. **Esercizi**: una sola risposta corretta nelle domande a scelta multipla; per risposte aperte e problemi scrivi sempre la soluzione per il docente.
13. **Pensare alle slide**: titoli `##` brevi, elenchi e tabelle dove servono. Le slide si generano da sole e tengono la prima frase di ogni paragrafo: scrivi frasi d'apertura che reggano da sole.

## Revisione

Non c'è un'approvazione a mano: chi propone è responsabile di ciò che scrive. La pull request si unisce da sola (workflow `pubblica-proposte.yml`) se passa i controlli automatici, tocca solo `manifest/`, `moduli/` o `narrativa/` e aggiunge file nuovi o modifica file di cui sei già autore. Le modifiche a testi di altri restano aperte finché l'autore o un curatore non le accetta. Per cambiare un testo che non è tuo, la strada più semplice è scriverne una nuova versione.

## Con Git

```bash
python tools/componi.py valida
```

Lavora in un branch con nome parlante (`variante/geografia-paesaggio-pianura-locale-vicenza`, `fix/clima-dati-ipcc`). Se aggiungi moduli o codici curricolari, esegui anche `python tools/componi.py cms` e fai commit di `admin/config.yml`.
