# Deploy della demo su VPS

Il workflow [Deploy demo VPS](../../.github/workflows/deploy-demo.yml) si
avvia da **Actions → Deploy demo VPS → Run workflow** sul branch `main`.
Controlla che la CI di quel commit sia terminata con successo e attende
l’approvazione nell’ambiente GitHub `demo-vps`.

GitHub passa lo SHA al VPS via SSH. La chiave dedicata esegue soltanto
[lo script di deploy](deploy-api.sh), installato sul server in
`/usr/local/sbin/trama-deploy-api`. Lo script controlla lo SHA rispetto a
`main`, costruisce l’immagine FastAPI e aspetta che `/ready` risponda.
Se il controllo fallisce, ripristina l’immagine precedente.

Questo workflow aggiorna **FastAPI**. WordPress, il widget, le configurazioni
Docker Compose e Caddy, l’indice Chroma e i volumi del negozio sono gestiti
separatamente sul VPS. Il deploy non avvia il seed né l’indicizzazione.

L’ambiente GitHub è riservato a `main` e richiede un’approvazione. I suoi
segreti sono `DEMO_SSH_KEY` e `DEMO_KNOWN_HOSTS`. La password della demo,
la chiave OpenAI e i segreti applicativi risiedono sul VPS.
