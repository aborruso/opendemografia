# Idee per le versioni successive

## `CDQ` — ricerca per variabile, luogo e periodo

L'unica voce del catalogo che rompe il modello generico, e per questo esclusa dalla v1.

- invia a **`cdq.php`**, non a `RPCCerca.php`;
- il campo `cosa` è una select normale (188 opzioni), ma `dove` e `quando` sono input di
  autocomplete jQuery UI: l'utente digita, il JS interroga un endpoint e riempie i campi
  nascosti `val-dove` e `val-quando` con i codici;
- l'endpoint è **`GET app/srcdq.php?src=D|Q&l=<lingua>&cosa=<v>&dove=<v>&term=<testo>`**, che
  risponde JSON (`src=D` per il luogo, `src=Q` per il periodo). Non è documentato in
  `api-reference.md`: è emerso leggendo `app/cdq.js`.

Perché varrebbe la pena: è una ricerca **trasversale a tutte le tavole**, cioè esattamente il
tipo di domanda che un agente pone per primo ("dove sta il dato X per il luogo Y nell'anno
Z?"). Forma plausibile: `cdq search --cosa X --dove Y --quando Z`, più un `cdq lookup` che
esponga `srcdq.php` per risolvere i nomi in codici.

Da fare solo quando il resto è solido: il parser generico non lo copre e va scritto a mano,
che è precisamente il tipo di codice per-tavola che il progetto evita.

## Altre

- **Export Parquet nativo su `download`**: convertire il CSV bulk in Parquet in fase di
  estrazione, così i file grandi diventano interrogabili con DuckDB senza passaggi intermedi.
- **Lingua inglese verificata end-to-end**: `l=en` è portato ovunque nel codice ma è stato
  esercitato solo sulle decodifiche. Va provato sul portale reale, tavola per tavola.
- **`info --diff`**: confronto fra lo schema in cache e quello attuale, per accorgersi che
  ISTAT ha cambiato un dominio di valori prima che lo faccia fallire una pipeline.
