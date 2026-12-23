# Second Brain on one OVH VM

Use the `main-demo` branch and Docker Engine with Compose v2.25 or newer. The demo uses its own network and volumes. Start it from the repository root. Leave the development Compose stack off the public VM.

## First launch

1. Point the demo domain to the VM. Allow inbound TCP 80 and 443 for Caddy and restrict SSH to your administration address. Keep the API and database ports private. Caddy needs the domain and public ports for [automatic HTTPS](https://caddyserver.com/docs/automatic-https).
2. Create the private settings file on the VM.

   ```sh
   umask 077
   cp -n .env.demo.example .env.demo
   openssl rand -hex 32
   ```

3. Edit `.env.demo`. Set `SITE_ADDRESS` to your hostname, such as `brain.example.org`. Run the random command three times and use distinct values for the signing key and two passwords. Set the Wiro and Voyage credentials. Keep the passwords with the persisted volumes. The supplied vectors use `voyage-4`.
4. Start the stack. The API runs migrations and checks all three databases before the web container starts.

   ```sh
   docker compose --env-file .env.demo -f compose.demo.yaml up -d --build --wait
   docker compose --env-file .env.demo -f compose.demo.yaml ps
   ```

5. Open the HTTPS site in a new browser profile. Click **Open Second Brain**, open **Note graph**, then **Ask notes**. Try “What gift did I plan for Mom, and where can I buy it?” The notes link a rosemary plant to Green Corner, where it costs 12 dinars. Public login, registration and API documentation paths return 404.

## Limits and retention

| Scope | Default |
|---|---|
| Each client IP per minute | 120 API requests, including up to 10 guest openings or renewals and 10 chat requests |
| Each guest | 30 saved notes including 10 editable examples |
| Each guest per UTC day | 20 questions and 30 saves, edits or manual retries combined |
| All guests per UTC day | 500 AI jobs and 200 new sessions, set by `DEMO_DAILY_JOBS` and `DEMO_DAILY_GUESTS` |
| Inactivity | Access expires after 24 hours. The worker checks every minute and retries incomplete cleanup across PostgreSQL, Chroma and Neo4j. |

Daily allowances persist across restarts. An accepted job can make multiple provider calls, including automatic retries. Failed jobs still count. Use provider spending limits for a monetary ceiling. Reading, deleting, replaying a saved draft ID and provisioning examples consume no AI jobs. Use fictional data because chat and new notes go to external providers.

Keep one API process behind Caddy. Per-minute counters live in that process and reset on restart. The proxy replaces forwarded client addresses and the API trusts the proxy. Never publish the API port directly.

## Operations

Repeat the launch command after updating the code or settings. To check startup or stop the stack while retaining the data and certificate volumes, use the appropriate command below.

```sh
docker compose --env-file .env.demo -f compose.demo.yaml logs --tail=60 api web
docker compose --env-file .env.demo -f compose.demo.yaml down
```

To change the fictional notes or embedding model, update `backend/samples/everyday.json` and the development model settings, run `python -m backend.scripts.embed_samples` from a configured development environment, then rebuild with the matching demo model. This makes one paid Voyage batch request. Existing guests keep their own copies. Changing the embedding model for a populated deployment also requires reindexing its existing vectors.
