# Come contribuire

## Tipi di contributo

| Contributo | Come |
|---|---|
| Correggere un errore o un dato | pull request sul file della variante |
| Nuova variante di un modulo esistente | nuovo file in `moduli/<modulo>/varianti/`, aggiornare `varianti:` in `modulo.yaml` |
| Nuovo modulo | nuova cartella con `modulo.yaml` e almeno la variante `base.md` |
| Segnalare un problema | apri una issue |

## Regole per le varianti

1. **Nome del file = identificativo** della variante: minuscole e trattini (`locale-vicenza.md`).
2. **Metadati completi**, secondo `schema/modulo.schema.json`. I codici `traguardi`, `obiettivi` e `conoscenze` vengono da `curricolo/indicazioni-2025.yaml`.
3. **Dichiara la genealogia**: se la variante nasce da un'altra, indica `deriva_da: modulo/variante`.
4. **Una variante, un profilo**: `base`, `semplificato`, `approfondimento`, `locale`, `clil`, `laboratorio`.
5. **Varianti semplificate**: frasi brevi, una idea per paragrafo, parole chiave in grassetto, niente subordinate lunghe. Stessi obiettivi della base, meno testo.
6. **Varianti locali**: indica `luogo`. Devono essere un esempio di metodo replicabile altrove, non solo informazioni sul posto.
7. **Fonti**: dati e fatti verificabili, con l'ente che li pubblica (ISTAT, ISPRA, ARPA, Copernicus, IGM...). Niente immagini senza licenza compatibile.
8. **Licenza**: contribuendo accetti di rilasciare il testo in CC BY-SA 4.0.

## Prima della pull request

```bash
python tools/componi.py valida
```

La pull request viene accettata quando la validazione passa e almeno un revisore (docente o geografo) ha controllato contenuto e livello.

## Branch e versioni

- `main` contiene il catalogo stabile.
- Lavora in un branch con nome parlante: `variante/paesaggio-pianura-locale-vicenza`, `fix/clima-dati-ipcc`.
- A inizio anno scolastico si crea un tag (`v2026.1`): i manifest possono fissarsi a quella versione.
