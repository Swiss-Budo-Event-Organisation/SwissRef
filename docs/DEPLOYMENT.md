# SwissRef – Deployment on a VPS

This guide deploys the [latest release](https://github.com/Swiss-Budo-Event-Organisation/SwissRef/releases/latest) on one VPS. Wherever it says `X.Y.Z`, use that release's version number. The guide uses two domains: the frontend on `ref.example.org` and the backend (API, admin) on `api.example.org`. Replace both with the real domains. For the one-domain setup with the published images, see [Deployment in the README](../README.md#deployment).

## Overview

SwissRef runs as one Docker Compose stack on the VPS, built from the release tag `vX.Y.Z`. Caddy is the only public entry point and gets the HTTPS certificates for both domains automatically.

> **Important:** with two domains, the frontend image must be **built on the server** (`--build`). The published `swissref-frontend` image is built for the one-domain setup and would call the API on `ref.example.org`, where it doesn't exist.

| Domain | Serves | Everything else |
| --- | --- | --- |
| `ref.example.org` | The React app (frontend) | – |
| `api.example.org` | `/api/*`, `/_allauth/*` (login API), `/static/*`, `/admin` (Django admin) | 404 |

| Service | Role |
| --- | --- |
| `caddy` | Reverse proxy, HTTPS, serves the built frontend. Ports 80, 443/tcp, 443/udp |
| `migrate` | Runs the database migrations once, then exits |
| `django` | Backend (Gunicorn), only reachable through Caddy |
| `celeryworker` | Background jobs, including sending most e-mail |
| `celerybeat` | Scheduled jobs |
| `postgres` | Database (PostgreSQL 19), volume `postgres_data` |
| `valkey` | Job queue and cache, volume `valkey_data` |

## 1. Prerequisites

The VPS needs a public IP, Docker with Compose v2 and git. The frontend is built on the server, so plan at least 2 GB RAM (or add swap).

- Linux VPS (e.g. Debian 13 or Ubuntu 24.04), SSH access with sudo
- Docker Engine and the Compose plugin, from [docs.docker.com/engine/install](https://docs.docker.com/engine/install/). Check: `docker compose version`
- git: `sudo apt install git`
- Firewall (provider firewall and `ufw`, if used), inbound: **80/tcp**, **443/tcp**, **443/udp** (HTTP/3), plus SSH. Nothing else needs to be open: Postgres, Valkey and Django are only on the internal Docker network.
- Outbound: the SMTP port of the mail provider (**587** or **465**). Some VPS providers block outgoing mail ports on new accounts; ask them to unblock it if the mail test in step 7 times out.

## 2. DNS records

Both domains point at the same VPS. Set them up **before** the first start: Caddy requests the certificates right away and fails (and may hit Let's Encrypt's rate limits on retries) if the names don't resolve yet.

| Name | Type | Value | Needed |
| --- | --- | --- | --- |
| `ref.example.org` | A | IPv4 of the VPS | Yes |
| `api.example.org` | A | IPv4 of the VPS | Yes |
| `ref.example.org` | AAAA | IPv6 of the VPS | Only if the VPS has working IPv6 and 80/443 are open on it |
| `api.example.org` | AAAA | IPv6 of the VPS | Same as above |
| `example.org` | CAA | `0 issue "letsencrypt.org"` and `0 issue "zerossl.com"` | Optional; only if you use CAA. Caddy falls back to ZeroSSL |

A TTL of 300 s makes later changes quick. Check from your own machine before starting:

```sh
dig +short A ref.example.org
dig +short A api.example.org
```

Both must print the VPS's IP. A wrong or stale AAAA record breaks certificate issuance even when the A record is right.

**Records for the sender domain of the e-mail** (the domain in `DEFAULT_FROM_EMAIL`, see step 5). Without them, invitations and password resets often land in spam or are rejected. The mail provider gives the exact values:

| Name | Type | Value (example) |
| --- | --- | --- |
| `example.org` | TXT (SPF) | `v=spf1 include:<provider's SPF domain> ~all`; merge with an existing SPF record, there may be only one |
| `<selector>._domainkey.example.org` | TXT or CNAME (DKIM) | Key or target from the mail provider |
| `_dmarc.example.org` | TXT (DMARC) | `v=DMARC1; p=none; rua=mailto:dmarc@example.org` (tighten to `p=quarantine` later) |

No MX record is needed for sending; it only matters if replies to the sender address should be received.

## 3. Get the release

Clone exactly the release tag into `/opt/swissref` and create the settings file from the template.

```sh
sudo git clone --branch vX.Y.Z --depth 1 \
  https://github.com/Swiss-Budo-Event-Organisation/SwissRef.git /opt/swissref
sudo chown -R $USER: /opt/swissref
cd /opt/swissref
cp .env.prod.example .env.prod
chmod 600 .env.prod
```

All later commands run in `/opt/swissref`. Every Compose command needs `--env-file .env.prod -f docker-compose.production.yml`; without `--env-file`, Compose stops with an error. An alias saves typing:

```sh
echo "alias dcp='docker compose --env-file .env.prod -f docker-compose.production.yml'" >> ~/.bashrc
source ~/.bashrc
```

The rest of this guide writes the full command; `dcp` works the same.

## 4. Fill in .env.prod

Every value below must be set; Django refuses to start (`ImproperlyConfigured: X must be set in .env.prod`) if one is missing. Generate the secrets first, then edit the file with `nano .env.prod`.

**Generate the secrets** (a throwaway Python container, so nothing needs to be installed):

```sh
# SECRET_KEY, ALTCHA_HMAC_KEY, POSTGRES_PASSWORD: run once per value
docker run --rm python:3.14-slim python -c "import secrets; print(secrets.token_urlsafe(50))"

# MFA_ENCRYPTION_KEYS
docker run --rm python:3.14-slim sh -c "pip install -q cryptography && python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"

# JWT_PRIVATE_KEY: RSA key on one line, line breaks written as \n
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 | awk 'NF {printf "%s\\n", $0}'; echo
```

**The file** (replace every `<…>`; keep the lines on one line each, no quotes needed):

```sh
SWISSREF_VERSION=X.Y.Z

# Leave CADDYFILE unset: the Caddyfile is mounted from its place in the clone.

DOMAIN=ref.example.org
API_DOMAIN=api.example.org

# Recommended: only these addresses may open https://api.example.org/admin (others get 403),
# such as the address range of your VPN (step 9).
# ADMIN_ALLOWED_IPS=10.8.0.0/24

SECRET_KEY=<token_urlsafe output>
JWT_PRIVATE_KEY=<the one line printed by the openssl command, with its \n>
MFA_ENCRYPTION_KEYS=<Fernet key>
ALTCHA_HMAC_KEY=<token_urlsafe output>

POSTGRES_DB=swissref
POSTGRES_USER=swissref
POSTGRES_PASSWORD=<token_urlsafe output>

EMAIL=smtp+tls://<user>:<url-encoded password>@<smtp host>:587
DEFAULT_FROM_EMAIL=SwissRef <noreply@example.org>
```

What follows from these values without further settings:

- Django accepts requests for both domains and allows cross-origin API calls only from `https://ref.example.org`.
- Links in e-mails point to `https://ref.example.org`.
- Passkeys are bound to `ref.example.org` (`WEBAUTHN_RP_ID`). Don't change it later: that invalidates every registered passkey.
- The frontend is built to call `https://api.example.org`.

Rules for the values:

- **Avoid `$`** in passwords and secrets (Compose and Django both treat it as a variable reference). The generators above never produce one.
- `POSTGRES_PASSWORD` only takes effect when the database volume is first created. Changing it later needs `ALTER USER` in Postgres too.
- **Back up `.env.prod` securely** (password manager or vault). Losing `MFA_ENCRYPTION_KEYS` makes every authenticator app and recovery code unusable; changing `JWT_PRIVATE_KEY` logs everyone out.

**Imprint and privacy page.** The app shows a public page at `/legal`, linked in the footer and on the registration form, with your organisation as the one responsible for the data. Set it before users register:

```sh
ORGANISATION_NAME=Example Association
ORGANISATION_ADDRESS="Example Street 1\n3000 Bern"
ORGANISATION_EMAIL=office@example.org
DATA_LOCATION=Switzerland
```

Values left empty are shown as not provided. `DATA_LOCATION` is shown as written, in every language. After a change, run `up -d`; no build is needed. If you run a changed version of SwissRef, also set `SOURCE_CODE_URL` to where its source is (AGPL-3.0, section 13).

**Shop.** If another organisation runs the shop, set its details as well:

```sh
SHOP_ORGANISATION_NAME=Example Shop
SHOP_ORGANISATION_ADDRESS="Example Street 2\n3000 Bern"
SHOP_ORGANISATION_EMAIL=shop@example.org
SHOP_ORGANISATION_PHONE="+41 31 000 00 00"
SHOP_ORGANISATION_WEBSITE=shop.example.org
SHOP_ORGANISATION_UID=CHE-000.000.000
```

If any of them is set, the imprint names this organisation as the one running the shop, and the footer of the shop's packing list shows these details only, leaving out the empty ones. Otherwise the footer shows the name, address and e-mail address of the operator above.

**Cycle Invoice.** To make the shop's invoices in Cycle Invoice, set the login of an account of its own, without two-factor authentication:

```sh
CYCLE_INVOICE_USERNAME=shop
CYCLE_INVOICE_PASSWORD="..."
```

> [!WARNING]
> Cycle Invoice has no test system. With both set, starting an order creates a real contact and a real draft invoice there.

A draft is confirmed and e-mailed once it is approved on the shop's Invoices page, or right away with `CYCLE_INVOICE_AUTOMATIC=True`. `CYCLE_INVOICE_URL` is `https://inv.sbeo.ch` unless set. Before an order can be passed on, link each item to its product on the page of the item and give it a VAT rate of 0 %; orders with VAT are not passed on. Without both settings, invoices are made by hand.

Have the text of the privacy notice checked before going live. It describes what the software does; you have to know and, where needed, add what only you know, such as your hosting and e-mail providers, the countries they process data in, and how long you keep backups and server logs.

**Push notifications** stay off until the server has a key pair. To turn them on, follow [Push notifications in the README](../README.md#push-notifications), after the first start or before it.

## 5. SMTP settings

SwissRef needs an SMTP account that may send as the address in `DEFAULT_FROM_EMAIL`. Registration confirmation, account approval, invitations, password resets, e-mail changes and the notices about pending accounts all go out this way, sent by the `django` and `celeryworker` containers. Without working mail, nobody can register or reset a password.

| Setting | Value |
| --- | --- |
| `EMAIL`, port 587 (STARTTLS, most providers) | `smtp+tls://<user>:<password>@<host>:587` |
| `EMAIL`, port 465 (implicit TLS) | `smtp+ssl://<user>:<password>@<host>:465` |
| `DEFAULT_FROM_EMAIL` | `SwissRef <noreply@example.org>`: display name and an address the SMTP account may send from |

Everything goes into the one `EMAIL` URL, so **URL-encode special characters** in the user name and password:

| Character | Write |
| --- | --- |
| `@` | `%40` |
| `:` | `%3A` |
| `/` | `%2F` |
| `#` | `%23` |
| `?` | `%3F` |
| `%` | `%25` |
| space | `%20` |

A user name that is an e-mail address becomes e.g. `noreply%40example.org`. Example: `smtp+tls://noreply%40example.org:p%40ss%3Aword@mail.example.org:587`.

Ask the mail provider for: SMTP host, port and TLS mode, user name and password (often an app password), and the SPF/DKIM values for step 2. Prefer a provider built for application mail (e.g. the organisation's mail host or a transactional service) over a personal mailbox, which may limit daily sends.

## 6. Build and start

One command builds both images from the tag and starts the stack. The first build takes several minutes.

```sh
cd /opt/swissref
docker compose --env-file .env.prod -f docker-compose.production.yml up -d --build
```

`--build` is what bakes `https://api.example.org` into the frontend. Never use `pull` for this setup: it replaces the local frontend image with the published one-domain image.

The start order is automatic: Postgres and Valkey → `migrate` (runs the migrations, exits) → `django`, `celeryworker`, `celerybeat` → `caddy` once Django is healthy. Check it:

```sh
docker compose --env-file .env.prod -f docker-compose.production.yml ps -a
```

Expected: `migrate` *Exited (0)*, `django` *Up (healthy)*, all others *Up*. Then watch Caddy get the certificates:

```sh
docker compose --env-file .env.prod -f docker-compose.production.yml logs -f caddy
```

Look for `certificate obtained successfully` for both `ref.example.org` and `api.example.org` (Ctrl+C to stop following). If `caddy` isn't starting, `django` isn't healthy yet: see `logs django migrate`.

## 7. First administrator and mail test

Create the first administrator, then send a test e-mail to an address you can read.

```sh
docker compose --env-file .env.prod -f docker-compose.production.yml exec django python manage.py createsuperuser
docker compose --env-file .env.prod -f docker-compose.production.yml exec django python manage.py sendtestemail you@example.org
```

The test mail must arrive, and not in spam. If the command hangs or fails, see Troubleshooting. The administrator logs in to the admin at `https://api.example.org/admin/`.

## 8. Smoke test

Tick these off before handing the system over.

- [ ] `https://ref.example.org` shows the app with a valid certificate; the footer shows the version you deployed
- [ ] `http://ref.example.org` redirects to HTTPS
- [ ] `https://api.example.org/admin/` opens the admin login, and the administrator can log in (or 403 from addresses outside `ADMIN_ALLOWED_IPS`, if set)
- [ ] `https://api.example.org/` answers 404, and `https://ref.example.org/api/` shows the frontend, not the API (expected: each domain serves only its own part)
- [ ] In the browser's developer tools (Network tab) on `ref.example.org`, the API requests go to `api.example.org` and the console shows no CORS errors
- [ ] Registering a test account sends the confirmation e-mail, and its link opens `https://ref.example.org`
- [ ] Password reset of the test account sends an e-mail that works

## 9. After it works

**Roles.** The first administrator can do everything. Give the others their rights by adding them to groups, in the app's user management or the admin: **System Administrators** for those who manage all events and users, and **Shop logistics** for those who run the shop. Every user can order in the shop already.

Each competition category (such as National or Region 1) has four groups:

- `<category>`: members, who may apply for its competitions.
- `<category> Admin`: manage its events, competitions, applications and invitations, and give contest feedback. To enter grades, they must also be in an observer group.
- `<category> Observer`: view the same without managing it. To enter grades at an event, they must be invited to it as observer.
- `<category> Viewer`: only read the applications, invitations (drafts too) and attendance of its competition days, and the accommodation requests of these events.

The ranking of the referees is shown to nobody until you add them to one of its two groups:

- **Ranking Viewer:** the ranking.
- **Detailed Ranking Viewer:** the ranking and the view with the grade at each event.

The examiner groups (**Examiner International**, **Examiner National**, **Examiner Regional**) record exams for the licences of their level.

The migrations add the Swiss VAT rates; check them in the admin before the first invoice.

**HSTS.** Django and Caddy (for the frontend) start with a 60-second HSTS header, so a mistake with HTTPS is quickly undone. It covers subdomains too. Once everything in step 8 works, add this line to `.env.prod` and apply it with `up -d` (no `--build` needed):

```sh
SECURE_HSTS_SECONDS=31536000
```

**Content Security Policy.** Caddy sends the frontend's policy as `Content-Security-Policy-Report-Only`, so a violation only shows in the browser's console (open the developer tools, log in, and visit the events, grades, expense sheet, shop and downloads). When none is reported, change the header's name in `compose/production/caddy/Caddyfile` to `Content-Security-Policy` and run `docker compose --env-file .env.prod -f docker-compose.production.yml restart caddy` (`up -d` doesn't notice a changed file).

**Admin behind a VPN (recommended).** The Django admin can change every user, group and permission, so keep it off the open internet even though its login asks for the second factor. Make it reachable only through a VPN: set `ADMIN_ALLOWED_IPS` in `.env.prod` to the address range your VPN gives its clients, then apply it with `up -d`:

```sh
ADMIN_ALLOWED_IPS=10.8.0.0/24
```

Caddy then answers `/admin` with 403 for every other address; the app and the API stay open. Caddy checks the address it sees, so the VPN must reach the server directly, not through a proxy or load balancer in front of Caddy. Without the setting, everyone may open the admin login.

**Backups.** Back up the database daily, e.g. from cron, and copy the files off the server. Keep `.env.prod` in a safe place too (step 4).

```sh
sudo install -d -m 700 -o $USER /var/backups/swissref   # once
cd /opt/swissref
docker compose --env-file .env.prod -f docker-compose.production.yml exec -T postgres \
  pg_dump -U swissref -d swissref | gzip > /var/backups/swissref/$(date +%F).sql.gz
```

Use the `POSTGRES_USER` and `POSTGRES_DB` values from `.env.prod`. The `caddy_data` volume (certificates) needn't be backed up: Caddy gets new ones on its own.

## 10. Updates

Check out the new tag, set the version, and rebuild. The migrations run on their own before the app starts. Read the release notes first, for breaking changes above all, and take a database backup.

```sh
cd /opt/swissref
git fetch --depth 1 origin tag vX.Y.Z
git restore compose/production/caddy/Caddyfile   # drops your edit, see below
git checkout vX.Y.Z
# compare .env.prod with the new .env.prod.example for new settings
nano .env.prod   # SWISSREF_VERSION=X.Y.Z
docker compose --env-file .env.prod -f docker-compose.production.yml up -d --build
```

If you enforced the Content Security Policy (step 9), change the header's name in the new `Caddyfile` again and run `restart caddy`.

A change of `API_DOMAIN` or `DOMAIN` also needs `up -d --build`, since the frontend has the API address built in.

### Upgrading from 1.2

- **Ranking:** it is no longer shown to every signed-in user, nor by a role in a category. Add those who may see it to **Ranking Viewer** or **Detailed Ranking Viewer** (step 9).

### Upgrading from 1.0 to 1.1

The database needs no manual step: the migrations run on their own. Besides the steps above:

- **Your own API clients:** some API endpoints were removed, and confirming expenses now needs the amounts being confirmed. The app itself is not affected, but pages left open during the update have to be reloaded.
- **Settings:** the [imprint and privacy page](#4-fill-in-envprod) is new, so set the `ORGANISATION_…` values and `DATA_LOCATION` (with one domain, see `.env.prod.example`).
- **Shop:** it is new and open to every user. Add the people who run it to the group **Shop logistics** and check the VAT rates (step 9).

## Troubleshooting

Most problems show in the logs: `docker compose --env-file .env.prod -f docker-compose.production.yml logs <service>` (`caddy`, `django`, `migrate`, `celeryworker`).

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Compose stops with `set SWISSREF_VERSION in .env.prod` or `run docker compose with --env-file` | `--env-file .env.prod` missing | Add it (or use the `dcp` alias) |
| `django` keeps restarting, log shows `ImproperlyConfigured: X must be set in .env.prod` | That value is empty | Fill it in, run `up -d` |
| `caddy` never starts | `django` isn't healthy (often a failed `migrate` or a wrong Postgres password) | `logs migrate django` |
| Browser shows a certificate error; Caddy log shows ACME/challenge errors | DNS not pointing at the VPS (check AAAA too), or 80/443 blocked | Fix DNS or firewall, then `restart caddy` |
| Django answers `Bad Request (400)` | Request for a host other than `DOMAIN`/`API_DOMAIN` | Check both values in `.env.prod` |
| App loads, but login fails; Network tab shows requests to `ref.example.org/api/...` that answer with the app's page or an error | Frontend image built without `API_DOMAIN` (published image pulled, or no `--build`) | `up -d --build` |
| CORS errors in the browser console | `DOMAIN` differs from the address in the browser (e.g. `www.`) | Open exactly `https://ref.example.org`, or fix `DOMAIN` |
| `sendtestemail` hangs, then times out | Outgoing SMTP port blocked by the VPS provider, or wrong port/TLS mode | Ask the provider; try 587 with `smtp+tls://` or 465 with `smtp+ssl://` |
| `sendtestemail` fails with an authentication error | Wrong credentials, or special characters not URL-encoded | Encode as in step 5 |
| Mails arrive in spam | SPF, DKIM or DMARC missing for the sender domain | Records in step 2 |
| `sendtestemail` works, but registration mails don't arrive | `celeryworker` not running | `ps`, then `logs celeryworker` |
