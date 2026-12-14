# Messa in linea su edizionilibere.eu

Tutto gira su **GitHub**: il repository contiene i testi, GitHub Actions genera i libri a ogni modifica, GitHub Pages pubblica il sito su **edizionilibere.eu**. Fuori da GitHub ci sono solo il dominio (presso il registrar) e il piccolo servizio di login dell'area docenti (Worker Cloudflare, gratuito).

Nei passaggi sostituisci `edizioni-libere` con il nome reale dell'organizzazione GitHub, se diverso.

## 1. Organizzazione e repository su GitHub

1. Crea l'**organizzazione** gratuita `edizioni-libere` e, dentro, un repository **pubblico** vuoto `edizioni-libere`.
2. Dal tuo computer, nella cartella del progetto:

   ```bash
   git remote add origin https://github.com/edizioni-libere/edizioni-libere.git
   git push -u origin main --tags
   ```

3. **Settings → Pages** → *Source*: **GitHub Actions**. Al primo push l'automazione genera e pubblica il sito (prima su `edizioni-libere.github.io/edizioni-libere/`).
4. **Settings → Actions → General → Workflow permissions**: *Read and write permissions*, così il workflow `pubblica-proposte.yml` può pubblicare le proposte. Non impostare regole su `main` che chiedano approvazioni a mano: bloccherebbero la pubblicazione automatica.
5. **Teams** dell'organizzazione: `curatori` (decidono sulle modifiche ai testi di altri e sui file tecnici).

## 2. Dominio edizionilibere.eu

L'ordine conta: prima si verifica il dominio su GitHub, poi si toccano i DNS.

1. **Verifica il dominio** — impostazioni dell'organizzazione → **Pages** → *Add a domain* → `edizionilibere.eu`. GitHub mostra un record **TXT** da aggiungere nei DNS del registrar; aggiungilo e premi *Verify*. Così nessun altro può pubblicare su sottodomini di edizionilibere.eu.
2. **Collega il dominio al sito** — nel repository, **Settings → Pages → Custom domain**: `edizionilibere.eu`, *Save*. (L'automazione scrive anche il file `CNAME` nel sito.)
3. **Record DNS** presso il registrar:

   | Tipo | Nome | Valore |
   |---|---|---|
   | A | @ | 185.199.108.153 |
   | A | @ | 185.199.109.153 |
   | A | @ | 185.199.110.153 |
   | A | @ | 185.199.111.153 |
   | AAAA | @ | 2606:50c0:8000::153 |
   | AAAA | @ | 2606:50c0:8001::153 |
   | AAAA | @ | 2606:50c0:8002::153 |
   | AAAA | @ | 2606:50c0:8003::153 |
   | CNAME | www | edizioni-libere.github.io. |

   Togli eventuali record A, AAAA o CNAME già presenti su `@` e `www` (pagine di parcheggio del registrar).
4. Quando GitHub segnala che il DNS è corretto (può volerci fino a 24 ore), spunta **Enforce HTTPS**.

## 3. Login dell'area docenti (Cloudflare)

1. Crea un account gratuito su cloudflare.com.
2. Dal repository `sveltia/sveltia-cms-auth` su GitHub, segui il README per pubblicarlo come **Worker**. Annota l'indirizzo, tipo `https://sveltia-cms-auth.<account>.workers.dev`.
3. Impostazioni dell'organizzazione GitHub → **Developer settings → OAuth Apps → New OAuth App**:
   - *Homepage URL*: `https://edizionilibere.eu/`
   - *Authorization callback URL*: `<indirizzo del Worker>/callback`
   - copia il **Client ID** e genera un **Client secret**.
4. Nel Worker, **Settings → Variables and Secrets**:

   | Nome | Valore |
   |---|---|
   | `GITHUB_CLIENT_ID` | il Client ID |
   | `GITHUB_CLIENT_SECRET` | il Client secret (tipo *Secret*) |
   | `ALLOWED_DOMAINS` | `edizionilibere.eu` |

5. In `admin/config.base.yml` imposta `repo` (organizzazione/repository) e `base_url` (indirizzo del Worker), poi:

   ```bash
   python tools/componi.py cms
   git commit -am "Configura l'area docenti" && git push
   ```

L'area docenti è su `https://edizionilibere.eu/admin/`.

## Che cosa succede a ogni modifica

1. Un docente salva nell'area docenti → si apre una pull request.
2. L'automazione la controlla (metadati, fonti, licenze, immagini, testi d'autore) e prova a generare i libri.
3. Se i controlli passano e la proposta tocca solo testi propri o nuovi, `pubblica-proposte.yml` la unisce da solo → l'automazione rigenera i libri e pubblica il sito in pochi minuti.

## Prova in locale

```bash
pip install pyyaml jsonschema cairosvg quarto-cli
python tools/componi.py libro manifest/*.yaml    # libri in build/<id>/_libro/
npx decap-server                                 # area docenti in locale, porta 8081
python -m http.server 8080                       # poi apri http://localhost:8080/admin/
```

In locale l'area docenti salva direttamente sui file, senza pull request.
