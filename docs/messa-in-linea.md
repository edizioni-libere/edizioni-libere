# Messa in linea

Tutto vive su GitHub (repository + GitHub Pages). Fuori da GitHub c'è solo un piccolo servizio di login per l'area docenti, ospitato gratuitamente come Worker Cloudflare. Non serve un dominio.

Nei comandi e nei file sostituisci `edizioni-libere` con il nome reale dell'organizzazione.

## 1. GitHub

1. Crea un'**organizzazione** gratuita (es. `edizioni-libere`) e, dentro, un repository **pubblico** vuoto `edizioni-libere`.
2. Carica il progetto:

   ```bash
   cd edizioni-libere
   git remote add origin https://github.com/edizioni-libere/edizioni-libere.git
   git push -u origin main --tags
   ```

3. **Settings → Pages** → *Source*: **GitHub Actions**. Al primo push il sito va in linea su `https://edizioni-libere.github.io/edizioni-libere/`.
4. **Settings → Rules → New branch ruleset** su `main`:
   - Require a pull request before merging, 1 approvazione, *Require review from Code Owners*;
   - Require status checks to pass: `libri`.
5. **Teams**: crea `curatori` e `revisori-geografia`, aggiungi le persone, poi correggi i nomi in `.github/CODEOWNERS` se diversi.

## 2. Cloudflare (login dell'area docenti)

1. Crea un account gratuito su cloudflare.com.
2. Dal repository `sveltia/sveltia-cms-auth` su GitHub, segui il README per pubblicarlo come **Worker**. Annota l'indirizzo, del tipo `https://sveltia-cms-auth.<account>.workers.dev`.

## 3. OAuth App su GitHub

1. Impostazioni dell'organizzazione → **Developer settings → OAuth Apps → New OAuth App**.
2. *Homepage URL*: `https://edizioni-libere.github.io/edizioni-libere/`
3. *Authorization callback URL*: `<indirizzo del Worker>/callback`
4. Copia il **Client ID** e genera un **Client secret**.

## 4. Collegare Worker e GitHub

Nel Worker, **Settings → Variables and Secrets**:

| Nome | Valore |
|---|---|
| `GITHUB_CLIENT_ID` | il Client ID |
| `GITHUB_CLIENT_SECRET` | il Client secret (tipo *Secret*) |
| `ALLOWED_DOMAINS` | `edizioni-libere.github.io` |

## 5. Configurare l'area docenti

In `admin/config.base.yml` sostituisci i valori segnati `DA CAMBIARE` (repository, `base_url` del Worker, indirizzi del sito), poi:

```bash
python tools/componi.py cms
git commit -am "Configura l'area docenti" && git push
```

L'area docenti è su `https://edizioni-libere.github.io/edizioni-libere/admin/`.

## Prova in locale (senza GitHub)

```bash
npx decap-server            # nella cartella del repository, porta 8081
python -m http.server 8080  # in un altro terminale
```

Per la prova locale `admin/index.html` carica Decap da unpkg; apri `http://localhost:8080/admin/` e scegli l'accesso locale. In locale il flusso con pull request non è attivo: le modifiche vanno direttamente sui file.
