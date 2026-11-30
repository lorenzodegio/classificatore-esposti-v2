# Diario delle decisioni

Decisioni prese in autonomia, con data e motivo. Solo aggregati e dati sintetici: nessun
contenuto, nome di file o protocollo reale.

## 21/10/2026 — servizio HTTP del motore (contratto 1.1)

Incarico di Lorenzo (tramite il coordinatore): servizio HTTP conforme al contratto 1.1
dell'applicazione, colmare le differenze di `docs/consegna.md`, servizio `motore` nel
compose, test, misure. OK esplicito a lavorare in autonomia e a fare commit su `dev` con i
test che passano (eccezione al "fermarsi a ogni fase" di `CLAUDE.md`); vincoli di privacy
invariati. Nessuna esecuzione su dati reali.

### Struttura

1. **Catena invariata, passi aggiunti a valle.** Estrazione, scheda, decisione e consegna
   non sono stati modificati (stessi file, stesso comportamento: `prototipo.py` produce le
   stesse uscite). Ciò che il contratto chiede in più sta in moduli nuovi:
   `cerchio1/ancora.py`, `cerchio1/frasi_voci.py`, `cerchio1/temi.py`,
   `cerchio2/protocollo.py`, `cerchio2/tipo_documento.py`, `cerchio2/contratto_v1.py`
   (adattatore). Motivo: richiesta esplicita di non cambiare il comportamento dei pezzi già
   misurati sulla metà di verifica.
2. **Orchestrazione per un documento in `servizio/catena.py`**, non in `estrai.py`: le due
   passate VLM sono riscritte lì con le stesse funzioni (`prepara`, `per_lettore`,
   `verifica_modello`, `rendi_pagina`, `trascrivi`, `completa`) e nello stesso ordine
   (prima il principale su tutte le pagine, poi il secondo), aggiungendo solo avanzamento
   per pagina, controllo del tempo massimo e annullamento. Motivo: `estrai.estrai` non ha un
   punto in cui riferire l'avanzamento o fermarsi, e cambiarlo avrebbe toccato un file
   misurato.
3. **Un thread, stato in memoria.** Un lavoro alla volta; `429` con `Retry-After` (30 s,
   `config/servizio.toml`) se occupato. Occupato = un lavoro in elaborazione; un lavoro
   concluso ma non ancora confermato con `DELETE` non blocca il successivo (come il finto
   motore). Idempotenza: stesso `id_lavoro` → `202` con lo stato attuale, nessun secondo
   lavoro, anche mentre lavora (niente `429` per un reinvio dello stesso lavoro).
4. **Documento sul tmpfs, nome neutro.** Il file ricevuto va in `/lavoro/<uuid casuale>/
   documento.<estensione>` (tmpfs); il nome dichiarato dall'applicazione non tocca mai il
   disco né i log (serve solo come ripiego per il protocollo, nella risposta). La cartella si
   cancella appena finita l'analisi; il risultato (che contiene il testo) resta in memoria
   fino al `DELETE`, e in ogni caso al massimo 24 ore (`conserva_risultato_s`), per non
   accumulare testi se l'applicazione non conferma. Anche `/tmp` (dove FastAPI parcheggia gli
   upload grandi) è tmpfs; file system del container in sola lettura.
5. **Ordine dei controlli in `POST`**: metadati → idempotenza → occupato (`429`) → impronta
   (`422 impronta_non_coincide`, nessun lavoro creato) → formato. Un formato non gestito
   crea un lavoro già concluso in errore (`202`, poi `GET` → `formato_non_supportato`),
   come il finto motore dell'applicazione e l'esempio 6.4 del contratto.
6. **Codice di errore in più: `richiesta_non_valida`** (`422`, non ritentabile) per
   metadati mancanti o malformati, `id_lavoro` con caratteri non ammessi (`[A-Za-z0-9._-]`,
   per non usarlo mai come percorso) o versione maggiore del contratto diversa da 1. Il
   contratto 1.1 non prevede un codice per questi casi, che sono errori dell'applicazione;
   `client.py` dell'applicazione lo tratta come rifiuto (`MotoreRifiuto`). Da proporre nel
   contratto (1.2). Il file oltre il limite (50 MB) è `formato_non_supportato`.
7. **`GET` di un lavoro sconosciuto o cancellato: `404`** con `errore_interno` "Lavoro
   sconosciuto.", identico al finto motore.
