<div align="center">

# 🚚 FastShip

**A modern Delivery Management System** connecting sellers with delivery partners.

Built with **FastAPI · SQLModel · Redis · Celery · PostgreSQL**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Framework-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-Cache%20%26%20Queue-DC382D?logo=redis&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-Workers-37814A)

</div>

---

## 📑 Contents

- [Overview](#-overview)
- [Features](#-features)
- [Architecture](#️-architecture)
- [Data Model](#️-data-model)
- [Shipment State Machine](#-shipment-state-machine)
- [Security](#-security)
- [API Reference](#-api-reference)
- [Configuration](#️-configuration)
- [Getting Started](#-getting-started)
- [Testing the Flow](#-testing-the-flow)
- [Migrations](#-migrations)
- [Email Templates](#-email-templates)
- [Key Design Decisions](#-key-design-decisions)
- [Tech Stack](#️-tech-stack)
- [Requirements](#-requirements)
- [Contributing](#-contributing)
- [License](#-license)
- [Acknowledgments](#-acknowledgments)

---

## 📦 Overview

**FastShip** is a full-stack delivery management backend that enables:

- 🏪 **Sellers** to submit shipments, manage tags, cancel orders, and share public tracking links with customers.
- 🚚 **Delivery Partners** to auto-receive assigned shipments, update statuses, verify deliveries via OTP, and manage capacity.
- 📧 **Automated notifications** via email and Telegram (SMS stand-in) at every shipment lifecycle stage.
- ⭐ **Customer reviews** collected through signed, expiring links after successful delivery.

The system is designed with clean separation of concerns: routers → services → models, with Redis-backed token blacklisting and verification codes, and Celery workers for asynchronous email/Telegram dispatch.

---

## ✨ Features

### Authentication & Account Management
| Feature | Description |
|:---|:---|
| Dual-role auth | Separate OAuth2 schemes for `seller` and `partner` (distinct Swagger docs) |
| JWT access tokens | 7-day expiry, `jti`-based revocation via Redis blacklist |
| Password fingerprinting | Tokens invalidate automatically when password changes |
| Email verification | Signed URL tokens (24h expiry) sent on signup |
| Password reset | One-time-use links via password fingerprint comparison |
| Logout | Adds `jti` to Redis blacklist (7-day TTL) |

### Shipment Lifecycle
| Feature | Description |
|:---|:---|
| Auto-assignment | Row-locked partner selection by serviceable zip code + capacity |
| State machine | Strict transitions: `placed → in_transit → out_for_delivery → delivered` (and `cancelled`) |
| Timeline events | Every status change appends a `ShipmentEvent` with location + description |
| OTP verification | 6-digit code (Redis, 24h TTL, max 5 attempts) required for delivery |
| Public tracking | HTML page at `/shipment/track?id=...` with timeline and ETA |
| Tags | 10 seeded tags (express, fragile, heavy, etc.) with add/remove endpoints |
| Cancellation | Seller-initiated, cascades to Redis cleanup + notification |

### Notifications
| Channel | Trigger |
|:---|:---|
| Email (FastMail + Jinja2) | Placed, out-for-delivery, delivered, cancelled, verification, password reset |
| Telegram (httpx) | Delivery OTP sent when `client_contact_phone` is present |
| Rate limiting | Celery `6/m` on email tasks (Mailtrap-friendly) |

### Reviews
- Signed review link (30-day expiry) emailed on delivery
- Unique constraint per shipment (one review only)
- 1–5 rating + optional comment
- HTML review form with star-rating UI

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FastAPI Application                       │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │  Routers    │→ │  Services   │→ │  SQLModel / PostgreSQL  │  │
│  │ (API layer) │  │ (Business)  │  │  (Persistence)          │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
│         │                │                    │                  │
│         ▼                ▼                    ▼                  │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │ Dependencies│  │  Redis      │  │  Celery Workers         │  │
│  │ (Auth/DI)   │  │ (Blacklist/ │  │  (Email + Telegram)     │  │
│  │             │  │  OTP codes) │  │                         │  │
│  └─────────────┘  └─────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

### Directory Structure

```
backend/
├── app/
│   ├── api/
│   │   ├── routers/          # delivery_partner, seller, shipment
│   │   ├── schemas/          # Pydantic request/response models
│   │   ├── dependencies.py   # Auth deps, service factories
│   │   └── router.py         # Master router aggregation
│   ├── core/
│   │   ├── exceptions.py     # 18 domain exceptions + handlers
│   │   ├── logging.py        # Rich console logging
│   │   └── security.py       # OAuth2 schemes
│   ├── database/
│   │   ├── models.py         # SQLModel tables + enums
│   │   ├── redis.py          # Blacklist + OTP stores (db 0 & 1)
│   │   └── session.py        # Async engine + session factory
│   ├── services/
│   │   ├── base.py           # Generic CRUD helpers
│   │   ├── user.py           # Shared auth logic
│   │   ├── seller.py         # Seller-specific
│   │   ├── delivery_partner.py  # Partner assignment/capacity
│   │   ├── shipment.py       # State machine + business rules
│   │   └── shipment_event.py # Event builder + notifications
│   ├── templates/            # Jinja2 HTML (emails, tracking, review)
│   ├── worker/
│   │   └── tasks.py          # Celery tasks
│   ├── config.py             # Pydantic settings (4 groups)
│   ├── main.py               # FastAPI app + middleware
│   └── utils.py              # JWT, signed tokens, fingerprints
├── migrations/               # Alembic (13 revisions)
│   └── versions/
└── alembic.ini
frontend/
└── app.py
```

---

## 🗃️ Data Model

### Entities & Relationships

```
┌──────────────┐       ┌──────────────┐       ┌──────────────┐
│    Seller    │       │   Shipment   │       │DeliveryPartner│
│──────────────│       │──────────────│       │──────────────│
│ id (UUID)    │──┐    │ id (UUID)    │    ┌──│ id (UUID)    │
│ name         │  │    │ content      │    │  │ name         │
│ email        │  └───▶│ seller_id    │    │  │ email        │
│ email_verified│      │ weight       │    │  │ email_verified│
│ password_hash│       │ destination  │    │  │ password_hash│
│ address      │       │ client_contact_email │ serviceable_zip_codes (ARRAY)│
│ zip_code     │       │ client_contact_phone │ max_handling_capacity│
│ created_at   │       │ estimated_delivery   │ created_at   │
└──────────────┘       │ delivery_partner_id ─┘               │
                       │ created_at   │                       │
                       └──────┬───────┘                       │
                              │                               │
              ┌───────────────┼───────────────┐               │
              ▼               ▼               ▼               ▼
       ┌────────────┐  ┌────────────┐  ┌────────────┐  ┌────────────┐
       │ShipmentEvent│  │   Review   │  │    Tag     │  │ShipmentTag │
       │────────────│  │────────────│  │────────────│  │────────────│
       │ id         │  │ id         │  │ id         │  │ shipment_id│
       │ location   │  │ rating 1-5 │  │ name (enum)│  │ tag_id     │
       │ status     │  │ comment    │  │ instruction│  └────────────┘
       │ description│  │ shipment_id│  └────────────┘
       │ shipment_id│  │ created_at │
       │ created_at │  └────────────┘
       └────────────┘
```

### Key Constraints
- `Shipment.status` is a **derived property** (last event's status), not a column.
- `Review.shipment_id` is **unique** — one review per shipment.
- Email uniqueness enforced via **functional unique index** on `lower(email)`.
- All `created_at` columns are **timezone-aware** (`TIMESTAMPTZ`).

---

## 🔄 Shipment State Machine

```
                    ┌─────────┐
                    │ placed  │
                    └────┬────┘
                         │
              ┌──────────┼──────────┐
              ▼          ▼          ▼
        ┌──────────┐ ┌─────────┐ ┌───────────┐
        │in_transit│ │cancelled│ │ (final)   │
        └────┬─────┘ └─────────┘ └───────────┘
             │
     ┌───────┼───────────┐
     ▼       ▼           ▼
┌─────────┐ │      ┌──────────┐
│in_transit│ │      │cancelled │
│(rescan)  │ │      └──────────┘
└─────────┘ │
            ▼
    ┌────────────────┐
    │ out_for_delivery│◄──┐
    └───────┬────────┘   │
            │            │ (new OTP)
    ┌───────┼────────────┘
    ▼       ▼
┌─────────┐ ┌──────────┐
│delivered│ │in_transit│
│(final)  │ │(failed)  │
└─────────┘ └──────────┘
```

**Rules:**
- `delivered` and `cancelled` are **terminal** — no further updates allowed.
- `out_for_delivery → out_for_delivery` generates a **new OTP**.
- `out_for_delivery → in_transit` represents a **failed delivery attempt**.
- Delivery requires a valid **verification code** (max 5 attempts).

---

## 🔐 Security

| Mechanism | Implementation |
|:---|:---|
| Password hashing | `bcrypt` via `passlib` |
| JWT | HS256 (configurable), 7-day expiry, `jti` claim |
| Token revocation | Redis blacklist (`db 0`), 7-day TTL |
| Password-change invalidation | SHA-256 fingerprint of `password_hash` embedded in token (`pv` claim) |
| Signed URLs | `itsdangerous` `URLSafeTimedSerializer` with role-specific salts |
| OTP codes | Redis (`db 1`), `compare_digest` for constant-time comparison |
| Rate limiting | Celery task rate limit `6/m` for email |
| Row locking | `SELECT ... FOR UPDATE` on partner assignment and shipment updates |
| Log hygiene | Query strings (may carry tokens) excluded from logs; bot tokens never logged |

### Token Flow

```
Signup → verification email (signed token, 24h)
       → verify_email → email_verified = True
       → login → JWT {user, role, pv, jti, exp}
       → every request: decode → check jti not blacklisted → check pv matches current password_hash
       → logout → jti added to Redis blacklist
```

---

## 📡 API Reference

### Seller Routes — `/seller`

| Method | Path | Auth | Description |
|:---|:---|:---|:---|
| `POST` | `/signup` | — | Register seller (sends verification email) |
| `POST` | `/token` | — | Login → JWT |
| `GET` | `/verify?token=` | — | Verify email |
| `POST` | `/resend_verification` | — | Resend verification email |
| `GET` | `/forgot_password` | — | Send reset link |
| `GET` | `/reset_password_form` | — | HTML reset form |
| `POST` | `/reset_password` | — | Submit new password |
| `POST` | `/logout` | Seller | Blacklist JWT |

### Delivery Partner Routes — `/partner`

| Method | Path | Auth | Description |
|:---|:---|:---|:---|
| `POST` | `/signup` | — | Register partner |
| `POST` | `/` | Partner | Update profile (zip codes, capacity) |
| `POST` | `/token` | — | Login → JWT |
| `GET` | `/verify?token=` | — | Verify email |
| `POST` | `/resend_verification` | — | Resend verification |
| `GET` | `/forgot_password` | — | Send reset link |
| `GET` | `/reset_password_form` | — | HTML reset form |
| `POST` | `/reset_password` | — | Submit new password |
| `POST` | `/logout` | Partner | Blacklist JWT |

### Shipment Routes — `/shipment`

| Method | Path | Auth | Description |
|:---|:---|:---|:---|
| `GET` | `/?id=` | User | Get shipment (owner only) |
| `GET` | `/track?id=` | — | **Public** HTML tracking page |
| `POST` | `/` | Seller | Create shipment (auto-assigns partner) |
| `PATCH` | `/?id=` | Partner | Update status/location/ETA |
| `GET` | `/tagged?tag_name=` | User | List own shipments by tag |
| `POST` | `/tag?id=&tag=` | Seller | Add tag |
| `DELETE` | `/tag?id=&tag=` | Seller | Remove tag |
| `DELETE` | `/?id=` | Seller | Delete shipment |
| `POST` | `/cancel?id=` | Seller | Cancel shipment |
| `GET` | `/review?token=` | — | HTML review form |
| `POST` | `/review?token=` | — | Submit review |

### Docs
- Swagger UI: `/docs`
- Scalar UI: `/scalar`

---

## ⚙️ Configuration

All settings are loaded from `.env` via Pydantic Settings (4 groups):

### `AppSettings`
| Variable | Default | Description |
|:---|:---|:---|
| `APP_NAME` | `Fastship` | Application name |
| `APP_DOMAIN` | `localhost:8000` | Base URL for email links |
| `DISPLAY_TIMEZONE` | `Asia/Kolkata` | Timezone for tracking page |

### `DatabaseSettings`
| Variable | Description |
|:---|:---|
| `POSTGRES_SERVER`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | PostgreSQL connection |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` | Redis connection |

### `SecuritySettings`
| Variable | Description |
|:---|:---|
| `JWT_SECRET` | Signing key |
| `JWT_ALGORITHM` | e.g. `HS256` |

### `NotificationSettings`
| Variable | Description |
|:---|:---|
| `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_FROM`, `MAIL_PORT`, `MAIL_SERVER`, `MAIL_FROM_NAME` | SMTP config |
| `MAIL_STARTTLS`, `MAIL_SSL_TLS`, `USE_CREDENTIALS`, `VALIDATE_CERTS` | TLS flags |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram notification target |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11+
- PostgreSQL 14+
- Redis 6+
- (Optional) Mailtrap account for email testing
- (Optional) Telegram bot for SMS stand-in

### Installation

```bash
# Clone
git clone <repo-url>
cd fastship

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### Environment Setup

Create `backend/.env`:

```env
# App
APP_NAME=Fastship
APP_DOMAIN=localhost:8000
DISPLAY_TIMEZONE=Asia/Kolkata

# Database
POSTGRES_SERVER=localhost
POSTGRES_PORT=5432
POSTGRES_USER=fastship
POSTGRES_PASSWORD=secret
POSTGRES_DB=fastship

# Redis
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=

# Security
JWT_SECRET=your-super-secret-key
JWT_ALGORITHM=HS256

# Notifications
MAIL_USERNAME=your_mailtrap_user
MAIL_PASSWORD=your_mailtrap_pass
MAIL_FROM=noreply@fastship.dev
MAIL_PORT=2525
MAIL_SERVER=sandbox.smtp.mailtrap.io
MAIL_FROM_NAME=FastShip
MAIL_STARTTLS=true
MAIL_SSL_TLS=false
USE_CREDENTIALS=true
VALIDATE_CERTS=true

TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_CHAT_ID=123456789
```

### Run Migrations

```bash
cd backend
alembic upgrade head
```

This applies 13 revisions, including:
- Table creation (seller, delivery_partner, shipment, shipment_event, review)
- Tag seeding (10 tags)
- Timezone column fixes
- Unique constraints (email, review per shipment)

### Start Services

```bash
# API server
cd backend
uvicorn app.main:app --reload

# Celery worker (separate terminal)
cd backend
celery -A app.worker.tasks worker --loglevel=info
```

### Verify

```bash
curl http://localhost:8000/docs
curl http://localhost:8000/scalar
```

---

## 🧪 Testing the Flow

### 1. Register a Seller
```bash
curl -X POST http://localhost:8000/seller/signup \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Acme Store",
    "email": "seller@example.com",
    "password": "securepass123",
    "zip_code": 400001
  }'
```

### 2. Verify Email
Check the email (or Mailtrap inbox) for the verification link, then:
```bash
curl "http://localhost:8000/seller/verify?token=<TOKEN>"
```

### 3. Register & Verify a Delivery Partner
```bash
curl -X POST http://localhost:8000/partner/signup \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Speedy Delivery",
    "email": "partner@example.com",
    "password": "securepass123",
    "serviceable_zip_codes": [400001, 400002, 400003],
    "max_handling_capacity": 10
  }'
```

### 4. Login as Seller
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/seller/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=seller@example.com&password=securepass123" \
  | jq -r .access_token)
```

### 5. Create a Shipment
```bash
curl -X POST http://localhost:8000/shipment/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Laptop",
    "weight": 2.5,
    "destination": 400002,
    "client_contact_email": "customer@example.com",
    "client_contact_phone": "9876543210"
  }'
```

The response includes the shipment `id`. The customer receives a tracking email.

### 6. Track Publicly
```bash
curl "http://localhost:8000/shipment/track?id=<SHIPMENT_ID>"
```

### 7. Login as Partner & Update Status
```bash
PTOKEN=$(curl -s -X POST http://localhost:8000/partner/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=partner@example.com&password=securepass123" \
  | jq -r .access_token)

curl -X PATCH "http://localhost:8000/shipment/?id=<SHIPMENT_ID>" \
  -H "Authorization: Bearer $PTOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status": "in_transit", "location": 400002, "description": "Arrived at hub"}'
```

### 8. Mark Out for Delivery
```bash
curl -X PATCH "http://localhost:8000/shipment/?id=<SHIPMENT_ID>" \
  -H "Authorization: Bearer $PTOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status": "out_for_delivery", "location": 400002}'
```

This generates a 6-digit OTP (stored in Redis) and sends it via email + Telegram.

### 9. Mark Delivered
```bash
curl -X PATCH "http://localhost:8000/shipment/?id=<SHIPMENT_ID>" \
  -H "Authorization: Bearer $PTOKEN" \
  -H "Content-Type: application/json" \
  -d '{"status": "delivered", "location": 400002, "verification_code": 123456}'
```

A review link is emailed to the customer.

### 10. Submit Review
```bash
curl -X POST "http://localhost:8000/shipment/review?token=<REVIEW_TOKEN>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "rating=5&comment=Excellent service!"
```

---

## 🔧 Migrations

### Revision History

| Revision | Description |
|:---|:---|
| `09057b59d628` | Initial: delivery_partner, seller, shipment tables |
| `f1db24a7b689` | Add delivery_partner table (2) |
| `97c163c49100` | Add shipment_event table, seller address/zip_code |
| `80662e7af8d1` | Cancel endpoint (no schema change) |
| `75a3ec00747e` | Add client_contact_email/phone |
| `1ea06f6dcec8` | Fix phone type, add cancelled status, required email |
| `a68fcbd8dad2` | Add email_verified, nullable estimated_delivery |
| `eb61af4817ee` | Change client_contact_phone to string |
| `ef594a987f21` | Verify existing delivery partners |
| `407d4d846840` | Add review table |
| `008d875b2451` | Add tag (no-op placeholder) |
| `b3f1c2a9d7e4` | Create tag/shipment_tag tables + seed 10 tags |
| `c4a1e7f9b210` | Timezone columns, unique email/review constraints |

### Common Commands
```bash
alembic upgrade head          # Apply all
alembic downgrade -1          # Roll back one
alembic revision --autogenerate -m "description"  # New migration
alembic current               # Show current revision
alembic history               # Show all revisions
```

---

## 📧 Email Templates

All templates live in `backend/app/templates/`:

| Template | Trigger | Key Variables |
|:---|:---|:---|
| `mail_email_verify.html` | Signup | `username`, `verification_url` |
| `mail_password_reset.html` | Forgot password | `username`, `reset_url` |
| `mail_placed.html` | Shipment placed | `seller`, `partner`, `track_url` |
| `mail_out_for_delivery.html` | Out for delivery | `verification_code` |
| `mail_delivered.html` | Delivered | `seller`, `review_url` |
| `mail_cancelled.html` | Cancelled | — |
| `track.html` | Public tracking | `shipment` fields, `timeline` |
| `review.html` | Review form | `review_url` |
| `reset_password.html` | Reset form | `reset_url` |
| `password/reset_password_success.html` | Reset OK | — |
| `password/reset_password_failed.html` | Reset failed | — |

---

## 🧩 Key Design Decisions

### 1. Status as Derived Property
`Shipment.status` reads from `timeline[-1].status` — no redundant column, no sync bugs. The `TRANSITIONS` dict enforces valid state changes centrally.

### 2. Row Locking for Concurrency
- Partner assignment uses `SELECT ... FOR UPDATE` so two simultaneous shipments can't claim the same last capacity slot.
- Shipment updates lock the row before appending events.

### 3. Password Fingerprinting
Every JWT carries a `pv` (password fingerprint) claim. If the user changes their password, the fingerprint changes, and all old tokens are rejected — no need to track token versions.

### 4. One-Time Reset Links
Password reset tokens embed the same `pv` fingerprint. After a successful reset, the fingerprint changes, making the link unusable — naturally one-time.

### 5. Redis DB Separation
- `db 0`: JWT blacklist (`jti` → `"blacklisted"`)
- `db 1`: Shipment OTP codes + attempt counters
- `db 9`: Celery broker + backend

### 6. Graceful Exception Handling
18 domain exceptions inherit from `FastShipError` with HTTP status codes. A single handler maps them to JSON responses; docstrings serve as default messages.

### 7. Email Rate Limiting
Celery task rate limit `6/m` prevents Mailtrap's test plan from rejecting bursts.

### 8. Log Hygiene
- Request logs include method, path, status, duration — **never query strings** (they may carry tokens).
- Telegram task logs status code + text, **never the URL** (contains bot token).
- Email task logs template name only, **never recipient addresses**.

---

## 🛠️ Tech Stack

| Layer | Technology |
|:---|:---|
| Web framework | FastAPI |
| ORM | SQLModel (SQLAlchemy + Pydantic) |
| Database | PostgreSQL (asyncpg) |
| Cache / Queue | Redis |
| Task queue | Celery |
| Email | fastapi-mail + Jinja2 |
| HTTP client | httpx (Telegram) |
| Auth | python-jose (JWT) + passlib (bcrypt) |
| Signed URLs | itsdangerous |
| Migrations | Alembic |
| Logging | Rich |
| API docs | Swagger UI + Scalar |

---

## 📁 Requirements

`requirements.txt` includes (core):
- `fastapi`, `uvicorn`, `sqlmodel`, `asyncpg`, `alembic`
- `redis`, `celery`, `fastapi-mail`, `httpx`
- `passlib[bcrypt]`, `python-jose`, `itsdangerous`
- `pydantic-settings`, `rich`, `asgiref`
- `scalar-fastapi`

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Code Style
- Follow existing service/router separation
- Add domain exceptions for new error cases
- Use `Annotated` dependency aliases (`SellerDep`, `ShipmentServiceDep`, etc.)
- Log at appropriate levels; never log secrets or PII

---

## 📄 License

This project is provided as-is for educational and demonstration purposes.

---

## 🙏 Acknowledgments

- [FastAPI](https://fastapi.tiangolo.com/)
- [SQLModel](https://sqlmodel.tiangolo.com/)
- [Celery](https://docs.celeryq.dev/)
- [Scalar](https://scalar.com/)

---

<p align="center">
  <strong>FastShip</strong> — Delivering trust, one shipment at a time. 🚚
</p>
