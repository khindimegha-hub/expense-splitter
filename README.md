# 💸 Expense Splitter — with Debt Simplification

![CI](https://github.com/khindimegha-hub/expense-splitter/actions/workflows/ci.yml/badge.svg)

A full-stack expense-splitting app (like Splitwise) that goes beyond basic CRUD by implementing an actual **debt-simplification algorithm** — reducing a tangle of who-owes-whom into the minimum number of settlement transactions.

**🔗 Live App:** https://khindimegha-hub.github.io/expense-splitter/frontend/index.html
**🔗 Live API:** https://expense-splitter-api-sr80.onrender.com  ·  **API docs:** https://expense-splitter-api-sr80.onrender.com/api/docs
**📦 Repo:** https://github.com/khindimegha-hub/expense-splitter

> ⚠️ **Note:** The live backend runs on Render's free tier, which spins down after 15 minutes of inactivity. The first request after idle time may take 30–60 seconds to respond — this is expected, not a bug.

---

## Screenshot

Group detail view showing multi-person expense tracking, live balance calculation, and simplified debt settlements:

![Group detail with expenses, balances, and settlements](screenshots/group_detail.png)

---

## Why this project

Most expense-splitter tutorials stop at basic CRUD: add an expense, split it evenly, done. The interesting part — turning a group's tangled web of debts into the *minimum* number of payments needed to settle everyone up — is a genuine graph/greedy optimization problem, and most tutorial projects skip it entirely.

This project implements that algorithm from scratch, tests it against edge cases, and exposes it through a working full-stack app.

---

## Features

- **Accounts & auth** — register/login with hashed passwords (scrypt) and JWT bearer tokens
- **Per-group authorization** — users only see and modify groups they own or belong to; strangers get a 404 (a group's existence is not leaked); only the owner can delete a group
- **Groups** — create and delete groups
- **Members** — add and remove members from a group (removal is blocked if the member is tied to existing expenses, to protect data integrity)
- **Expense tracking** — add, edit, and delete expenses with custom payer and split-between selection
- **Balance calculation** — real-time net balance per member (who's owed, who owes)
- **Debt simplification** — greedy max-heap algorithm collapses N-way debts into the minimum settlement transactions
- **Exact money** — amounts are stored as integer paise (`BigInteger`) end to end; shares always sum exactly to the original amount and a group's balances always sum to exactly zero (replaced an earlier float-based implementation that could drift)
- **Strict input validation** — one validation layer rejects bad amounts (`"abc"`, NaN, >2 decimals, negatives), blank names and duplicate member ids with a clean 400 instead of a 500
- **Cross-group validation** — prevents a member from one group being added to another group's expense split

---

## Tech Stack

**Backend:** Python, Flask, SQLAlchemy, PostgreSQL, Alembic (Flask-Migrate), PyJWT, pytest
**Frontend:** Vanilla HTML/CSS/JavaScript (no framework — deliberately kept simple)
**Infra:** Docker, Docker Compose, gunicorn (production WSGI server)
**Deployment:** Render + PostgreSQL (backend), GitHub Pages (frontend)
**CI:** GitHub Actions — full test suite on SQLite *and* PostgreSQL, migrations applied to an empty Postgres, and a check that models and migrations match
**Testing:** 240 automated tests — algorithm unit tests (including a randomized property test), validation, auth/JWT attacks, authorization, and full HTTP API integration

---

## The Debt Simplification Algorithm

Given each member's net balance (`total paid − total owed`), the app computes the minimum-ish set of transactions to settle everyone up.

**Approach:** Greedy max-heap matching.
1. Split members into creditors (owed money) and debtors (owe money)
2. Repeatedly match the person owed the most with the person who owes the most
3. Settle the smaller of the two amounts; push any remainder back onto the heap
4. Repeat until everyone is settled

```python
# Simplified core logic (see backend/app/services.py for full implementation)
while creditors and debtors:
    creditor = pop_largest(creditors)
    debtor = pop_largest(debtors)
    settle_amount = min(creditor.balance, debtor.balance)
    record_transaction(debtor, creditor, settle_amount)
    push_back_remainder(creditor, debtor, settle_amount)
```

**Honest limitation:** this greedy approach does *not* guarantee the mathematically optimal minimum number of transactions in every case — finding the true minimum is NP-hard in general (it's related to a set-partition problem). Greedy performs close to optimal in practice and runs in O(n log n), which is the right tradeoff for a real app. I chose to be upfront about this rather than overclaim optimality.

**Real example (from testing):** a 4-person group with expenses of ₹4000, ₹1000, and ₹2000 paid by different members produced four individual balances, but the algorithm settled the entire group in just 3 transactions instead of a larger number of naive pairwise IOUs.

---

## Architecture

```
expense-splitter/
├── backend/
│   ├── app/
│   │   ├── models.py        # User, Group, Member, Expense, ExpenseSplit (money = integer paise)
│   │   ├── routes.py        # REST API endpoints (all behind login)
│   │   ├── auth.py          # JWT creation/verification + group-level authorization helpers
│   │   ├── auth_routes.py   # /api/auth: register, login, me
│   │   ├── validation.py    # centralised request validation
│   │   ├── services.py      # balance calc, debt simplification, exact equal splits
│   │   ├── money.py         # paise -> rupees display helper
│   │   ├── errors.py        # JSON error handlers
│   │   ├── openapi.py       # OpenAPI spec + Swagger UI (/api/docs)
│   │   └── config.py
│   ├── migrations/          # Alembic: 0001 initial schema, 0002 users & ownership
│   ├── tests/               # services, validation, api, auth, authorization, openapi
│   ├── Dockerfile
│   ├── requirements.txt / requirements-dev.txt
│   └── run.py
├── frontend/
│   ├── index.html
│   ├── css/style.css
│   └── js/app.js
├── screenshots/
├── .github/workflows/ci.yml
└── docker-compose.yml   # backend + PostgreSQL
```

**Design choice — separated business logic from routes:** `services.py` contains no Flask-specific code, making the core algorithms independently testable and reusable (e.g., could plug into a CLI tool or a different API framework without rewriting the logic).

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/auth/register` | Create an account → `{user, token}` |
| POST | `/api/auth/login` | Log in → `{user, token}` |
| GET | `/api/auth/me` | Current user |
| POST | `/api/groups` | Create a group (you become owner + first member) |
| GET | `/api/groups` | List groups you own or belong to |
| GET | `/api/groups/<id>` | Get group details + members |
| DELETE | `/api/groups/<id>` | Delete a group (owner only) |
| POST | `/api/groups/<id>/members` | Add a member (optional `email` links a registered account) |
| DELETE | `/api/members/<id>` | Remove a member (blocked if tied to expenses) |
| POST | `/api/groups/<id>/expenses` | Add an expense |
| GET | `/api/groups/<id>/expenses` | List expenses |
| PUT | `/api/expenses/<id>` | Edit an expense |
| DELETE | `/api/expenses/<id>` | Delete an expense |
| GET | `/api/groups/<id>/balances` | Get net balance per member |
| GET | `/api/groups/<id>/settlements` | Get simplified settlement transactions |
| GET | `/api/health` | Health check (public) |

Everything except register, login and health needs `Authorization: Bearer <token>`. Full interactive docs: `/api/docs`.

---

## Running Locally

### Option A: Docker (recommended — one command)

```bash
git clone https://github.com/khindimegha-hub/expense-splitter.git
cd expense-splitter
docker compose up --build
```

This starts PostgreSQL and the API (migrations run automatically on start) at `http://127.0.0.1:5000`. Serve the `frontend/` folder (VS Code Live Server on port 5500 works); when opened from `localhost`/`127.0.0.1` the frontend automatically talks to the local backend.

### Option B: Manual setup

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements-dev.txt
cp .env.example .env          # then edit DATABASE_URL / SECRET_KEY
flask --app run.py db upgrade # create the tables
python run.py
```

With no `DATABASE_URL` set it falls back to a local SQLite file, which is fine for trying it out. Then serve `frontend/` with Live Server or any static file server.

### Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL URL (`postgres://` is accepted too) |
| `SECRET_KEY` | Signs login tokens. **Required** when `APP_ENV=production` — the app refuses to start without it |
| `APP_ENV` | `development` (default) or `production` |
| `CORS_ORIGINS` | Comma-separated browser origins allowed to call the API |
| `JWT_EXPIRES_HOURS` | Token lifetime (default 24) |

---

## Running Tests

```bash
cd backend
pytest tests/ -v

# run the same suite against PostgreSQL
TEST_DATABASE_URL=postgresql://expense:expense@localhost:5432/expense_test pytest tests/
```

240 tests covering:
- Exact integer-paise splitting and a randomized property test proving the suggested settlements bring every member to exactly zero
- Input validation (bad amounts, blank names, duplicate ids, non-JSON bodies)
- Auth: password hashing, expired / forged / unsigned (`alg: none`) tokens, every endpoint rejecting anonymous callers
- Authorization: strangers get 404 on every group endpoint and cannot change anything; linked users can work in a group but not delete it
- Full API integration and database-level guards
- The OpenAPI spec matching the real routes exactly

---

## Known Limitations

- **Free-tier database limits** — check your hosting provider's current free PostgreSQL terms (some free tiers expire after a period); the schema is managed by Alembic migrations so moving to another Postgres host is a `DATABASE_URL` change plus `flask db upgrade`.
- **Greedy algorithm is not provably optimal** in all cases (see algorithm section above) — a known, deliberate tradeoff for speed and simplicity over guaranteed minimality.
- **Basic auth only** — tokens live in `localStorage` and there is no refresh-token flow, password reset, email verification or login rate limiting.
- **Free-tier cold starts** — first request after backend inactivity can take up to a minute.
- **Equal splits only** — expenses are currently divided equally among selected members; unequal/percentage-based splits are not yet supported.

---

## What I'd Improve With More Time

- Refresh tokens / httpOnly cookies, email verification and rate limiting
- Unequal/percentage-based expense splits
- An exact (non-greedy) settlement algorithm as an optional mode, to compare against the heuristic
- Real-time updates via WebSockets if multiple users are editing the same group

---

## Author

Megha Khindi — [LinkedIn](https://linkedin.com/in/megha-khindi) · [GitHub](https://github.com/khindimegha-hub)