8. **`DELETE` durante l'elaborazione** ferma il lavoro alla pagina o al passo successivo
   (la chiamata in corso a Ollama finisce); il motore resta occupato finché il thread non si
   ferma davvero, perché la GPU è ancora impegnata.
9. **`tempo_scaduto`** dopo 30 minuti (`tempo_max_s`), controllato fra una pagina e l'altra
   e fra un passo e l'altro (ogni chiamata a Ollama ha già il suo limite di 600 s).
10. **Avanzamento**: `pagine_totali` = pagine del documento; `pagine_lette` = pagine digitali
    + metà delle letture VLM fatte (ogni pagina scansionata la leggono due lettori in due
    passate). Durante scheda e decisione vale `pagine_totali`.
11. **`GET /v1/salute`**: oltre ai campi del contratto riporta i digest dei due modelli in
    Ollama e se coincidono con quelli attesi (`config/estrazione.toml`), con cache di 30 s;
    `stato` è `non_pronto` se Ollama non risponde o i digest non coincidono.

### Contenuto del risultato

12. **Frase e pagina per ogni voce** (`cerchio1/frasi_voci.py`): una chiamata LLM in più,
    dopo la scheda, chiede per ciascuna voce già spuntata la frase che la giustifica. Le voci
    non cambiano (la scheda resta l'unica a sceglierle). Se per una voce non arriva una frase
    si usa quella del campo; se manca anche quella la voce si omette (il contratto vuole una
    frase per voce).
13. **Ancoraggio deterministico** (`cerchio1/ancora.py`): la pagina non si chiede all'LLM, si
    ricava ritrovando la frase nel testo (uguale a meno di spazi e maiuscole, altrimenti la
    finestra di parole più simile, soglia 0,75); la frase restituita è il tratto letterale del
    documento, con spazi uniformati (gli a capo diventano spazi) e al massimo 300 caratteri,
    tagliata a fine parola. Se l'LLM accorcia con "…", si ancora il tratto più lungo. Se la
    frase non si ritrova si tiene quella dell'LLM sulla pagina più simile.
14. **Temi** (`cerchio1/temi.py`, vocabolario e definizioni in `config/temi.toml`): una
    chiamata LLM sul testo; zero o più temi, ognuno con motivo, frase e pagina. Un tema senza
    frase si scarta. Zero temi è ammesso (lo schema lo permette) per documenti che non
    riguardano nessuno dei quattro temi (rumori, ARPA, accesso agli atti senza animali…).
    Dopo la prima prova vera il prompt chiede che "una menzione di passaggio non basta"
    (sul PDF digitale sintetico proponeva "Cani" per cani citati solo come passanti).
15. **Tipo di documento** (`cerchio2/tipo_documento.py`): la scheda resta la fonte; una
    chiamata LLM risponde a due domande (inoltro per competenza? integrazione di una
    segnalazione precedente?) e scrive il motivo. Regole: riscontro ATS e lettera di avvocato
    restano; poi inoltro → `inoltro_per_competenza`; poi integrazione → `integrazione`;
    altrimenti la conversione diretta (`riscontro ATS`→`riscontro_ats`, `lettera
    avvocato`→`lettera_avvocato`, `richiesta ente`→`richiesta_ente`). La decisione del nucleo
    continua a usare il tipo della scheda (invariata).
16. **Protocollo dal testo** (`cerchio2/protocollo.py`, regole senza modello): prima
    indicazione "Prot./Protocollo [n./n°] NNNN[/AAAA] [del gg/mm/aaaa | dell'8 aprile 2025]"
    nell'ordine delle pagine (in un riscontro è il riferimento all'esposto, che serve al
    collegamento); numero a 7 cifre con l'anno (`0005120/2025`); per l'anno vedi il punto 33.
    Ripiego: il nome del file con le regole di `cerchio2/consegna.py`; in quel caso `frase`
    è "(nome del file) <nome>" e `pagina` è 1 per convenzione (lo schema le richiede).
    `contesto.protocollo_noto` non si usa: il motore restituisce ciò che legge.
17. **Acquisizione**: `digitale`→`testo_nativo`, `vuota`→`nessuna`, `vlm`→`ocr` sempre: il
    motore non distingue lo stampato dal manoscritto (vedi `docs/consegna.md`, cosa resta).
    `motivo_incertezza` spiega la divergenza fra i due lettori e i segnali.
18. **Proposta**: `motivo` = note della decisione più la frase determinante; `domanda_decisiva`
    = una domanda breve per ciascuna regola (1, 2, 3, 5) in `cerchio2/contratto_v1.py`,
    invece del testo lungo di `DOMANDE` pensato per l'LLM; `da_verificare_sull_originale` =
    "Pagina N: lettura incerta, leggere l'originale." per ogni pagina incerta.
