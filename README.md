# USMANIYA AROMAS — E-commerce starter

A configurable storefront + admin MVP built with FastAPI, SQLAlchemy, Jinja templates and vanilla JavaScript.

## Included
- Responsive premium black/gold storefront
- Database-driven categories and products
- Admin login, product CRUD, category creation/deletion
- Admin-managed quantity discount tiers (percentage or fixed amount)
- Logo and hero banner upload with dimension validation
- Cart quantity controls and automatic tier discount preview
- Checkout form for pan-India delivery details
- COD order creation and stock deduction
- Razorpay Checkout popup, order creation and signature verification
- PostgreSQL on Render, SQLite for local development

## Run locally
1. Python 3.11+ recommended.
2. `python -m venv .venv`
3. Activate the virtual environment.
4. `pip install -r requirements.txt`
5. Copy `.env.example` to `.env` and change `SECRET_KEY` and `ADMIN_PASSWORD`.
6. `uvicorn app.main:app --reload`
7. Open `http://127.0.0.1:8000` and `http://127.0.0.1:8000/admin`.

Default local admin is read from `.env`. Do not deploy with the sample password.

## Render deployment
1. Push this folder to a new GitHub repository.
2. Create a Render Blueprint using `render.yaml`.
3. Set a strong `ADMIN_PASSWORD`; Render generates `SECRET_KEY`.
4. Add Razorpay test/live keys as appropriate.
5. Add a persistent object-storage/CDN strategy before production image uploads. Render's local filesystem is ephemeral on many service plans.

## Important production checklist
- Finish Razorpay browser checkout integration and test signature flow end-to-end.
- Add transactional stock reservation/rollback for online payment failures.
- Add order status update controls, email/SMS/WhatsApp notifications and shipping integration.
- Add GST invoice/tax configuration, shipping charges, cancellation/refund workflow and privacy/terms pages.
- Add rate limiting, CSRF protection, secure cookie settings, admin password hashing/rotation and audit logs.
- Add product image upload management and category image editor.
- Configure backup, monitoring, domain and HTTPS.
- Have client verify product claims, pricing, tax and shipping policies.

The supplied reference poster is a brand reference. The generated placeholder mark/banner can be replaced by the client's approved logo and photography in Admin → Logo & homepage.
