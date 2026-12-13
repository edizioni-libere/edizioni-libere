# Narrativa a più mani

Ogni cartella qui dentro è un'opera (romanzo, racconti, teatro…) scritta da più autori.

```
narrativa/<opera>/opera.yaml                 titolo, descrizione, genere, curatori, stato
narrativa/<opera>/capitoli/NN--<stesura>.md  un capitolo in una sua stesura
narrativa/<opera>/immagini/                  illustrazioni (facoltative)
```

- Lo stesso capitolo può avere più stesure, per esempio `03--anna.md` e `03--marco.md`.
- L'edizione principale usa la stesura con `principale: true` (la scelgono i curatori); se manca, la prima scritta.
- Altre edizioni si dichiarano in `opera.yaml`:

```yaml
edizioni:
  - id: scuola-2027
    titolo: Edizione per la scuola, 2027
    versione: <commit>        # facoltativo: fissa il testo a quel giorno
    capitoli: {"03": marco}   # stesure diverse da quelle dell'edizione principale
```

Testi in CC BY-SA 4.0. Le opere si propongono dall'area docenti (Opere di narrativa) e si costruiscono con
`python tools/narrativa.py componi`.