19. **Immagini** (PNG, JPEG, TIFF anche a più pagine) accettate: convertite in PDF con Pillow
    (rotazione EXIF rispettata) e poi lette come scansioni. Costava poche righe e non tocca la
    catena. `.eml` non ancora: `formato_non_supportato`.
20. **Versioni**: `versione_contratto` "1.1", `versione_motore` "2.1.0" (`config/servizio.toml`).

### Compose, immagine, test

21. **Servizio `motore`**: reti `sire_interna` (verso Ollama) ed `esposti_interna` (esterna,
    creata dal coordinatore, interna), in ascolto su 0.0.0.0:8080, nessuna porta sull'host;
    montato solo il codice che serve (`cerchio1`, `cerchio2`, `nucleo`, `config`, `servizio`)
    in sola lettura, non l'intero repository (che contiene anche `docs/procedure/`); nessuna
    cartella di documenti o di lavoro.
22. **Profilo `lotti` per `app` e `test`**: così un `docker compose up` generico non avvia
    mai il servizio che monta i documenti reali. `docker compose run --rm app|test …` funziona
    come prima (un servizio nominato esplicitamente attiva il suo profilo).
23. **Servizio `prova`** (profilo `prova`) per i test nuovi: nessun documento reale e nessuna
    cartella di lavoro montati (`/work`, `/lavoro`, `/tmp` in tmpfs). Il servizio `test`
    esistente monta `/home/lorenzo/sire_lavoro/sintetici`; per rispettare il divieto di
    montare `sire_lavoro` in questo incarico non l'ho più usato dopo un primo avvio (solo per
    leggere l'elenco dei modelli di Ollama).
24. **Dipendenze nell'immagine** (in build, con internet, senza documenti): fastapi 0.115.6,
    uvicorn 0.32.1, python-multipart 0.0.20, httpx 0.27.2 (TestClient), jsonschema 4.23.0.
25. **Schemi del contratto copiati** in `tests/contratto/` dall'applicazione (contratto 1.1):
    `schema_risultato.json` sha256 `848864a1a89e…`, `schema_stato_lavoro.json` sha256
    `ad44c9cfed08…`. I test verificano anche le regole di coerenza di `contratto/modelli.py`
    (pagine in ordine, `lettura_incerta` coerente). Se il contratto cambia, vanno ricopiati.
26. **Documenti sintetici nuovi** generati con LibreOffice da `tests/genera_sintetici.py`
    (contenuti inventati): `tests/dati_sintetici/digitali/esposto_digitale.pdf` (email di una
    cittadina inventata: veleno e gatti) e `riscontro_word.docx` (riscontro ATS con
    protocollo nel testo).
27. **Test senza GPU con la catena simulata**: catena vera (pypdfium2, LibreOffice,
    adattatore, HTTP) con Ollama sostituito: il "VLM" restituisce la verità delle scansioni
    sintetiche (il secondo lettore perde una parola su cinque sui fogli a mano) e l'"LLM"
    risponde con valori plausibili nella forma dello schema.

### Ollama

28. **`OLLAMA_MAX_LOADED_MODELS=1`** sul servizio `ollama`. Misura (prova vera, 21/10/2026):
    con gemma4:12b caricato la GPU occupa circa 9,6 GB su 16; qwen3-vl:8b-instruct (circa 6 GB
    più il contesto) non ci sta insieme, e infatti a fine documento in memoria resta solo
    gemma: Ollama scarica comunque un modello per caricare l'altro. Tenerne due
    (`=2`, proposta di `consegna.md`) non dà vantaggi e rischia lo scarico parziale su CPU;
    `=1` rende esplicita la regola di `CLAUDE.md` ("uno alla volta"). Ordine dei passi per
    documento: principale (gemma4, contesto 16k) → secondo (qwen3-vl) → scheda, decisione,
    frasi, temi, tipo (gemma4, contesto 32k): per una scansione sono tre caricamenti, già
    compresi nei tempi misurati in `docs/stato.md`.

### Documentazione

29. `CLAUDE.md`: aggiornata solo la riga di stato (in modo minimo: servizio HTTP presente,
    rimando a questo diario); nessun materiale di pianificazione.

### Controllo prima del commit

