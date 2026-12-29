# CoffeeWeb-404

A coffee shop storefront and management system. Customers can browse and customize drinks, place orders, and choose a payment method. Staff can manage products, orders, inventory, customers, employees, payments, and sales reports.

The app uses React and Vite for the frontend, FastAPI for the backend, and SQLite for data storage.

## Security configuration

Copy `backend/.env.example` to `backend/.env` and set a unique `JWT_SECRET_KEY` with at least 32 bytes. The backend loads this file with `python-dotenv`; the JWT secret must stay on the backend and must never be placed in a `VITE_*` variable. Use `JWT_ALGORITHM=HS256`, `ACCESS_TOKEN_EXPIRE_MINUTES=15`, and `REFRESH_TOKEN_EXPIRE_DAYS=14`. Access tokens expire quickly; refresh tokens rotate on use and are stored server-side only as hashes. Logout, password resets, and account deactivation revoke their sessions. Production startup fails if `JWT_SECRET_KEY` is not configured. Local development can use an ephemeral random key when no `.env` exists, but sessions will stop working after restart.

For example, generate a high-entropy key without saving it in shell history with Python's `secrets` module, then put it in the ignored backend `.env`. In production, provide it through the platform's secret manager. Rotating the key invalidates existing JWT sessions. Never commit `.env` files.

## Features

### Customer storefront

- Browse and search the drinks menu by category.
- Customize drink size, sweetness, and other available options.
- Use the responsive product customizer to adjust drink options and quantity, then add the configured item to the cart.
- Manage a cart and apply promo codes:
  - `WELCOME10`: 10% off, no minimum.
  - `COFFEE15`: 15% off orders of $10 or more.
  - `SWEET20`: 20% off orders of $20 or more.
- Place orders for pickup or delivery and select KHQR / Bakong / ABA, credit or debit card, or cash on delivery.
- View prices in USD and Khmer riel.

### Admin portal

- Review revenue, orders, customers, products, and low-stock items on the dashboard.
- Manage products and categories.
- Track orders and update their fulfillment status.
- Manage customers, employees, inventory, and payment records.
- Export top-selling product data as CSV.

### Reports

Choose a rolling period of **1 day**, **1 week**, **1 month**, or **1 year**. Reports default to 1 month and filter revenue, order status counts, and product sales to the selected period.

Financial reports calculate gross sales from completed `PAYMENT` entries, subtract completed `REFUND` and `REVERSAL` entries, and show transaction, refund, reversal, and audit histories. The report periods cover the previous 24 hours, 7 days, 30 days, or 365 days.

### Immutable financial records

Completed payment transactions are append-only. Refunds and reversals create separate linked transactions with a required reason; the original payment remains unchanged. Payment and audit rows cannot be updated or deleted through the application, and SQLite guards enforce that policy at the database layer. Settled orders and their items cannot be deleted or rewritten. Financial operations use row locks and order revision checks to prevent duplicate collection or over-correction under concurrent requests.

## Technology

| Layer | Tools |
| --- | --- |
| Frontend | React 18, Vite, React Router, Axios, Lucide |
| Backend | Python, FastAPI, SQLAlchemy, Pydantic |
| Database | SQLite |
| Authentication | JWT and bcrypt |

## Run locally

### Requirements

- Python 3.10 or newer
- Node.js 18 or newer and npm

### 1. Start the backend

From the project root:

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment, then install dependencies and start FastAPI:

```powershell
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

On macOS or Linux, activate it with `source .venv/bin/activate` instead.

The backend applies additive SQLite schema updates at startup and seeds catalog examples when needed. It never creates a default administrator or a public staff account.

### 2. Start the frontend

In a second terminal, from the project root:

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The frontend connects to `http://localhost:8000/api` by default.

If the backend uses another address or port, set `VITE_API_URL` in `frontend/.env.local`, for example:

```env
VITE_API_URL=http://localhost:8001/api
```

Restart Vite after changing the environment file.

### Google, Apple, and email verification

The register and sign-in pages support Google Identity Services and Sign in with Apple. Configure the Google client ID in the frontend and the Google client ID plus secret in the backend:

