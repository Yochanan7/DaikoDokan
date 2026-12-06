# Daiko Dokan frontend

The React workspace uses the existing Django and MySQL backend. It covers shop setup, product management, sales and CSV import, inventory, analytics, and business storytelling.

## Local development

With the project's Python environment activated and `backend/.env` configured for local MySQL, run Django from `backend/`:

```sh
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

From `frontend/`:

```sh
npm ci
npm run dev
```

Open the Vite URL. Its development proxy sends `/api/` to Django. The workspace uses same-origin requests, Django's session cookie, and a CSRF token held in memory. A successful login and logout each supply a fresh token. The app checks the current session on startup and distinguishes a business permission denial from an expired session by checking session status again.

## Data and workflow

- The Active shop selector applies to products, transactions, import, and inventory. Dashboard analytics and storytelling cover all shops accessible to the session, since the analytics endpoints do not filter by shop.
- The dashboard date range applies to analytics, recommendations, and the report. Enter both dates for the preceding-period comparison. Product performance compares products with recorded sales.
- Sale totals use the stored price on each sale line. The entry form shows an estimate using the catalog price. Revenue and monetary evidence are displayed in NPR and timestamps use Asia/Kathmandu.
- Inventory shows untracked, out-of-stock, low stock (1–5 units), and in-stock states. Django enforces stock restrictions and protects historical records from deletion. Overselling and rejected imports are displayed with the backend validation message.
- CSV columns are `sale_ref,date,product_id,quantity,unit_price`. Use YYYY-MM-DD dates and the product ID from the catalog. The same-day choice applies to transactions dated on the day stock tracking started. Previously imported references are rejected for that shop.

## Verification

```sh
npm run test -- --run
npm run lint
npm run build
```

Backend verification uses Django system checks, a migration dry run, and the complete suite against an isolated MySQL test database. Run the browser smoke test with a disposable backend database. Register, sign in, add a shop and product, initialize inventory, record a sale, check analytics and insights, refresh to verify the session, and sign out. Check the workflow at desktop and mobile widths.

## Deployment

Serve the Vite build and proxy `/api/` from the same HTTPS origin. Configure the frontend server to fall back to `index.html` for React routes. Keep Django's admin and existing account pages routed to Django where provided.

Before making the service public, use production values for Django debug mode, allowed hosts, HTTPS redirects, HSTS, secure session and CSRF cookies, and secret-key strength. Route password-reset messages through a production email backend and verify delivery. Apply rate limits for repeated authentication attempts at the reverse proxy or gateway, including the API login and registration endpoints and Django's HTML login. The app relies on deployment controls for this protection.

List endpoints currently return unpaginated data. For the MVP the transaction view joins the accessible sale items to the filtered sales in the browser. Revisit server-side pagination and transaction summaries if shop histories grow.