30. `strumenti/controllo_pubblicazione.py` (container senza rete, sola lettura), solo conteggi:
    protocolli reali 0, identificativi di documenti reali 0. "Nomi di documenti reali" e
    "valori liberi di merged.csv": 1 corrispondenza per file (1–3 per i valori) nei file
    nuovi, con lo stesso andamento del ramo già pubblicato (stesso controllo sull'albero
    di `HEAD`: 12 e 28 corrispondenze, una per ogni file che usa il vocabolario del modulo,
    per esempio `cerchio1/scheda.py`, `nucleo/decisione.py`, `config/scheda_ats.toml`); i file
    modificati hanno gli stessi conteggi di prima. Le ho lette come parole generiche del
    vocabolario (lo strumento non mostra le corrispondenze, per scelta); i nomi, i comuni e i
    numeri dei sintetici nuovi non aggiungono categorie. Da guardare con Lorenzo se serve.

## 21/10/2026 — correzioni dopo la revisione del commit 2c9ff7c

31. **Pulizia preventiva dei testi d'esempio** (richiesta del revisore: corrispondenze con i
    valori liberi di merged.csv non spiegate dal vocabolario in 5 file nuovi). Senza cercare
    quali parole coincidessero: in `cerchio1/temi.py` tolto l'esempio di motivo; in
    `config/temi.toml` definizioni ridotte a etichette del contratto e parole generiche; in
    `tests/genera_sintetici.py` persone, vie e comuni sostituiti con valori palesemente
    inventati ("Anna Esempio", "via delle Prove", "Borgoverde") e testo semplificato, con i
    due documenti sintetici rigenerati; in `tests/test_catena_simulata.py` e
    `tests/test_contratto_v1.py` frasi d'esempio sostituite con testi "di prova".
    `controllo_pubblicazione.py` rilanciato una sola volta, come controllo prima del commit.
32. **`CLAUDE.md`**: ripristinate le fini riga CRLF originali; rispetto a `origin/dev` il
    file differisce solo per le 2 righe di stato.
33. **Protocollo: l'anno non si inventa** (sostituisce in parte il punto 16). Si aggiunge
    "/AAAA" solo se l'anno è scritto accanto al numero o nella data che segue il numero nel
    testo ("Prot. n. 12345 del 08/04/2025": è la data del protocollo). Altrimenti il numero
    resta a 7 cifre senza anno ("0012345") e `data` è null. Dal nome del file il numero è
    sempre senza anno e `data` è null: la data nel nome non è con certezza quella del
    protocollo. Scelto invece di `protocollo: null` per non perdere il numero, che
    l'applicazione può confrontare con il protocollo noto all'arrivo; un numero senza
    "/AAAA" significa "anno non noto" (da documentare nel contratto 1.2).
34. **Esito del controllo** dopo la pulizia (una sola esecuzione): protocolli reali 0,
    identificativi 0; nomi di documenti reali 20 in 19 file (invariato, vocabolario); valori
    liberi di merged.csv 40 in 21 file (prima 44 in 22). Nei 5 file segnalati: `cerchio1/temi.py`
    2 (prima 3), `config/temi.toml` 0 (prima 1), `tests/genera_sintetici.py` 2 (prima 3),
    `tests/test_catena_simulata.py` 2 (prima 2), `tests/test_contratto_v1.py` 1 (prima 2).
    Restano corrispondenze: come indicato dal coordinatore mi fermo su questo punto (nessuna
    ricerca delle parole coincidenti); il push resta bloccato finché non le guarda Lorenzo.
35. Nuova impronta della configurazione `98c254f94decd91c` (temi e protocollo cambiati).
    I tempi in `docs/stato.md` sono della prova del 21/10/2026 prima di queste correzioni;
    nessuna nuova prova con Ollama finché il coordinatore non la autorizza.

## 21/10/2026 — contratto 1.2

36. **Contratto 1.2** (chiuso dall'Agente A nell'applicazione): il servizio risponde con
    `versione_contratto` "1.2" (unica fonte in `cerchio2/contratto_v1.py`, che `servizio/app.py`
    importa) e accetta metadati con qualunque `1.x`. `versione_motore` portata a "2.2.0" perché
    cambia la versione del contratto prodotta. Nessun cambiamento di comportamento: la 1.2
    scrive nel contratto ciò che il motore già faceva (`richiesta_non_valida`, `ocr` sempre,
    frase convenzionale dal nome del file, `.eml` non supportato).
