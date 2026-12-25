# USMANIYA AROMAS — E-commerce starter

A configurable D2C fragrance storefront + admin starter built with FastAPI, SQLAlchemy, Jinja templates and vanilla JavaScript.

## Included
- Responsive premium black/gold storefront with sticky navigation, mega menu, mobile menu and editorial sections
- Interactive search, category filters, sorting, product quick-view, wishlist, toast feedback and FAQ accordions
- Cart drawer with quantity controls, automatic tier progress, discount calculation and product upsells
- Database-driven categories and products
- 18 clearly labelled SAMPLE PRODUCT listings across the six known categories; replace demo details with the client’s real catalogue before launch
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
- Run Razorpay test-mode and live-mode checkout verification end-to-end.
- Add transactional stock reservation/rollback for online payment failures.
- Add order status update controls, email/SMS/WhatsApp notifications and shipping integration.
- Add GST invoice/tax configuration, shipping charges, cancellation/refund workflow and privacy/terms pages.
- Add rate limiting, CSRF protection, secure cookie settings, admin password hashing/rotation and audit logs.
- Product image upload is included; add category image editing before launch.
- Configure backup, monitoring, domain and HTTPS.
- Have client verify product claims, pricing, tax and shipping policies.

The supplied reference poster is a brand reference. The generated placeholder mark/banner can be replaced by the client's approved logo and photography in Admin → Logo & homepage.


## Customer features added in the latest build
- Mandatory phone-number login before browsing; demo OTP is `1111`.
- OTP provider is intentionally not connected. Configure an SMS gateway before production and remove the fixed demo OTP.
- Customer account: profile, saved addresses, order history, order line details and order tracking by order number.
- Orders are linked to the logged-in customer account.
- Bulk/corporate order enquiry section with WhatsApp Business direct chat.
- Floating WhatsApp contact link; configure `WHATSAPP_BUSINESS_NUMBER` or update the number in Admin → Website identity & homepage.
- Admin broadcast notifications: create one announcement and publish it to all registered users; it appears under My Account → Notifications.
- Hero carousel advances automatically every 5 seconds, pauses while hovered and resumes when the tab becomes visible.
- Adding a product automatically opens the right-side cart drawer.

## Demo login
1. Open the storefront.
2. Enter a 10-digit mobile number.
3. Use OTP `1111`.
4. The customer account is created automatically for that phone number.

## WhatsApp
The current integration uses WhatsApp click-to-chat (`wa.me`). It opens the customer's WhatsApp app or WhatsApp Web with a prefilled message. It is not the WhatsApp Business Platform API and does not send outbound messages automatically.

## Production requirements for these features
- Replace fixed demo OTP with an SMS OTP provider, expiry, attempt limits and resend throttling.
- Use verified customer phone numbers and protect account endpoints with rate limits.
- Configure the correct WhatsApp Business number and approved WhatsApp business profile.
- Broadcast notifications are in-app notifications; push/SMS/WhatsApp broadcast delivery requires separate provider integrations and customer consent.
- Add order status update controls in admin so tracking statuses can be progressed by store staff.

- Admin can update order statuses (confirmed, processing, packed, shipped, out for delivery, delivered or cancelled); customers see the updated status in tracking and order history.
