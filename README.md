# আমাদের মেকানিক (Amader Mechanic) 🇧🇩🚗🔧

> **Production-Oriented Roadside Assistance Marketplace & SaaS Platform for Bangladesh**
> Connecting breakdown vehicles with verified mechanics, towing operators, recovery services, garages, and corporate fleet managers across Bangladesh.

---

## 🏛 Platform Architecture

```
Amader Mechanic/
├── backend/            # Django 4.2 + PostGIS 15 + Django REST Framework + Celery
│   ├── apps/
│   │   ├── accounts/          # Phone OTP authentication & JWT sessions
│   │   ├── roles_permissions/ # Fine-grained RBAC (Customer, Provider, Dispatcher, Admin)
│   │   ├── vehicles/          # Multi-category vehicle profiles (Bike, Car, Van, Bus, Truck)
│   │   ├── service_catalog/   # Breakdown service categories & pricing tiers
│   │   ├── providers/         # Mechanic profiles, skills, verification states, service radius
│   │   ├── service_requests/  # 15-state lifecycle state machine & incident location
│   │   ├── dispatch/          # Geospatial matching engine, offer timeouts & atomic assignment
│   │   ├── pricing_quotes/    # Fixed-precision decimal quotes & customer approval flow
│   │   ├── payments/          # Multi-gateway (bKash Tokenized, SSLCommerz, Nagad RSA/AES)
│   │   ├── financial_ledger/  # Double-entry ledger, BEFTN CSV exporter & OTP-protected payout
│   │   └── notifications/     # SMS normalization, Unicode/Bengali billing & Celery pipeline
│   └── config/                # Modular settings & OpenAPI 3 (drf-spectacular)
├── customer-web/       # Next.js 14 App Router customer booking & live tracking portal
├── admin-web/          # Next.js 14 dispatch command center & KYC verification dashboard
├── customer-mobile/    # React Native / Expo customer mobile app (Emergency breakdown wizard)
├── provider-mobile/    # React Native / Expo provider app (Earnings, wallet, OTP payout wizard)
└── infra/docker/       # PostGIS 15 + Redis 7 Docker compose
```

---

## 🚀 Quick Start (local development)

Requirements: Docker, Python 3.12, Node.js 20.

### 1. Database & Redis
```bash
docker compose -f infra/docker/docker-compose.yml up -d db redis
```

### 2. Backend API
GeoDjango needs the GDAL library on your machine (Ubuntu: `sudo apt install gdal-bin libgdal-dev`, macOS: `brew install gdal`, Windows: install OSGeo4W, or use the Docker option below).
```bash
cd backend
cp .env.example .env          # set POSTGRES_PASSWORD=local_dev_password
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_pilot_data --with-demo-users
python manage.py runserver 0.0.0.0:8000
```
- API docs: http://localhost:8000/api/docs/
- Login works with phone OTP. With `OTP_DEBUG_ECHO=True` in `.env` the code is returned in the API response, so no SMS gateway is needed locally.

**Or run the whole backend in Docker** (API + Celery worker + beat):
```bash
cp backend/.env.example backend/.env
docker compose -f infra/docker/docker-compose.yml up -d --build
docker compose -f infra/docker/docker-compose.yml exec api python manage.py seed_pilot_data --with-demo-users
```

### 3. Customer website (http://localhost:3005) and admin dashboard (http://localhost:3001)
```bash
cd customer-web && npm install && npm run dev
cd admin-web && npm install && npm run dev
```

### 4. Mobile apps (Expo SDK 58)
`customer-mobile` is the customer app, `provider-mobile` is the mechanic (partner) app.
```bash
cd customer-mobile
cp .env.example .env     # EXPO_PUBLIC_API_URL=http://<your computer's LAN IP>:8000/api/v1
npm install
npx expo start           # scan the QR code with the Expo Go app (or press w for the browser)
```
Same for `provider-mobile`. On a phone, `localhost` means the phone itself, so use your computer's LAN IP and run Django with `runserver 0.0.0.0:8000`. For store builds use EAS Build (`npx eas build`).

### Tests
```bash
cd backend && pytest
```
GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests against PostGIS, builds the backend Docker image and builds both websites on every pull request.

---

## 🌐 Production deployment

The backend ships as a Docker image (`backend/Dockerfile`, served by gunicorn, static files by whitenoise). It needs PostgreSQL with PostGIS and Redis; any host that runs containers works (Railway, Render, Fly.io, a VPS with Docker Compose).

Required environment variables in production:

| Variable | Example |
|----------|---------|
| `DEBUG` | `False` |
| `SECRET_KEY` | a long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`) |
| `ALLOWED_HOSTS` | `api.amader-mechanic.com` |
| `CORS_ALLOWED_ORIGINS` | `https://amader-mechanic.com,https://admin.amader-mechanic.com` |
| `CSRF_TRUSTED_ORIGINS` | `https://api.amader-mechanic.com` |
| `DATABASE_URL` (or `POSTGRES_HOST` / `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD`) | database connection, e.g. Neon's URL with `?sslmode=require` |
| `REDIS_URL`, `CELERY_BROKER_URL`, `USE_REDIS_CACHE=True`, `CELERY_ALWAYS_EAGER=False` | cache and background jobs |
| `ACTIVE_SMS_GATEWAY` + `GREENWEB_SMS_TOKEN` or `BULKSMSBD_API_KEY` | OTP and alerts |
| `BKASH_*`, `NAGAD_*`, `SSLCOMMERZ_*` | live payment credentials |

Run `python manage.py migrate` on each release, and run the `worker` and `beat` processes next to the API (see `infra/docker/docker-compose.yml`). The websites are standard Next.js apps and can be deployed to Vercel with `NEXT_PUBLIC_API_URL` pointing at the API.

### Recommended setup: Vercel + Railway + Neon

- **Database:** Neon Postgres. Run `CREATE EXTENSION postgis;` once, then set `DATABASE_URL` to the pooled connection string.
- **Redis:** a Railway Redis service (or Upstash). Use its URL for `REDIS_URL` and `CELERY_BROKER_URL`.
- **API (Railway):** new service from this repo, *Root Directory* `backend`. `backend/railway.json` builds the Dockerfile, runs migrations before each deploy and checks `/healthz/`. Add `healthcheck.railway.app` to `ALLOWED_HOSTS`.
- **Worker (Railway):** a second service from the same repo, *Root Directory* `backend`, *Config file* `/backend/railway.worker.json` (Celery worker with beat embedded). Same variables as the API.
- **Websites (Vercel):** two projects from this repo with *Root Directory* `customer-web` and `admin-web`, each with `NEXT_PUBLIC_API_URL=https://<api-domain>/api/v1`.

---

## 🔐 Security & Financial Controls
- **Zero Raw Floating-Point Arithmetic**: All fees, commissions, and VAT use Python `Decimal` / fixed-precision.
- **Atomic Concurrency Protection**: Race conditions on dispatch offers are locked via `select_for_update()`.
- **Payout Protection**: 6-digit OTP verification with 5-minute TTL, 60s cooldown, 3-attempt brute-force lock, and constant-time compare (`secrets.compare_digest`).
- **Verified Payment Handshakes**: Server-to-server webhook verification for bKash, Nagad, and SSLCommerz.

---

## 📄 License & Attribution
Developed for **Amader Mechanic Technologies BD**. All rights reserved.