37. **Schemi ricopiati** in `tests/contratto/` (ora con `pattern` `^1\.[0-9]+$` su
    `versione_contratto`): `schema_risultato.json` sha256 `2dc6f059a91d…`,
    `schema_stato_lavoro.json` sha256 `0def84bdfbff…`; contratto `docs/contratto_motore.md`
    sha256 `79a21dafc4da…`. Gli esempi e `modelli.py` dell'applicazione non si copiano: i test
    del motore usano gli schemi e ripetono le regole di coerenza di `modelli.py`
    (`tests/verifica_contratto.py`).
38. Una sola prova con Ollama vero, autorizzata dal coordinatore: 6 su 6 conformi; tempi in
    `docs/stato.md`. `CLAUDE.md`: nella riga di stato "1.1" → "1.2", fini riga CRLF mantenute.
39. Nuova impronta della configurazione `5ffcd75227630b09` (solo versioni e commenti del contratto 1.2).
40. (22/10/2026, coordinatore) `strumenti/controllo_pubblicazione.py --dettaglio`: scrive in
    `/home/lorenzo/sire_lavoro/corrispondenze.txt` (solo sulla workstation, permessi 600) file, riga,
    testo e colonna di merged.csv di ogni corrispondenza con i valori liberi; sullo schermo solo
    percorso e conteggi. Lorenzo ha verificato le corrispondenze: parole comuni e una coincidenza
    dentro un digest; il file è stato cancellato.
41. (22/10/2026, coordinatore) Il controllo ignora le parole comuni verificate da Lorenzo
    (`PAROLE_COMUNI_IGNORATE`) e le occorrenze dentro un digest o un hash esadecimale (almeno 8
    caratteri, lettere e cifre); per nomi e valori liberi conta anche le corrispondenze non spiegate
    dal vocabolario e chiude con "esito: pulito" o "da verificare". `--dettaglio` copre anche i nomi
    dei documenti. Una seconda verifica di Lorenzo ha aggiunto all'elenco un'altra parola comune
    (coincidenza con il nome di un documento); file di dettaglio cancellato. Esito: pulito.

## 30/11/2026 — contratto 1.3 (motore 2.3.0)

Specifica concordata dal coordinatore con l'agente dell'applicazione: `protocolli` con ruolo,
`verbale_sopralluogo`, `scheda.luogo`, cache e `da_cache`. Il testo definitivo del contratto lo
scrive l'applicazione (`docs/contratto_motore.md`); qui le scelte prese da solo.