1. Copy `frontend/.env.example` to `frontend/.env.local` and set `VITE_GOOGLE_CLIENT_ID` and `VITE_APPLE_CLIENT_ID`.
2. Copy `backend/.env.example` to `backend/.env`, then set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI`. Set `APPLE_CLIENT_ID` there as well.
3. In Google Cloud, create a Web application OAuth client. Add the frontend origin as an authorized JavaScript origin (for local development, use the same host and port you open in your browser, such as `http://127.0.0.1:5173`). The popup authorization-code flow uses this exact origin as `GOOGLE_REDIRECT_URI`.
4. Keep the Google client secret only in `backend/.env`. Never add it to a `VITE_*` variable, frontend file, or browser request. The frontend sends only the one-time authorization code to FastAPI; FastAPI exchanges it with Google over HTTPS.
5. In Apple Developer, create a Sign in with Apple Services ID, enable web authentication, and register the frontend domain and exact return URL ending in `/register`. Apple requires a registered domain and does not accept `localhost` as the return URL host; use a registered HTTPS development domain. Set `VITE_APPLE_REDIRECT_URI` if the registered URL differs from the frontend origin plus `/register`.
6. Restart Vite and FastAPI after setting the values.

For Gmail OTP email, copy `backend/.env.example` to `backend/.env` and set `MAIL_USERNAME`, `MAIL_PASSWORD`, and `MAIL_FROM`. Use a Google App Password for `MAIL_PASSWORD` (with 2-Step Verification enabled), not your normal Gmail password. Keep every `MAIL_*` value in the backend environment only. `MAIL_PORT=587`, `MAIL_SERVER=smtp.gmail.com`, and `MAIL_STARTTLS=True` are the standard defaults. Set `OTP_HASH_SECRET` to a unique randomly generated value with at least 32 bytes; it is the backend-only HMAC pepper for the low-entropy OTP codes.

Password registrations create pending accounts and email a six-digit code. The code is HMAC-hashed in the database, expires after five minutes, allows five verification attempts, and can be resent after 60 seconds. Google accounts with a verified Google email claim are marked verified automatically. Forgot-password requests always return a generic response; reset codes are also single-use and expire after five minutes. Email verification uses `/verify-email`; password recovery uses `/forgot-password`.

The backend exchanges Google's one-time code using its private client secret, then verifies the returned ID token signature, audience, issuer, expiration, and verified email against Google's signing keys. It also checks the Google userinfo subject against the verified ID token before using profile data. Existing accounts with the same verified email are linked, and successful sign-in returns the app's existing JWT. Root `.gitignore` excludes local `.env` files and common credential files; `backend/.env.example` contains names and safe placeholders only. The frontend needs only the public Google client ID.

### Roles, staff, and database migration

CoffeeWeb uses `CUSTOMER`, `STAFF`, `ADMIN`, and `SUPER_ADMIN`. Public registration ignores role fields and always creates `CUSTOMER`. Staff access is limited by assigned permissions; Admin can manage daily shop operations and staff; Super Admin has full system access, including creating and managing Admin accounts. Existing legacy admin, employee, and cashier user roles migrate to `STAFF` rather than receiving elevated access; existing customer accounts remain customers. Existing records are preserved, and startup seeds the role catalog and applies additive schema updates.

No default admin account is created. Existing legacy administrators are downgraded to staff with no permissions until a Super Admin assigns them. Initialize the first Super Admin once with `python -m commands.create_super_admin` from `backend/`. The command reads `BOOTSTRAP_SUPER_ADMIN_EMAIL`, `BOOTSTRAP_SUPER_ADMIN_FULL_NAME`, and `BOOTSTRAP_SUPER_ADMIN_PASSWORD` from `backend/.env`, or prompts for them (the password prompt is hidden). It refuses to run if a Super Admin already exists and records the bootstrap in the audit log. Remove the bootstrap credentials from `.env` after successful setup.

Super Admins create staff and Admin accounts from their respective management pages. Admins can create and manage staff accounts. Temporary passwords are hashed and must be changed at first sign in. Only Super Admins can create or manage Admin accounts, system settings, and audit logs. Super Admins can grant or revoke `manage_orders`, `manage_products`, `manage_inventory`, `manage_customers`, and `view_reports` for staff. Staff cannot change roles or permissions.

The frontend has separate Staff, Admin, and Super Admin portals at `/staff`, `/admin`, and `/superadmin`, with sign-in pages at `/staff/login`, `/admin/login`, and `/superadmin/login`. Each has its own role-protected dashboard. The `/admin` portal accepts Admin and Super Admin accounts; the `/superadmin` portal accepts only Super Admin accounts. Staff modules are filtered by assigned permissions. Server-side checks remain authoritative. Customers can edit their own profile and view their own account-linked order history. Guest checkout remains available; guest orders are not exposed through the customer history endpoint.

