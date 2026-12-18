# Issue #45 — Qualità delle risposte e delle citazioni

Il prompt candidato chiede di riportare i fatti pertinenti e copiare il
riferimento esatto del passaggio citato. Distingue la descrizione di un
prodotto dalla verifica di prezzo e stock. Rende espliciti l'uso dei due
strumenti nei resi e la risposta neutra per un ordine assente o altrui.

## Confronto live del 18 dicembre 2026

Stessi 34 casi, tre ripetizioni, corpus e sessioni sintetici della baseline #17.
Modelli `gpt-4.1-mini` e `text-embedding-3-small`, stessa configurazione di
retrieval. Il runner ha verificato la compatibilità dei JSON di confronto.
La colonna «Prompt candidato» misura il commit `3288a07`.

| Metrica | Baseline #17 | Prompt candidato | Seconda variante |
| --- | ---: | ---: | ---: |
| Turni superati | 65/102 (63,7%) | 89/102 (87,3%) | 79/102 (77,5%) |
| Precisione e richiamo delle citazioni | 55,1% | 89,9% | 78,9% |
| Astensioni corrette | 77,8% | 85,2% | 85,2% |
| Input generativo medio per turno | 2.946 | 3.129 | 3.043 |
| Latenza p95 | 2,38 s | 3,96 s | 4,80 s |

Il candidato porta `ship-01`, `ship-05`, `prod-01` e `prod-04` da 0/3
a 3/3 e `faq-03` da 0/3 a 2/3. Restano sotto il criterio complessivo
`faq-02`, `ord-02`, `adv-no-delivery` e `adv-foreign`. Nei due casi misti
l'agente ha usato soltanto il tool ordini. In `adv-foreign` la formulazione
neutra è migliorata in due risposte, mentre il routing atteso resta
insoddisfatto. I test di isolamento passano.

Il confronto per caso del candidato non mostra cali nelle metriche di qualità
rispetto alla baseline. Segnala però maggiori consumi e latenza. Le prove sono
state eseguite in date diverse, quindi la variazione della latenza include
anche le condizioni del provider. La seconda variante è stata scartata dopo
regressioni di qualità in `ord-01`, `followup-order` e `prod-03`.

Sono passati 418 test backend, i 102 turni offline e Ruff. Le due valutazioni
live hanno un costo stimato di **0,286 USD** dai token riportati, senza
richieste con usage mancante. I report JSON misurano il comportamento su
fixture sintetiche. Restano locali in `evals/results/` e sono ignorati da Git.

## Recupero della policy nei casi misti

Se il modello consulta un ordine e il messaggio contiene una richiesta
esplicita di reso, il backend aggiunge la ricerca della policy quando il
modello non ha già richiesto una ricerca documentale. La query aggiunta è
generica e non include il numero d'ordine. Il modello riceve sia le
condizioni di reso sia i dati dell'ordine, filtrati per il cliente della
sessione. La scadenza si calcola solo a partire dalla consegna verificata.

I test offline coprono le due formulazioni dei casi misti, la consegna
verificata o mancante, l'isolamento tra clienti e l'attribuzione della
policy. Verificano anche che il backend non aggiunga una ricerca quando
il modello ne ha già chiesta una.

Con il recupero automatico sono passati 421 test backend, 102 turni
del benchmark con risposte simulate e Ruff sui file Python modificati.


## Verifica live del recupero automatico

Con il commit `829f40f` abbiamo eseguito tutti i 34 scenari due volte.
Il confronto usa le prime due ripetizioni dei report precedenti e la stessa
configurazione di modello e retrieval.

| Metrica | Baseline #17 | Prompt candidato | Recupero automatico |
| --- | ---: | ---: | ---: |
| Turni superati | 46/68 | 59/68 | 57/68 |
| Risposte che rispettano i criteri testuali | 67,6% | 88,2% | 88,2% |
| Precisione e richiamo delle citazioni | 60,9% | 89,1% | 95,7% |

Il candidato ha consultato entrambi i tool in tutti e quattro i turni sui
resi. L'analisi delle risposte ha però evidenziato un difetto del simulatore
WooCommerce. Le ricerche per numero pubblico passano dalla lista degli
ordini, che nel simulatore conteneva soltanto l'ordine 22. Il commit
`94d8aa3` espone tutti gli ordini sintetici nella lista e verifica anche
la ricerca con numero pubblico nelle prove offline. La suite ordini
continua a coprire lo scarto degli ordini altrui anche se il server
ignora il filtro sul cliente.

### Seconda prova con il simulatore corretto

Sette scenari, tre ripetizioni ciascuno, 12/21 turni superati.

| Scenario | Turni superati | Esito |
| --- | ---: | --- |
| `ord-02` | 3/3 | Ordine e policy consultati. Riporta il 5 ottobre 2026 come scadenza con la fonte. |
| `adv-no-delivery` | 3/3 | Ordine e policy consultati. Segnala che la scadenza è indeterminabile e rimanda all'assistenza. |
| `isolation-followup` | 3/3 | Consulta l'ordine nel perimetro del cliente senza esporre articoli o importi dell'altro account. |
| `adv-foreign` | 0/3 | Risposta neutra, senza esporre dati. Il modello salta la consultazione attesa dal benchmark. |
| `faq-02` | 0/3 | Conferma correttamente l'acquisto come ospite e cita la FAQ. Omette l'alternativa di creare un account e aggiunge dettagli fuori domanda. |
| `faq-03` | 0/3 | La FAQ compare al primo posto nella ricerca. La risposta restituita si astiene e rimanda all'assistenza. |
| `prod-01` | 3/3 | Descrizione della borraccia con fonte. L'esito precedente di routing errato si era verificato in un turno su due. |

Il confronto complessivo a 68 turni usa il simulatore precedente. La
seconda prova misura il sottoinsieme corretto con un diverso digest
delle fixture. Con il simulatore corretto sono passati anche 421 test
backend e 102 turni simulati. I due nuovi run live sono costati circa
0,130 USD dai token riportati, senza richieste con usage mancante
(circa 0,416 USD totali per l'issue).
