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

1. **Nome della variante**: minuscole e trattini (`locale-vicenza`). È anche il nome del file.
2. **Metadati completi**: lo schema è in `schema/variante.schema.json`; i codici curricolari vengono dalle mappe in `curricoli/`.
3. **Genealogia**: se la variante nasce da un'altra, indica `deriva_da: disciplina/modulo/variante`.
4. **Un profilo per variante**: base, semplificato, approfondimento, locale, CLIL, laboratorio.
5. **Varianti semplificate**: frasi brevi, una idea per paragrafo, parole chiave in grassetto. Stessi obiettivi della base, meno testo.
6. **Varianti locali**: indica `luogo`. Devono essere un esempio di metodo replicabile altrove.
7. **Moduli interdisciplinari**: aggiungi le altre discipline in `discipline`, dopo quella della cartella.
8. **Fonti**: dati e fatti verificabili, citando l'ente che li pubblica (ISTAT, ISPRA, ARPA, Copernicus, IGM...).
9. **Immagini**: solo con licenza compatibile e crediti completi (testo alternativo, autore, licenza, fonte); massimo 500 KB.
10. **Licenza**: contribuendo accetti di rilasciare il testo in CC BY-SA 4.0.

## Revisione

La pull request viene unita quando i controlli automatici passano e un revisore della disciplina (vedi `.github/CODEOWNERS`) ha controllato contenuto e livello.

## Con Git

```bash
python tools/componi.py valida
```

Lavora in un branch con nome parlante (`variante/geografia-paesaggio-pianura-locale-vicenza`, `fix/clima-dati-ipcc`). Se aggiungi moduli o codici curricolari, esegui anche `python tools/componi.py cms` e fai commit di `admin/config.yml`.
