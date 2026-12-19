# Deploy della demo su VPS

La demo usa [docker-compose.yml](../../docker-compose.yml) e un file
aggiuntivo sul VPS. La repo contiene l'[esempio Compose](../../compose.public.example.yml)
e il [Caddyfile di esempio](Caddyfile.example). Caddy pubblica le porte 80 e
443, gestisce HTTPS e l'accesso alla demo e inoltra le richieste a WordPress.
FastAPI, ChromaDB e MariaDB sono raggiunti tramite la rete Docker.

Per visualizzare i servizi risultanti con Compose 2.24.4 o successivo,
impostare le variabili richieste in un file di ambiente privato e usare:

```bash
docker compose --env-file .env -f docker-compose.yml -f compose.public.example.yml config --services
```

Dopo un aggiornamento di `main`, [Deploy demo VPS](../../.github/workflows/deploy-demo.yml)
si avvia al completamento di CI o WordPress plugin. Il deploy parte quando
entrambe le suite sono passate per lo stesso commit e il commit è ancora
in cima a `main`. È disponibile anche **Actions → Deploy demo VPS → Run workflow**
sul branch `main`, con gli stessi controlli.

GitHub passa lo SHA al VPS via SSH. La chiave dedicata esegue soltanto
[lo script di deploy](deploy-api.sh), installato sul server in
`/usr/local/sbin/trama-deploy-api`. Lo script verifica il commit rispetto
a `main`, costruisce l'immagine FastAPI e prepara lo ZIP del plugin dallo
stesso commit. Aggiorna l'API, attende il suo health check, poi sostituisce
il plugin WordPress e verifica che la route della cronologia raggiunga
il backend. Un controllo fallito ripristina la directory plugin e
l'immagine API precedenti. Il deploy serializza le richieste e salta uno
SHA già pubblicato.

Il workflow aggiorna FastAPI, il plugin e il widget incluso. L'immagine
WordPress/PHP, Docker Compose, Caddy, l'indice Chroma e i volumi del negozio
sono gestiti separatamente sul VPS. Il deploy non avvia il seed né
l’indicizzazione.

L’ambiente GitHub `demo-vps` è riservato a `main`. I suoi segreti sono
`DEMO_SSH_KEY` e `DEMO_KNOWN_HOSTS`. La password della demo, la chiave
OpenAI e i segreti applicativi risiedono sul VPS.
