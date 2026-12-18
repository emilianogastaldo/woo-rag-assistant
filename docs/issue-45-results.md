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
il modello ne ha già chiesta una. La verifica della risposta generata nei
casi misti e delle FAQ resta da fare con un nuovo confronto live.

Con il recupero automatico sono passati 421 test backend, 102 turni
del benchmark con risposte simulate e Ruff sui file Python modificati.