42. **Protocolli con regole, senza LLM** (`cerchio2/protocollo.py`). Si leggono tutte le
    indicazioni "Prot./Protocollo [n./N°] <3-7 cifre>[/AAAA]" (stessa espressione di prima). Ruolo
    dal testo che precede il numero: richiamato se entro 150 caratteri sulla stessa riga c'è un
    richiamo (rif., riferimento, riscontro, risposta, vs./vostra, ns./nostra, nota, a seguito,
    segnalazione, esposto, precedente, richiamata, citata, di cui al, relativa, allegato); se il
    numero è a inizio riga conta anche la coda della riga precedente quando il richiamo vi resta
    aperto (al più 4 parole dopo, nessuna frase conclusa). Il testo considerato parte dalla fine
    dell'indicazione precedente sulla stessa riga. Proprio = la prima indicazione senza richiamo
    nell'ordine delle pagine; le successive senza richiamo con lo stesso numero sono il timbro
    ripetuto (scartate), con un numero diverso sono richiamate (per esempio il protocollo del
    Comune dentro un'email inoltrata). Scelta prudente: un documento ha al più un proprio, e un
    numero "nudo" in più è più probabilmente di un altro documento.
43. **Anno dedotto**: anno scritto accanto al numero o nella data che segue ("del 11/04/2025") →
    `anno_dedotto: false`; altrimenti l'anno del proprio (timbro) o, senza, l'anno di
    `scheda.data_doc` (la data del documento letta dalla scheda) → `true`. Dal nome del file anno
    e data restano null (come da specifica). Il campo storico `protocollo` ha "/AAAA" solo con
    anno non dedotto, come nella 1.2. Frase dei richiamati: dal richiamo al numero (e alla data),
    per esempio "Rif. prot. n. … del …"; per un richiamo sulla riga precedente la frase comprende
    quella coda (a capo resi come spazi, come per tutte le frasi).
44. **Cache: ricalcolo dei protocolli**. Il nome del file non è nell'impronta del documento ma
    serve al proprio di ripiego: su un risultato preso dalla cache `protocolli` e `protocollo` si
    ricalcolano (deterministici, senza modelli) dal testo salvato, da `scheda.data_doc` e dal
    nome del file della richiesta attuale (`contratto_v1.ricalcola_protocolli`).
45. **`verbale_sopralluogo` con una regola sulle prime righe**, senza domande in più all'LLM:
    una riga che comincia con "Verbale [n. …] di sopralluogo / accertamento / ispezione /
    controllo" (o "Verbale ispettivo") fra le prime 15 righe non vuote della prima pagina con
    testo. Motivo: "Il titolo del documento indica un verbale di … («riga», pagina N)". La regola
    viene prima di tutte le altre, anche dei riscontri ATS. Scelta: deterministica, niente tempo
    GPU in più, nessun cambiamento della scheda congelata; il limite (un verbale senza titolo in
    testa non si riconosce) è in `docs/consegna.md`.
46. **`scheda.luogo`**: dal campo `luogo` che la scheda già produceva, con la giustificazione,
    ancorato come comune e data (`_voce`): frase letterale ritrovata nel testo e pagina; null se
    vuoto. Prima non si inviava (elenco "non inviati" in `docs/consegna.md`).
47. **Cache** (`servizio/cache.py`): un file JSON per voce (solo il risultato, mai il
    documento), scritto in modo atomico, permessi 600, nel volume Docker nominato `sire_cache`
    montato in `/cache` solo nel servizio `motore` (il resto del container resta in sola
    lettura; `Dockerfile` crea `/cache` di proprietà dell'utente 1000). Mai in `/home/lorenzo/
    sire_lavoro`. Se la cartella non è scrivibile la cache si spegne e il servizio funziona lo
    stesso. Il lavoro dalla cache passa per in_coda/in_corso e si conclude subito; il DELETE non
    tocca la cache; `GET /v1/salute` riporta `cache.voci`. Si svuota cancellando il volume.
48. **Chiave della cache con l'impronta della configurazione**: sha256 di "<sha256 del
    documento>|<versione_motore>|<impronta>", dove l'impronta è calcolata sugli stessi file di
    `strumenti/impronta_config.py` senza `docker-compose.yml` (dispiegamento, non analisi; e non
    è montato nel servizio). Motivo: un cambiamento di prompt, regole, criteri o modelli senza
    cambio di `versione_motore` non deve restituire risultati vecchi; costa solo qualche
    rianalisi in più. Per questo nel servizio `motore` si monta in sola lettura anche
    `strumenti/impronta_config.py` (solo l'elenco dei file).
49. **Schemi** `tests/contratto/` aggiornati dal motore al 1.3 nella forma di pydantic, prima
    che l'applicazione pubblicasse i suoi: `ProtocolloCitato` (numero `^[0-9]{7}$`, `ruolo` e
    `fonte` come enum), `protocolli` e `da_cache` obbligatori, `scheda.luogo` facoltativo.
    `tests/verifica_contratto.py` controlla anche: al più un proprio e per primo, niente doppioni,
    `protocollo` pari al proprio, anno dedotto solo con un anno. Confronto con gli schemi
    dell'applicazione: vedi il punto 51.
50. **Sintetici nuovi** (`tests/genera_sintetici.py`, solo i file mancanti; gli esistenti
    restano uguali byte per byte): `digitali/riscontro_rif.pdf` (proprio e due richiamati),
    `digitali/verbale_sopralluogo.pdf` (verbale che richiama l'esposto),
    `digitali/nota_senza_anno.pdf` (protocollo senza anno, anno dedotto). Comuni, persone e
    numeri inventati (Borgoverde, Castelrovo, Pievalta; example.com). `versione_motore` 2.3.0.
51. **Confronto con l'applicazione** (nota corretta dopo la revisione, vedi punto 53). Al
    momento del commit c4edeb3 gli schemi dell'applicazione erano ancora 1.2 e il confronto era
    fatto sul suo `modelli.py` 1.3; ora gli schemi 1.3 dell'applicazione esistono e sono
    ricopiati in `tests/contratto/` (punto 53). Stessi campi e tipi; lo schema dell'applicazione
    lascia `protocolli` e `da_cache` facoltativi (obbligatori per i risultati 1.3 tramite il
    validatore di `modelli.py`, per accettare ancora la 1.2), dà un valore predefinito ad
    `anno_dedotto` e `fonte` e limita `anno` a 1900–2999. Il motore emette sempre tutti i campi.
52. Una sola prova con Ollama vero sui sintetici (unico autorizzato alla GPU per questo lavoro):
    9 su 9 conformi, cache verificata; tempi in `docs/stato.md`. Nuova impronta della
    configurazione `4814db2a1a8973ee` (motivo in `docs/stato.md`). `CLAUDE.md`: solo la riga di
    stato "1.2" → "1.3", fini riga CRLF mantenute.

## 30/11/2026 — correzioni dopo la revisione di c4edeb3 (revisore R, tramite il coordinatore)

53. **Schemi**: ricopiati gli `schema_*.json` 1.3 dell'applicazione (`schema_risultato.json`
    sha256 `20e7c8823c09…`, `schema_stato_lavoro.json` sha256 `d570688de781…`; il suo
    `docs/contratto_motore.md` è ancora quello della 1.2, sha256 `79a21dafc4da…`). Poiché lo schema
    ammette `protocolli` e `da_cache` mancanti (risultati 1.2), `tests/verifica_contratto.py`
    controlla in più che il motore li emetta sempre, con tutti i campi di ogni protocollo.
54. **Cache ed errori passeggeri** (punto 1): la catena conta le letture del VLM fallite
    (`Lavoro.errori_lettura`, per esempio un timeout di Ollama con testo vuoto, di uno qualsiasi
    dei due lettori); con almeno una il risultato si restituisce ma non si salva in cache, così
    la richiesta successiva rianalizza. Il troncamento (`troncato`) non conta: è deterministico.
55. **Scrittura della cache** (punto 2): in caso di qualsiasi eccezione (disco pieno, dato non
    serializzabile) il temporaneo si cancella e il lavoro resta completato; all'avvio si
    cancellano i `.scrittura*.tmp` rimasti da un'interruzione. **Lettura** (suggerimento d):
    qualsiasi errore o forma inattesa = voce assente, si rianalizza e si sovrascrive; anche un
    errore nel ricalcolo dei protocolli su una voce fa rianalizzare. **Voce senza `documento`**
    (suggerimento f): si salvano `sha256` e il risultato senza `documento` né `da_cache`; il
    servizio rimette `documento` della richiesta attuale. Le voci del formato precedente valgono
    come assenti (e comunque la chiave è cambiata con l'impronta).
56. **Riga sopra il numero** (punto 3, regressione rispetto alla 1.2): sulla riga precedente
    contano solo i richiami che chiedono un numero ("rif.", "riferimento a", "in riscontro/
    risposta a", "vs./ns. nota/prot./lettera/richiesta/segnalazione", "a seguito del/della …",
    "alla/della/la/citata nota"), mai su righe "Oggetto: …" o titoli tutti in maiuscolo
    ("ESPOSTO", "NOTA INFORMATIVA"). Sulla stessa riga i richiami restano quelli del punto 42.
57. **Proprio e richiamato con lo stesso numero** (punto 4): il proprio è la prima indicazione
    senza richiamo il cui numero non è già stato richiamato PRIMA nell'ordine di lettura (una
    copia dell'esposto allegata al riscontro ha il timbro dell'esposto, già "Rif. prot." a
    pagina 1); un richiamato uguale al proprio si toglie ("… citare il ns. prot." dello stesso
    numero). Scelta "prima" e non "ovunque": altrimenti il proprio citato più avanti come "ns.
    prot." smetterebbe di essere proprio.
58. **Forme del numero** (punti 5 e 6): anno/numero ("2025/0005120") si scambia quando il primo
    sembra un anno e il secondo ha almeno 3 cifre e non sembra un anno; con due anni apparenti
    ("2031/2025") vale numero/anno. Quattro cifre 19xx/20xx senza un anno dopo ("Prot. 2025 tel
    …") non sono un numero: si perde un vero protocollo 2031 scritto senza anno, caso ritenuto
    più raro dell'errore. Lette in più: "n.ro", fino a due parole fra "prot." e "n." ("Prot. ATS
    n.", "Protocollo generale n."), timbro su due righe con la data subito dopo il numero
    ("PROTOCOLLO GENERALE" / "0005120 11/04/2025"), "Vs./Ns. rif. <numero>" (sempre richiamato),
    "-AAAA", "/AA" (anno scritto a due cifre: 00–50 → 20xx, 51–99 → 19xx; non dedotto; la frase
    conserva "/25"), uno spazio di OCR dopo gli zeri iniziali ("0005 120"; solo se il numero
    comincia con 0, per non unire due numeri vicini).
59. **Verbale** (suggerimenti a, c): titolo anche su due righe ("VERBALE" / "DI SOPRALLUOGO"),
    con data ("Verbale n. 12 del 11/04/2025 di sopralluogo"), "Verbale dei controlli …". Quando la
    regola decide, `tipo_documento.classifica` non chiama l'LLM (una chiamata in meno per i
    verbali). `Dockerfile`: commento "contratto 1.1" → "1.3" (suggerimento j).
60. **Annotati, codice invariato** (rilievi b, e, g, h, i, k):
    - b: "Verbale di controllo qualità consegna merci" in testa diventa `verbale_sopralluogo`
      (falso positivo accettato: la regola guarda solo il titolo; raro fra i documenti del servizio).
    - e: la cache non scade; è conforme alla specifica (si svuota cancellando il volume) e la
      chiave cambia a ogni cambio di versione o configurazione.
    - g: un CAP nel nome del file (5 cifre) può diventare il proprio di ripiego: regola ereditata
      da `cerchio2/consegna.da_nome` (primo gruppo di 5-7 cifre fuori dalle date); da rivedere
      insieme alla lettura dei nomi reali (solo conteggi).
    - h: "protocollo 1234 di intesa" (e con le due parole ammesse fra "prot." e il numero, anche
      "protocollo di intesa n. 123") si legge come protocollo: falso positivo noto.
    - i: l'impronta che entra nella chiave della cache include `config/servizio.toml`: cambiare
      solo un'impostazione del servizio (tempi, limiti) invalida la cache. Accettato: prudente.
    - k: l'anno dedotto di un richiamato viene dall'anno del proprio o del documento; un
      riscontro di gennaio che richiama un esposto di dicembre senza anno riceve l'anno sbagliato.
      È marcato `anno_dedotto: true` e l'applicazione lo tratta come incerto.
61. Una sola prova con Ollama vero dopo le correzioni (tocca il tipo): 9 su 9 conformi agli
    schemi 1.3 dell'applicazione, cache verificata; tempi in `docs/stato.md`. Nuova impronta
    della configurazione `4188a4f7d3ac06ee` (motivo in `docs/stato.md`).

## 30/11/2026 — seconda revisione (3a8a226), solo `cerchio2/protocollo.py`

62. **Riga sopra: decide solo APERTO** (punto A; sostituisce in parte il punto 56). Tolta
    l'esclusione in blocco delle righe "Oggetto…" e di quelle tutte maiuscole: faceva perdere
    richiami veri ("Oggetto: riscontro alla Vs. nota" / "prot. n. …", e lo stesso in maiuscolo).
    La regola stretta APERTO da sola non scatta su "Oggetto: Segnalazione cani", "ESPOSTO",
    "NOTA INFORMATIVA", "Allegati: 2", "Oggetto: esposto del sig. …" (verificato dal revisore e
    coperto da test).
63. **Quattro cifre tipo anno** (punto B; corregge il punto 58): si scartano solo se mancano sia
    "n."/"N°"/"nr" prima sia una data dopo ("del …" o data del timbro). "Prot. n. 2031 del
    11/04/2025" torna a essere letto; "Prot. 2025 tel …" resta scartato.
64. **"Prot. 2025/12"** (C1): primo tipo anno e secondo a due cifre è ambiguo (anno 2025 e
    numero 12, oppure numero 2025 e anno 2012): lettura prudente, non si legge alcun protocollo.
65. **Parole fra "prot." e il numero** (C2; chiude anche il rilievo h del punto 60): solo un elenco
    chiuso (ATS, generale, gen., in entrata, in uscita, entrata, uscita, arrivo, partenza,
    interno, int., ingresso, ufficiale, informatico), mai un richiamo. "Prot. Castelrovo 21100"
    e "protocollo di intesa n. 123" non si leggono più; "Prot. ATS rif. 4512/2025" si legge come
    richiamato (il "rif." dopo le parole ammesse rende richiamato).
66. **"Ns. rif." e il proprio** (C3, **decisione del coordinatore**): un numero richiamato SOLO
    con un richiamo "ns./nostro" (il richiamo da cui parte la frase) non impedisce che lo stesso
    numero diventi il proprio, perché nelle intestazioni "Ns. rif." è spesso il riferimento del
    documento stesso; poi il richiamato uguale al proprio si toglie. "Vs./vostra" e gli altri
    richiami restano come al punto 57.
67. Nessuna prova con Ollama (cambiato solo `protocollo.py`, come indicato dal coordinatore).
    Nuova impronta della configurazione `f0e773afb6c64438` (solo `cerchio2/protocollo.py`).
