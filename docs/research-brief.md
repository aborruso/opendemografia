# Research brief — cosa ha stabilito la discovery

Complemento a [`api-reference.md`](api-reference.md), che resta il riferimento sul
contratto di rete. Qui stanno i fatti emersi guidando il portale reale con `agent-browser` e
riverificati con `curl`, e cosa ciascuno implica per il codice.

Rilevato il 2026-07-20. Versione dell'applicazione dichiarata negli asset JS: `1.20230919`.

## 1. Esiste un'area download per tavola — la scoperta che cambia il design

Non è in `api-reference.md`. Molte tavole pubblicano l'intero dataset come file statico sotto
`/data/`, linkato da una sezione "Area download" della pagina stessa.

| Tavola | File | Esempio |
|---|---|---|
| `RCS` | 51 | `Dati_RCS_cittadinanza_2025.zip` — 2 MB, contiene un CSV da 19 MB con **tutti i comuni × tutte le cittadinanze**; `Dati_RCS.zip` — 95 MB, serie 2002-2025 |
| `PPC` | 84 | uno per regione |
| `D7B` | 6 | uno per anno |
| `FE1` | 0 | nessuno: solo interrogazione |

Implicazione: il caso d'uso bulk si risolve con **una** richiesta invece di 7.900. Il PRD
tratta il rate limiting come vincolo non negoziabile perché è la stessa infrastruttura ISTAT
che blocca gli IP per uno o due giorni; questi file rendono il ciclo sui comuni inutile
invece che semplicemente sconsigliato. Da qui i comandi `files` e `download`, e l'avviso che
`get` stampa quando la query non ha filtro territoriale.

**I due percorsi hanno schemi diversi.** Il file è CSV separato da `;` con valori già
decodificati e colonne proprie (`Anno;Codice Istat;Denominazione;Codice stato di
cittadinanza;Stato di cittadinanza;Zona;Continente;Maschi;Femmine;Totale`); `get` restituisce
JSON con chiavi italiane minuscole e valori codificati. Verificato che i numeri coincidono
(Velletri 2025, Romania: 1195/1198/2393 su entrambe le strade).

## 2. `tavole/?t=<slug>` è solo un elenco di file

Nessun form: la pagina contiene esclusivamente link a `/data/`. Lo stesso parser dei link
dell'area download la copre. Sono otto voci, e contengono dati **assenti** dalle tavole
interrogabili: indicatori demografici, trasferimenti di residenza, serie mensili di nascite e
decessi, separazioni e divorzi, intenzioni di fecondità, permessi di soggiorno 1992-2010,
ricostruzione della popolazione 1982-1991.

## 3. I titoli delle query stanno nei tab

`<button id="tab-N" title="descrizione lunga">etichetta breve</button>`, con `N` allineato a
`form-N`. I tab oltre l'ultimo form sono sezioni statiche (area download, descrizione, note).
Fonte robusta: niente parsing dei commenti HTML.

## 4. I campi dei form sono di tre tipi, non uno

- **select** — parametro utente con dominio ed etichette.
- **radio** — parametro utente a scelta singola, con lo stesso `name` ripetuto (`D7B` ha
  `territorio` quattro volte: `rip`, `reg`, `pro`, `procom`).
- **hidden fisso** — da rispedire verbatim: i sei `hid-*`, `query` (seleziona la variante
  lato server), e in certi form parametri che altrove sono select. In `FE1`, `indicatore` è
  una select nel form-0 e un hidden fisso in `form-4`.

## 5. `hid-cat` non è `hid-i`

`FE1` dichiara `hid-cat=FE2`. È `hid-cat` il valore che `RRPC.php` vuole come `cat`. Va letto
dal form, mai dedotto dal codice tavola.

## 6. Il nome di un parametro non dice cosa sia

In `PPC` il parametro si chiama `ripartizione` ma la sua etichetta è "Provincia", e `regione`
è etichettato "Comune". Qualunque modello che assuma la semantica dal nome è sbagliato: conta
l'etichetta che il form dichiara. È la ragione più forte a favore dell'introspezione generica.

## 7. `RPCCerca.php` pretende la catena territoriale completa

Verificato per tentativi:

| Corpo | Esito |
|---|---|
| solo `comune=058111` | `{"type":"error","message":"Errore non specificato"}` |
| `provincia` + `comune` | stesso errore |
| `ripartizione=IT&regione=&provincia=058&comune=058111` | risultato **sbagliato** (197 righe, non Velletri) |
| catena completa | 106 righe, Velletri |

E la coerenza della catena **non** è verificata: `ripartizione=1` (Nord-ovest) con
`regione=12` (Lazio) restituisce comunque il comune giusto — vince il livello più profondo.

Implicazione: la CLI ricostruisce da sé la catena a partire dal solo comune (`resolve_chain`),
scendendo l'albero territoriale e mettendolo in cache. Riempirla con valori veri anziché con
segnaposto è una scelta deliberata: se ISTAT iniziasse a validarla, una catena inventata darebbe
risultati sbagliati in silenzio.

## 8. Il JSON del portale non è sempre JSON valido

Le `caption` contengono newline grezzi dentro le stringhe (`"...cittadinanza \n<br>Comune:
Velletri"`), che il parser standard rifiuta con *Invalid control character*. Va letto con
`json.loads(..., strict=False)`. Stessa stranezza documentata in `opensituas` per SITUAS.

## 9. Il contratto d'errore è `type`, non `Status`

Da `app/cerca.js`: si controlla `data.type === 'error'` e si legge `data.message`. `Status`
resta `true` anche in casi anomali. Le decodifiche di sesso, età e mese sono statiche e
bilingui; la decodifica custom arriva **nella risposta**, in `targets_num_custom_decode`.
Quali colonne decodificare lo dicono i `datatable.targets` di ogni singola risposta: nessuna
mappa per-tavola va scritta a mano.

## 10. `CDQ` ha un endpoint di autocomplete non documentato

`GET app/srcdq.php?src=D|Q&l=<lingua>&cosa=<v>&dove=<v>&term=<testo>` → JSON. Serve a
riempire i campi nascosti `val-dove` e `val-quando` del form di `CDQ`, che invia a `cdq.php`
invece che a `RPCCerca.php`. Fuori dalla v1 — vedi [`future-ideas.md`](future-ideas.md).

## Metodo

La regola del PRD vale anche in futuro: quando una tavola si comporta in modo inatteso, la
risposta si ottiene **guardando l'applicazione reale**, non indovinando.

1. `agent-browser open "https://demo.istat.it/app/?i=<TAVOLA>"` e snapshot degli elementi.
2. Azionare i widget veri e inviare il form.
3. `agent-browser network requests` / `network request <id>` per leggere corpo e risposta.
4. Riprodurre con `curl`: se fuori dal browser non funziona, la comprensione è sbagliata.
5. Solo allora scrivere codice.