Unauthenticated API requests receive `401`; authenticated users without the required role or staff permission receive `403`. Customer order reads verify account ownership. Public product and category reads and guest checkout are intentionally available; management endpoints remain protected. Logout clears the local JWT. API authorization always uses the current database role and permission records, not the role claim sent by the browser.

## Tests

Run the backend suite from `backend`:

```powershell
python -m unittest discover -s tests -v
```

The suite covers OTP, password reset, Google token verification, role escalation, staff invitations, and permission checks. Provider and SMTP calls are mocked in tests; live Gmail and Google login require real local credentials.

The root `.dockerignore` excludes Git metadata, local environments, caches, `node_modules`, built `dist` output, logs, and the local SQLite database from container build contexts. Keep persistent SQLite data and uploads on a dedicated volume or managed storage when deploying; do not place production data in an image.

### Production deployment

Build the frontend with `npm ci && npm run build` from `frontend/`, setting `VITE_API_URL` to the public HTTPS API URL before the build. Install backend dependencies from `backend/` and run `uvicorn main:app --host 0.0.0.0 --port 8000` behind a TLS-terminating reverse proxy. Set `APP_ENV=production`, a strong `JWT_SECRET_KEY`, narrow `CORS_ALLOWED_ORIGINS`, and provider/email settings through the host's secret manager. Do not use the development `.env`, SQLite-in-image, or the Vite dev server in production. Persist the database and uploads on durable storage and back them up.

## Responsive product customization

The product dialog keeps drink imagery alongside the customization options on larger screens. The quantity stepper stays compact beside the add-to-cart action; on narrow mobile screens, the dialog stacks its content and presents full-width actions. Product selection, pricing, and cart behavior remain unchanged.

## API documentation

With the backend running:

- API base: [http://localhost:8000/api](http://localhost:8000/api)
- Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
- ReDoc: [http://localhost:8000/redoc](http://localhost:8000/redoc)

## Project structure

```text
frontend/
  public/images/       Storefront and product images
  src/components/      Shared storefront and admin components
  src/context/         Authentication and cart state
  src/pages/           Storefront, checkout, and admin pages
  src/services/        API client and currency utilities
backend/
  main.py              FastAPI app, database setup, and seed data
  models.py            SQLAlchemy database models
  schemas.py           Pydantic request and response schemas
  routers/             Auth, catalog, orders, operations, and reports APIs
  uploads/             Uploaded product images
```
# Local demo accounts

Demo login seeding is restricted to development and is disabled by default.
Set `APP_ENV=development`, `ENABLE_DEMO_ACCOUNTS=true`, and provide
`DEMO_STAFF_PASSWORD`, `DEMO_ADMIN_PASSWORD`, and `DEMO_SUPERADMIN_PASSWORD`
in the ignored `backend/.env`, then run `python seed_demo_users.py` from
`backend/`. The script uses bcrypt, skips existing accounts, and never changes
their credentials. Development login pages show demo login details through a
Vite development-only branch; a production build removes that UI and its
credential strings. Production startup deactivates accounts marked as demo.
For production, set `APP_ENV=production` and `ENABLE_DEMO_ACCOUNTS=false`.

## Point of Sale

Staff with the `manage_orders` permission and Admin/Super Admin users can open
`/staff/pos` (or `/admin/pos`) to create counter sales. Product prices,
variations, discounts, tax, service charge, and totals are recalculated by the
FastAPI backend. Configure `POS_TAX_RATE_PERCENT` and
`POS_SERVICE_CHARGE_RATE_PERCENT` in `backend/.env`; both default to `0`.
Cash collection checks the tendered amount and shows change. QR/KHQR collection
requires the cashier to confirm the payment was received; connect a payment
provider before treating this as automated bank confirmation. Receipts can be
printed or saved as PDF using the browser print dialog. Order/payment records
remain in the existing audited, append-only payment flow.

Inventory stock counts, receives, outflows, adjustments, recipes, paid-order
ingredient consumption, and refund returns are recorded as append-only stock
movements. Set each menu recipe at Admin/Staff → Inventory → Manage recipes;
payment collection is blocked when configured ingredients are insufficient.
The reports page supports day/week/month/year and custom date ranges, product
and category comparisons, Excel export, and browser print/PDF. Admin users can
record operating expenses there; estimated profit is net sales minus recipe
COGS and recorded operating expenses. Recipe-based COGS is only complete for
products with configured recipes.
