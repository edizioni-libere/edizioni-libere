# Guida per i docenti

Per scrivere su Edizioni Libere non serve conoscere Git né installare nulla: basta un browser e un account GitHub gratuito. Questa guida porta dal primo accesso alla pubblicazione di un testo.

## Prima di cominciare: l'account GitHub

GitHub è il sito che conserva i testi di Edizioni Libere e la loro storia. L'account serve per firmare i tuoi contributi.

1. Vai su [github.com/signup](https://github.com/signup).
2. Scrivi la tua email, una password e un nome utente. Il nome utente compare accanto ai tuoi contributi: va bene nome e cognome, per esempio `mario-rossi`.
3. Conferma l'indirizzo con il codice che ricevi per email.

## Entrare nell'area docenti

1. Apri [edizionilibere.eu/admin](https://edizionilibere.eu/admin/) e premi **Accedi con GitHub**.
2. Al primo accesso GitHub chiede di autorizzare l'app *Edizioni Libere — area docenti*: premi **Authorize**. L'app scrive solo nei testi di Edizioni Libere, a tuo nome.
3. Se non fai parte dei curatori, compare il messaggio *Open Authoring is enabled*: premi **Fork the repo**. Il sito crea nel tuo account una copia di lavoro dei testi: scrivi lì, e le tue proposte arrivano ai revisori. Succede solo la prima volta.

## Scrivere una nuova versione di un argomento

Ogni argomento (un *modulo*) esiste in più versioni: base, semplificata per BES e DSA, di approfondimento, legata a un territorio, CLIL, di laboratorio. Puoi scriverne una nuova o correggere una esistente.

1. Nel menu **Contenuti** scegli la raccolta della tua disciplina, per esempio **Geografia**.
2. Per correggere apri la voce; per scrivere una versione nuova premi **Aggiungi variante di geografia**.
3. Compila la scheda a sinistra, dall'alto verso il basso: i campi in fondo hanno già un valore e di solito non vanno toccati. A destra vedi l'anteprima.
   - **Argomento, versione e classi**: di che cosa parla il testo e a chi è destinato.
   - **Traguardi e obiettivi delle Indicazioni nazionali**: scegli dall'elenco, scritto con le parole del testo ufficiale. Il testo completo è nella pagina [Indicazioni](https://edizionilibere.eu/indicazioni/).
   - **Fonti**: ogni dato, numero o data ha una fonte, come su Wikipedia. Aggiungi la fonte nella scheda e richiamala nel testo con `[^identificativo]`.
   - **Testo**: scrivi con l'editor. Le formule si scrivono tra due simboli di dollaro, per esempio `$D = d \times S$`.
4. Premi **Salva**. Il testo resta una **Bozza**: puoi tornarci quando vuoi.

## Immagini, carte e riquadri

Nell'editor del testo, il pulsante **+** apre tre strumenti.

- **Immagine da Wikimedia Commons**: incolla l'indirizzo della pagina del file, per esempio `https://commons.wikimedia.org/wiki/File:...`, scrivi la didascalia e una descrizione per chi non vede l'immagine. Autore, licenza e fonte li ricava la piattaforma da Commons. Se la licenza non è ammessa (NC o ND), la pubblicazione si ferma e te lo segnala.
- **Carta OpenStreetMap**: scrivi un titolo, le coordinate del luogo e il livello di dettaglio. Per le coordinate, su [openstreetmap.org](https://www.openstreetmap.org) fai clic destro sul punto e scegli *Mostra indirizzo*. Nel sito diventa una carta da esplorare, nel PDF una carta stampata, sempre con la dicitura «© OpenStreetMap contributors».
- **Riquadro**: un box *Da sapere*, *Prova tu* o *Attenzione*.

Le **immagini tue** (foto, disegni, schemi) si caricano invece nella sezione **Immagini caricate da te**, con autore, licenza e fonte, e una descrizione per chi non vede l'immagine.

Per le **immagini da satellite** Copernicus Sentinel-2 chiedi ai curatori: le preparano con uno strumento della piattaforma, già ritagliate sul luogo e con la dicitura richiesta da Copernicus.

## Usare testi di Wikipedia

I testi di Edizioni Libere hanno la stessa licenza di Wikipedia (CC BY-SA 4.0), quindi puoi partire da una voce e adattarla per la tua classe. Due regole:

1. Dichiara la voce nella scheda **Testi di altri riusati**: titolo, indirizzo, autori (*Autori di Wikipedia*) e che cosa hai cambiato. Comparirà nei crediti del libro.
2. I dati (numeri, date, affermazioni) si citano con la fonte originale che la voce riporta, dopo averla letta, non con Wikipedia.

I testi di manuali, giornali e siti protetti non si copiano, nemmeno a pezzi: si riformulano con parole proprie e si citano.

## Pubblicare il testo

1. Quando il testo è pronto, nella barra in alto imposta lo stato su **In revisione**.
2. I controlli automatici verificano metadati, fonti, licenze e immagini. Se è tutto in ordine il testo si pubblica da solo e i libri si rigenerano in pochi minuti. Se qualcosa non va, GitHub ti manda un'email con l'elenco dei problemi. Correggi nell'area docenti e premi **Salva**, e il controllo riparte.
3. Non c'è un revisore che approva. **Sei tu responsabile di ciò che pubblichi**, cioè della correttezza, delle fonti citate e del rispetto delle licenze. Il tuo nome compare come autore.

Puoi sempre correggere i tuoi testi. I testi scritti da altri invece non si cambiano senza il loro consenso: una tua modifica resta in attesa finché l'autore o un curatore non la accetta. Se vuoi un'altra impostazione, scrivi una tua versione dello stesso argomento.

## Comporre il libro della tua classe

1. Nel [catalogo](https://edizionilibere.eu/catalogo/) ogni argomento mostra le sue versioni (base, semplificata, locale, CLIL, laboratorio) con la data dell'ultimo aggiornamento. Clicca una versione per leggerla per intero e confrontarla con le altre.
2. Dalla pagina della versione, **Aggiungi al mio libro** apre il [compositore](https://edizionilibere.eu/componi/) con quel capitolo già inserito. Nel compositore puoi aggiungerne altri, ordinarli, dividerli in parti, scegliere esercizi e approfondimenti, e vedere quali traguardi copri.
3. Premi **Proponi il libro**. Si apre GitHub con il file del libro già scritto. Conferma con il pulsante verde (*Commit changes* o *Propose changes*) e, se GitHub lo chiede, con *Create pull request*. I controlli automatici verificano il libro e, se è tutto in ordine, lo pubblicano da soli in pochi minuti. Il libro è sotto la tua responsabilità.
4. Una volta pubblicato il libro ha un indirizzo suo, `edizionilibere.eu/libri/<codice-del-libro>/`, mostrato anche nel compositore. Nella prima pagina del libro c'è un codice QR da proiettare o stampare per gli studenti.

**Il libro non cambia da solo.** Il file del libro contiene la versione del catalogo del giorno in cui l'hai composto (`versione_catalogo`). Se un autore modifica un capitolo, i tuoi studenti continuano a leggere e scaricare esattamente il testo che hai scelto. Per passare ai testi aggiornati, ricomponi il libro nel compositore e proponilo di nuovo.

**Date.** Ogni capitolo riporta quando è stato scritto e quando è stato aggiornato l'ultima volta; la prima pagina del libro riporta quando è stato composto. Le date vengono dalla storia delle modifiche su GitHub, quindi non vanno scritte a mano.

**DOI.** Ogni libro pubblicato riceve un DOI da Zenodo, l'archivio aperto del CERN finanziato dall'Unione europea: un identificativo permanente per citarlo, con PDF ed EPUB conservati a lungo termine. Se il libro cambia, Zenodo ne registra una nuova versione con un DOI suo. Se non vuoi il DOI, togli la spunta «Assegna un DOI» nel libro.

## Scrivere narrativa a più mani

La sezione [Narrativa](https://edizionilibere.eu/narrativa/) usa lo stesso sistema per romanzi e racconti scritti da più autori, anche con la classe. Nell'area docenti, **Opere di narrativa** apre un'opera nuova; ogni opera ha poi una sua raccolta in cui scrivere le stesure dei capitoli. Più persone possono scrivere lo stesso capitolo: tutte le stesure restano leggibili e i curatori scelgono quella dell'edizione principale.

## Altri libri liberi da cui attingere

Tre progetti usano licenze compatibili con la nostra. I loro testi si possono adattare e inserire in un capitolo, citando autori e fonte nel campo «Testi di altri adattati».

- [Matematica Libera](https://www.matematicalibera.it/): manuale di matematica per le superiori, scritto a più mani; prosegue [Matematica Dolce](https://www.matematicadolce.eu/), che era in CC BY-SA 3.0. Verifica la licenza dell'edizione che usi.
- [Wikibooks](https://it.wikibooks.org/): libri di testo e manuali liberi.
- [Wikiversità](https://it.wikiversity.org/): lezioni e materiali didattici liberi.

## Se qualcosa non funziona

- **La pagina resta bianca o chiede di nuovo l'accesso**: esci, ricarica la pagina e accedi di nuovo.
- **Il salvataggio fallisce**: controlla i campi segnati in rosso. Spesso manca il testo alternativo di un'immagine o una fonte richiamata nel testo.
- **Il libro non si aggiorna**: dopo la pubblicazione servono alcuni minuti. Se dopo un'ora non è cambiato, scrivi ai curatori aprendo una segnalazione su [GitHub](https://github.com/edizioni-libere/edizioni-libere/issues).
