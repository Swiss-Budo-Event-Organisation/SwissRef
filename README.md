# SwissRef

[![CI](https://github.com/Swiss-Budo-Event-Organisation/referee_system/actions/workflows/django.yml/badge.svg?branch=main)](https://github.com/Swiss-Budo-Event-Organisation/referee_system/actions/workflows/django.yml?query=branch%3Amain)
[![Release](https://github.com/Swiss-Budo-Event-Organisation/referee_system/actions/workflows/release.yml/badge.svg)](https://github.com/Swiss-Budo-Event-Organisation/referee_system/actions/workflows/release.yml)
[![Latest release](https://img.shields.io/github/v/release/Swiss-Budo-Event-Organisation/referee_system?include_prereleases&sort=semver)](https://github.com/Swiss-Budo-Event-Organisation/referee_system/releases)
[![Docker images](https://img.shields.io/badge/ghcr.io-images-2496ED?logo=docker&logoColor=white)](https://github.com/orgs/Swiss-Budo-Event-Organisation/packages?repo_name=referee_system)

> [!WARNING]
> **Work in progress.** This project is under active development and not yet stable. Features, structure and setup can change at any time, including breaking changes, without prior notice.

A web application for organising referees at budo (judo) events. Referees apply for events, and organisers manage applications, invitations and referee qualifications.

The project consists of a Django backend with a REST API and a React frontend. Everything runs in Docker containers.

## Getting started

You only need [Docker](https://docs.docker.com/get-docker/) with Compose.

```sh
git clone https://github.com/Swiss-Budo-Event-Organisation/referee_system.git
cd referee_system
docker compose up --build
```

This starts the development stack with all the services it needs. Once it is running:

| What | Where |
|---|---|
| Web app | http://localhost:8080 |
| API | http://localhost:8000/api/ |
| Admin interface | http://localhost:8000/admin/ |

The database is set up automatically on startup. To log in, create an admin user:

```sh
docker compose exec app-backend uv run --no-sync manage.py createsuperuser
```

Code changes in `backend/` and `frontend/` take effect without restarting. The one exception is the Celery worker and scheduler: they don't reload, so restart them after changing backend code:

```sh
docker compose restart celery beat
```

After changing dependencies, rebuild with:

```sh
docker compose up --build -V
```

To stop the stack, run `docker compose down`. Add `-v` to also delete the development data.

## Running the tests

With the development stack running:

```sh
docker compose exec app-backend uv run --no-sync manage.py test   # backend
docker compose exec app-frontend npm test                          # frontend
```

For a coverage report, run the backend with `uv run --no-sync coverage run manage.py test` and then `uv run --no-sync coverage html` (report in `backend/htmlcov/`), and the frontend with `npm run coverage` (report in `frontend/coverage/`). [CONTRIBUTING.md](CONTRIBUTING.md#test-coverage) has the details.

The backend tests use their own temporary database, so they don't touch your development data. They can also run without Docker. CI runs more checks than the tests; [CONTRIBUTING.md](CONTRIBUTING.md#checks) lists them with the commands to run them locally.

The frontend has its own notes in [frontend/README.md](frontend/README.md).

## Deployment

The production setup runs the published images from GitHub's registry and serves the app over HTTPS. The server needs Docker with Compose, but no clone of the repository:

- `ghcr.io/swiss-budo-event-organisation/swissref-backend`: Django, the Celery worker and beat
- `ghcr.io/swiss-budo-event-organisation/swissref-frontend`: Caddy with the built frontend

Each [release](https://github.com/Swiss-Budo-Event-Organisation/referee_system/releases) publishes both with its version as the tag, such as `0.3.0-alpha.1`. The release also lists the software in each image as an SBOM in CycloneDX JSON, such as `swissref-backend-0.3.0-alpha.1.cdx.json`.

1. Put these files from the release you deploy into one folder on the server:
   - [`docker-compose.production.yml`](docker-compose.production.yml)
   - [`.env.prod.example`](.env.prod.example), saved as `.env.prod`
   - [`compose/production/caddy/Caddyfile`](compose/production/caddy/Caddyfile), next to the compose file
2. Fill in every value in `.env.prod`. It contains secrets and is never committed. `SWISSREF_VERSION` picks the images. Set `CADDYFILE=./Caddyfile`, so Compose mounts the Caddyfile next to the compose file into the Caddy container. Without the file, the container doesn't start.
3. Get the images and start:
   ```sh
   docker compose --env-file .env.prod -f docker-compose.production.yml pull
   docker compose --env-file .env.prod -f docker-compose.production.yml up -d
   ```
   Pass `--env-file .env.prod -f docker-compose.production.yml` to every other `docker compose` command for production too, such as `logs`, `exec` or `down`. Without `--env-file`, Compose stops with an error.
4. Create the first administrator:
   ```sh
   docker compose --env-file .env.prod -f docker-compose.production.yml exec django python manage.py createsuperuser
   ```
5. Check that e-mail works, since registration, invitations and password resets depend on it:
   ```sh
   docker compose --env-file .env.prod -f docker-compose.production.yml exec django python manage.py sendtestemail you@example.ch
   ```

To update, set `SWISSREF_VERSION` to the new version and run `pull` and `up -d` again. The migrations run on their own before the app starts.

### Push notifications

The app can be installed on phones and computers from the browser, and it sends push notifications about invitations, applications and accounts awaiting approval. Users turn them on per device in their profile and choose which ones they get. Push notifications stay off until the server has a key pair:

```sh
docker compose --env-file .env.prod -f docker-compose.production.yml run --rm django python manage.py vapid_keys
```

Put the two lines it prints into `.env.prod`, set `VAPID_SUBJECT` to a contact address such as `mailto:office@example.ch`, and run `up -d` again. Keep the keys: new ones turn push notifications off on every device until the users turn them on again. On iPhone and iPad, push notifications only work once SwissRef is added to the home screen.

### One domain or two

The one Caddyfile covers both setups, depending on `API_DOMAIN`:

- **One domain**, the default: leave `API_DOMAIN` empty or set it to `DOMAIN`. The frontend and the backend share `DOMAIN`, with the API under `/api`. This works with the published images.
- **Two domains**: set `API_DOMAIN` to a domain of its own, such as `api.example.ch` next to `example.ch`, and point both domains at the server. Caddy then serves only the frontend on `DOMAIN` and only the backend on `API_DOMAIN`. The frontend is built with the API address, so the published frontend image doesn't work here: deploy from a clone and add `--build` to `up`, also after changing `API_DOMAIN`. [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) walks through this setup step by step, with the DNS records and the SMTP settings.

The Django admin (`/admin`) has a section of its own in the [Caddyfile](compose/production/caddy/Caddyfile). We recommend making it reachable only through a VPN: set `ADMIN_ALLOWED_IPS` to the VPN's address range (or other addresses, such as an office); everyone else gets 403, while the API stays reachable. [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#9-after-it-works) has the details.

### Building the images yourself

From a clone, `up -d --build` builds both images instead of pulling them, still under the names of `SWISSREF_VERSION`. Leave `CADDYFILE` empty: the Caddyfile is then mounted from its place in the clone.

The comments in `.env.prod.example` and `docker-compose.production.yml` give the details.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

GNU Affero General Public License v3.0 (AGPL-3.0). See [LICENSE](LICENSE).

If you run a modified version of SwissRef as a network service, the AGPL requires you to offer its users the corresponding source code of your version.

---

This repository was built with AI assistance.
