# Running with Docker

`compose.yaml` starts PostgreSQL, the dashboard and the API, and has two one-time jobs: load AdventureWorks, and run the
pipeline. It is a local demo, not a production deployment.

## Steps

1. Copy `.env.example` to `.env` and set `DB_PASSWORD`. Compose uses only the password from this file (and the ports, if you set them). It becomes the
   password of the new database in the container and has nothing to do with a PostgreSQL you already have.
2. Load the data, once:

   ```bash
   docker compose run --rm load-data
   ```

3. Train the models and write the results. Repeat this whenever you want a new run:

   ```bash
   docker compose run --rm pipeline
   ```

4. Start the dashboard (http://localhost:8501) and the API (http://localhost:8000/docs):

   ```bash
   docker compose up -d --wait
   ```

These are separate commands on purpose. The first downloads third-party data and the second trains models, and neither
should happen as a side effect of starting a dashboard. If you start the dashboard first, it says that there are no results
yet.

| To | Run |
|---|---|
| Stop, keep everything | `docker compose down` |
| Stop and delete the database, results **and recorded decisions** | `docker compose down --volumes` |
| Rebuild after a code change | `docker compose build pipeline` |
| Open a SQL prompt | `docker compose exec db psql -U postgres -d Adventureworks` |
| Use other ports | set `DASHBOARD_PORT` and `API_PORT` in `.env` |

**To check the setup without touching your data,** run `python -m scripts.smoke_test --disposable` (or `make docker-smoke-test`).
It creates a second stack with its own database and ports, tests it from the download to a recorded decision, and deletes it.

## AdventureWorks and its license

| Part | Publisher | License |
|---|---|---|
| CSV data ("AdventureWorks OLTP install script") | Microsoft, [sql-server-samples](https://github.com/microsoft/sql-server-samples) | MIT, stated for the repository |
| PostgreSQL version of the install script | Lorin Thwaits, [AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres) | MIT |

MIT allows redistribution if the notice is kept. The data archive itself carries no license file, though, so this project
does not repackage it: neither the repository nor any image contains AdventureWorks. `load-data` downloads both parts from
their publishers to your computer when you run it.

The loader checks each download against the SHA-256 of the version this setup was tested with. If Microsoft publishes a new
archive, it stops and prints both values. Look at the new release, and if you accept it, pass the new value:

```bash
docker compose run --rm -e AW_DATA_SHA256=<new value> load-data
```

**Dates.** Microsoft's current archive holds the same orders as the classic one, 11 years later (May 2022 to June 2025). The
pipeline handles both. Months fall on slightly different days, so the figures move a little:

| | Classic dates (README) | Current archive |
|---|---:|---:|
| Forecast error (WAPE) | 17.5% | 17.6% |
| Demand inside the forecast range | 85.4% | 85.4% |
| Service level in the backtest | 95.7% | 95.5% |
| Recommended orders | $575,073 | $569,693 |
| High-priority actions | 61 | 61 |

## How it is set up

- **Images contain code only.** `.dockerignore` starts by excluding everything, so `.env`, extracted data and trained models
  cannot end up in an image by accident. The application runs as a normal user, not as root.
- **Password.** It is passed when a container starts. Anyone who can run Docker commands on the computer can read it there.
  The API does not receive it, because it does not use the database.
- **Ports** are open on this computer only (`127.0.0.1`), because nothing has a sign-in. The database port is not published.
- **Start order.** The dashboard and both jobs wait until PostgreSQL accepts connections over the network, not only until its
  container runs. The dashboard and the API have health checks of their own.
- **A failed load leaves nothing behind.** The data goes into a temporary database that gets its final name at the end, and
  running the job again starts over. If the database exists, the job does nothing.
- **Results** live in volumes that the dashboard and the API can only read. Decisions are in the database.
- Times inside the containers are UTC.

## What was tested

With the current archive, on Linux with Docker 29 and Compose 5: building, starting without results, the full load, a second load, a wrong
checksum, an interrupted load, two pipeline runs, a decision in the dashboard, a restart, and a stopped database.

The official `postgres:16` and `python:3.13-slim` images could not be downloaded in the test environment. The test used
stand-ins built from Ubuntu packages with the same versions and the official PostgreSQL start script. **A run on the official
images, and on Docker Desktop for Windows, is still open.**
