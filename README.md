# Distributed URL Shortener

A scalable URL shortening service built with **FastAPI**, **PostgreSQL**, **Redis**, and **Docker**. Features analytics, JWT authentication, admin management, rate limiting, and full observability with Prometheus & Grafana.

## Features

- **URL Shortening** — Generate short URLs with Base62 encoding or custom aliases
- **JWT Authentication** — User registration, login, and profile management
- **Rich Analytics** — Click tracking with browser, device, OS, country, and daily stats
- **Admin Dashboard** — System-wide stats, user management, URL blocking
- **Redis Caching** — Sub-millisecond redirect latency with cache-first architecture
- **Rate Limiting** — Redis-backed fixed-window rate limiting (per-user & per-IP)
- **Monitoring** — Prometheus metrics + Grafana dashboards
- **Docker Deployment** — Full Docker Compose stack with 6 services

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, FastAPI |
| Database | PostgreSQL 16 |
| Cache | Redis 7 |
| ORM | SQLAlchemy 2.0 (async) |
| Auth | JWT (python-jose), bcrypt (passlib) |
| Migrations | Alembic |
| Reverse Proxy | Nginx |
| Monitoring | Prometheus, Grafana |
| Containerization | Docker, Docker Compose |

## Quick Start

### 1. Clone and configure

```bash
git clone <repository-url>
cd "Distributed URL Shortener"
cp .env.example .env
# Edit .env with your settings (especially SECRET_KEY)
```

### 2. Run with Docker Compose

```bash
docker-compose up -d
```

This starts all 6 services:
- **App**: http://localhost:8000
- **Swagger Docs**: http://localhost:8000/docs
- **Nginx**: http://localhost:80
- **Prometheus**: http://localhost:9090
- **Grafana**: http://localhost:3000 (admin/admin)

### 3. Run database migrations

```bash
docker-compose exec app alembic upgrade head
```

### 4. Run locally (development)

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start PostgreSQL and Redis (via Docker or locally)
docker-compose up -d postgres redis

# Run migrations
alembic upgrade head

# Start the app
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## API Endpoints

### Authentication
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/auth/register` | Register a new user |
| POST | `/auth/login` | Login and get JWT token |
| GET | `/auth/me` | Get current user profile |
| PUT | `/auth/me` | Update profile |

### URL Management
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/urls` | Create shortened URL |
| GET | `/api/urls` | List your URLs |
| GET | `/api/urls/{code}` | Get URL details |
| PUT | `/api/urls/{code}` | Update destination URL |
| DELETE | `/api/urls/{code}` | Delete (soft) a URL |
| GET | `/{code}` | **Redirect** to original URL |

### Analytics
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/analytics/{code}` | Full analytics |
| GET | `/api/analytics/{code}/daily` | Daily click stats |
| GET | `/api/analytics/{code}/browsers` | Browser distribution |
| GET | `/api/analytics/{code}/devices` | Device distribution |
| GET | `/api/analytics/{code}/countries` | Country distribution |

### Admin
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/admin/dashboard` | System-wide stats |
| GET | `/api/admin/users` | List all users |
| PUT | `/api/admin/users/{id}/toggle` | Toggle user status |
| GET | `/api/admin/urls` | List all URLs |
| PUT | `/api/admin/urls/{code}/block` | Block/unblock URL |

## Architecture

```
Client → Nginx (port 80)
           ↓
         FastAPI (port 8000)
           ├── Redis (caching + rate limiting)
           └── PostgreSQL (persistent storage)

Prometheus → scrapes /metrics
Grafana   → visualizes Prometheus data
```

### Redirect Flow (Hot Path)
1. Client hits `GET /{short_code}`
2. Check Redis cache first (sub-ms)
3. Cache miss → query PostgreSQL → populate cache
4. Return 307 redirect
5. Record click event in background (non-blocking)

## Testing

```bash
pytest tests/ -v --asyncio-mode=auto
```

## Project Structure

```
├── app/
│   ├── main.py              # App factory
│   ├── core/                 # Config, DB, Redis, Security, Base62
│   ├── auth/                 # User registration & JWT auth
│   ├── urls/                 # URL CRUD & redirect
│   ├── analytics/            # Click analytics
│   ├── admin/                # Admin management
│   └── middleware/            # Rate limiting
├── alembic/                  # Database migrations
├── tests/                    # Test suite
├── monitoring/               # Prometheus + Grafana
├── nginx/                    # Reverse proxy config
├── docker-compose.yml        # Full stack
├── Dockerfile                # Multi-stage build
└── requirements.txt          # Dependencies
```

## License

MIT
