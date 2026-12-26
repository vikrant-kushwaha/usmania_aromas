import os, uuid, hmac, hashlib, json, logging, time, secrets, re, contextvars
from datetime import datetime
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy import create_engine, Column, Integer, String, Float, Boolean, Text, ForeignKey, DateTime, LargeBinary, inspect as sa_inspect, text
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from sqlalchemy.exc import SQLAlchemyError, OperationalError, IntegrityError
from dotenv import load_dotenv

load_dotenv()
BASE = Path(__file__).resolve().parent
UPLOADS = BASE / "static" / "uploads"
UPLOADS.mkdir(parents=True, exist_ok=True)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./usmaniya.db")
# Render commonly supplies postgres:// or postgresql:// URLs. This project
# installs psycopg v3 (psycopg[binary]), so explicitly select its SQLAlchemy dialect.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
APP_ENV = os.getenv("APP_ENV", "production" if os.getenv("RENDER") else "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"
connect_args = {"check_same_thread": False, "timeout": 30} if DATABASE_URL.startswith("sqlite") else {"connect_timeout": 10}
engine_options = {"connect_args": connect_args, "pool_pre_ping": True, "pool_recycle": 1800}
if not DATABASE_URL.startswith("sqlite"):
    engine_options.update(pool_size=int(os.getenv("DB_POOL_SIZE", "5")), max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")), pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "20")))
engine = create_engine(DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

Base = declarative_base()

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(120), unique=True, nullable=False)
    image = Column(String(500), default="")
    active = Column(Boolean, default=True)
    sort_order = Column(Integer, default=0)

class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(180), nullable=False)
    slug = Column(String(200), unique=True, nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    description = Column(Text, default="")
    notes = Column(Text, default="")
    sizes_json = Column(Text, default="[]")
    price = Column(Float, nullable=False, default=0)
    sale_price = Column(Float, nullable=True)
    stock = Column(Integer, default=0)
    sku = Column(String(80), default="")
    image = Column(String(500), default="")
    active = Column(Boolean, default=True)
    featured = Column(Boolean, default=False)
    is_demo = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    category = relationship("Category")


class ProductVariant(Base):
    __tablename__ = "product_variants"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    label = Column(String(80), nullable=False)
    price = Column(Float, nullable=False, default=0)
    sale_price = Column(Float, nullable=True)
    stock = Column(Integer, default=0)
    sku = Column(String(80), default="")
    active = Column(Boolean, default=True)

class ProductReview(Base):
    __tablename__ = "product_reviews"
    id = Column(Integer, primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, default="")
    approved = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class WishlistItem(Base):
    __tablename__ = "wishlist_items"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)

class Coupon(Base):
    __tablename__ = "coupons"
    id = Column(Integer, primary_key=True)
    code = Column(String(40), unique=True, nullable=False)
    discount_type = Column(String(20), default="percent")
    discount_value = Column(Float, default=0)
    min_order = Column(Float, default=0)
    active = Column(Boolean, default=True)
    expires_at = Column(DateTime, nullable=True)

class ShippingRule(Base):
    __tablename__ = "shipping_rules"
    id = Column(Integer, primary_key=True)
    pincode_prefix = Column(String(10), default="")
    charge = Column(Float, default=0)
    min_order_free = Column(Float, default=0)
    active = Column(Boolean, default=True)

class ReturnRequest(Base):
    __tablename__ = "return_requests"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(Text, default="")
    status = Column(String(30), default="requested")
    created_at = Column(DateTime, default=datetime.utcnow)

class DiscountTier(Base):
    __tablename__ = "discount_tiers"
    id = Column(Integer, primary_key=True)
    min_qty = Column(Integer, nullable=False)
    discount_type = Column(String(20), default="percent") # percent or fixed
    discount_value = Column(Float, nullable=False)
    active = Column(Boolean, default=True)
    label = Column(String(160), default="")

class StoreSetting(Base):
    __tablename__ = "settings"
    key = Column(String(100), primary_key=True)
    value = Column(Text, default="")

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    order_number = Column(String(40), unique=True, nullable=False)
    customer_name = Column(String(160), nullable=False)
    phone = Column(String(20), nullable=False)
    email = Column(String(160), default="")
    address = Column(Text, nullable=False)
    pincode = Column(String(10), nullable=False)
    payment_method = Column(String(20), nullable=False)
    payment_status = Column(String(30), default="pending")
    order_status = Column(String(30), default="new")
    subtotal = Column(Float, default=0)
    discount = Column(Float, default=0)
    total = Column(Float, default=0)
    shipping_charge = Column(Float, default=0)
    items_json = Column(Text, default="[]")
    razorpay_order_id = Column(String(100), default="")
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    phone = Column(String(20), unique=True, nullable=False)
    name = Column(String(160), default="")
    email = Column(String(160), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

class Address(Base):
    __tablename__ = "addresses"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    label = Column(String(60), default="Home")
    recipient_name = Column(String(160), default="")
    phone = Column(String(20), default="")
    address = Column(Text, nullable=False)
    pincode = Column(String(10), nullable=False)
    is_default = Column(Boolean, default=False)

class BroadcastNotification(Base):
    __tablename__ = "broadcast_notifications"
    id = Column(Integer, primary_key=True)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

class RateLimitCounter(Base):
    __tablename__ = "rate_limit_counters"
    key = Column(String(255), primary_key=True)
    window_start = Column(Integer, nullable=False)
    hits = Column(Integer, nullable=False, default=0)

class StoredImage(Base):
    __tablename__ = "stored_images"
    id = Column(String(40), primary_key=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(80), nullable=False)
    data = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# Structured application logging: never log OTPs, passwords, payment secrets or full addresses.
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("usmaniya_aromas")

app = FastAPI(title="USMANIYA AROMAS", docs_url=None if IS_PRODUCTION else "/docs", redoc_url=None if IS_PRODUCTION else "/redoc")
# Signed-cookie sessions must use one persistent key in every environment.
# Do not generate a random key at process startup: that breaks sessions after
# restarts and when requests land on different Render workers/instances.
secret_key = os.getenv("SECRET_KEY", "").strip()
if len(secret_key) < 32:
    raise RuntimeError(
        "A persistent SECRET_KEY of at least 32 characters is required. "
        "Set it in Render Environment (and in local .env for development)."
    )
SESSION_MAX_AGE_SECONDS = int(os.getenv("SESSION_MAX_AGE_SECONDS", str(60 * 60 * 12)))
if SESSION_MAX_AGE_SECONDS < 300:
    raise RuntimeError("SESSION_MAX_AGE_SECONDS must be at least 300 seconds.")
# Cookie transport security is independent of APP_ENV. Render runs HTTPS even
# while the application is intentionally kept in development mode.
_default_secure_cookie = "true" if os.getenv("RENDER") else "false"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", _default_secure_cookie).strip().lower() in {"1", "true", "yes", "on"}
app.add_middleware(
    SessionMiddleware,
    secret_key=secret_key,
    session_cookie="ua_session",
    max_age=SESSION_MAX_AGE_SECONDS,
    path="/",
    same_site="lax",
    https_only=SESSION_COOKIE_SECURE,
)

# Database-backed rate limiting shared by all workers using the same database.
def _rate_limited(key: str, limit: int, window: int = 60) -> bool:
    now=int(time.time()); ws=now-(now % window)
    try:
        if engine.dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as ins
        elif engine.dialect.name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as ins
        else:
            with engine.begin() as conn:
                row=conn.execute(text("SELECT window_start,hits FROM rate_limit_counters WHERE key=:k"),{"k":key}).first()
                if not row or row.window_start != ws:
                    conn.execute(text("INSERT INTO rate_limit_counters(key,window_start,hits) VALUES(:k,:w,1) ON CONFLICT(key) DO UPDATE SET window_start=:w,hits=1"),{"k":key,"w":ws}); return False
                if row.hits >= limit: return True
                conn.execute(text("UPDATE rate_limit_counters SET hits=hits+1 WHERE key=:k"),{"k":key}); return False
        stmt=ins(RateLimitCounter).values(key=key,window_start=ws,hits=1)
        stmt=stmt.on_conflict_do_update(index_elements=[RateLimitCounter.key],set_={
            "window_start":ws,
            "hits":__import__('sqlalchemy').case((RateLimitCounter.window_start==ws,RateLimitCounter.hits+1),else_=1)
        })
        with engine.begin() as conn:
            conn.execute(stmt)
            hits=conn.execute(text("SELECT hits FROM rate_limit_counters WHERE key=:k"),{"k":key}).scalar_one()
        return int(hits)>limit
    except SQLAlchemyError:
        logger.exception("Rate limiter database unavailable")
        return True

@app.middleware("http")
async def security_middleware(request: Request, call_next):
    request_sessions=[]
    context_token=_request_sessions.set(request_sessions)
    client_ip = request.client.host if request.client else "unknown"
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin:
            from urllib.parse import urlparse
            if urlparse(origin).netloc.lower() != request.headers.get("host", "").lower():
                _close_request_sessions(request_sessions); _request_sessions.reset(context_token)
                return JSONResponse({"detail":"Invalid request origin"}, status_code=403)
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > 6 * 1024 * 1024:
            _close_request_sessions(request_sessions); _request_sessions.reset(context_token)
            return JSONResponse({"detail":"Request body too large"}, status_code=413)
        if request.url.path != "/admin/login":
            csrf_cookie=request.cookies.get("ua_csrf", "")
            csrf_header=request.headers.get("x-csrf-token", "")
            if not csrf_cookie or not csrf_header or not hmac.compare_digest(csrf_cookie,csrf_header):
                _close_request_sessions(request_sessions); _request_sessions.reset(context_token)
                return JSONResponse({"detail":"CSRF validation failed. Refresh the page and retry."},status_code=403)
    if request.url.path in {"/api/auth/request-otp", "/api/auth/verify-otp", "/admin/login"}:
        limit = 5 if request.url.path != "/admin/login" else 8
        if _rate_limited(f"{request.url.path}:{client_ip}", limit):
            _close_request_sessions(request_sessions); _request_sessions.reset(context_token)
            return JSONResponse({"detail":"Too many attempts. Please try again later."}, status_code=429)
    started = time.time()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled request error path=%s method=%s", request.url.path, request.method)
        response = JSONResponse({"detail":"Internal server error"}, status_code=500)
    if request.method in {"GET","HEAD"} and not request.cookies.get("ua_csrf"):
        response.set_cookie("ua_csrf",secrets.token_urlsafe(32),httponly=False,secure=SESSION_COOKIE_SECURE,samesite="lax",path="/",max_age=SESSION_MAX_AGE_SECONDS)
    _close_request_sessions(request_sessions)
    _request_sessions.reset(context_token)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", "default-src 'self' https: data:; img-src 'self' https: data:; style-src 'self' 'unsafe-inline' https:; script-src 'self' 'unsafe-inline' https:; frame-ancestors 'none';")
    logger.info("request method=%s path=%s status=%s duration_ms=%d", request.method, request.url.path, response.status_code, int((time.time()-started)*1000))
    return response

@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc):
    return JSONResponse({"detail":exc.detail}, status_code=exc.status_code, headers=getattr(exc,"headers",None))

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse({"detail":"Invalid request data", "errors":exc.errors()}, status_code=422)

@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("Database operation failed path=%s", request.url.path)
    return JSONResponse({"detail":"A database error occurred. Please retry."}, status_code=503)

app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

_request_sessions = contextvars.ContextVar("ua_request_sessions", default=None)
def _close_request_sessions(sessions):
    for db in reversed(sessions):
        try: db.close()
        except Exception: logger.exception("Failed closing request database session")
def request_db_session():
    db=SessionLocal()
    active=_request_sessions.get()
    if active is not None: active.append(db)
    return db
def db_session():
    db=request_db_session()
    try: yield db
    finally: db.close()

def setting(db, key, default=""):
    row = db.get(StoreSetting, key)
    return row.value if row else default

def set_setting(db, key, value):
    row = db.get(StoreSetting, key)
    if not row: row = StoreSetting(key=key); db.add(row)
    row.value = value

def admin_ok(request):
    """Validate the signed admin session and its application-level age."""
    if request.session.get("admin") is not True:
        return False
    authenticated_at = request.session.get("admin_authenticated_at")
    try:
        authenticated_at = int(authenticated_at)
    except (TypeError, ValueError):
        request.session.clear()
        return False
    if authenticated_at > int(time.time()) or int(time.time()) - authenticated_at > SESSION_MAX_AGE_SECONDS:
        request.session.clear()
        return False
    return True

def require_admin(request):
    if not admin_ok(request):
        raise HTTPException(status_code=401, detail="Admin session missing or expired. Please login again.")

def slugify(value):
    import re
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") + "-" + uuid.uuid4().hex[:5]

def product_dict(p, db):
    return {"id":p.id,"name":p.name,"slug":p.slug,"category_id":p.category_id,
            "category":p.category.name if p.category else "Uncategorised",
            "description":p.description,"notes":p.notes,"variants":[{"id":v.id,"label":v.label,"price":v.price,"sale_price":v.sale_price,"stock":v.stock} for v in db.query(ProductVariant).filter_by(product_id=p.id,active=True).all()],"price":p.price,"sale_price":p.sale_price,
            "stock":p.stock,"sku":p.sku,"image":p.image,"active":p.active,"featured":p.featured,"is_demo":p.is_demo}

def calculate_discount(db, qty, subtotal):
    tiers = db.query(DiscountTier).filter(DiscountTier.active == True).order_by(DiscountTier.min_qty.desc()).all()
    for tier in tiers:
        if qty >= tier.min_qty:
            amount = subtotal * tier.discount_value / 100 if tier.discount_type == "percent" else tier.discount_value
            return min(round(amount,2), subtotal), tier.label or f"{tier.discount_value:g}{'%' if tier.discount_type=='percent' else ' off'}"
    return 0, ""

@app.on_event("startup")
def seed():
    # Lightweight schema migration for an earlier starter database.
    product_columns = {col["name"] for col in sa_inspect(engine).get_columns("products")}
    with engine.begin() as conn:
        if "notes" not in product_columns: conn.execute(text("ALTER TABLE products ADD COLUMN notes TEXT DEFAULT ''"))
        if "sizes_json" not in product_columns: conn.execute(text("ALTER TABLE products ADD COLUMN sizes_json TEXT DEFAULT '[]'"))
    if "is_demo" not in product_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE products ADD COLUMN is_demo BOOLEAN DEFAULT FALSE"))
    order_columns = {col["name"] for col in sa_inspect(engine).get_columns("orders")}
    if "user_id" not in order_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE orders ADD COLUMN user_id INTEGER"))
    if "shipping_charge" not in order_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE orders ADD COLUMN shipping_charge FLOAT DEFAULT 0"))
    db = request_db_session()
    # One-time migration of previously uploaded local images into the database.
    for old_image in UPLOADS.glob("*"):
        if not old_image.is_file():
            continue
        try:
            raw=old_image.read_bytes()
            if not raw or len(raw)>5*1024*1024:
                continue
            media_id=uuid.uuid5(uuid.NAMESPACE_URL, str(old_image.name)).hex
            if not db.get(StoredImage, media_id):
                suffix=old_image.suffix.lower()
                mime={".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".webp":"image/webp"}.get(suffix)
                if not mime:
                    continue
                db.add(StoredImage(id=media_id,filename=old_image.name,content_type=mime,data=raw))
            old_url=f"/static/uploads/{old_image.name}"
            new_url=f"/media/{media_id}"
            db.query(Product).filter(Product.image==old_url).update({Product.image:new_url},synchronize_session=False)
            for key in ["logo","hero_image"]:
                row=db.get(StoreSetting,key)
                if row and row.value==old_url: row.value=new_url
        except OSError:
            logger.exception("Could not migrate uploaded image %s", old_image.name)
    if db.query(Category).count() == 0:
        for i,n in enumerate(["Attar","Perfume","Bakhoor","Scented Candles","Room Freshener","Car Freshener"]):
            db.add(Category(name=n, slug=slugify(n), sort_order=i))
    db.flush()
    if db.query(DiscountTier).count() == 0:
        db.add_all([
            DiscountTier(min_qty=2, discount_type="percent", discount_value=5, label="Buy 2 and save 5%"),
            DiscountTier(min_qty=3, discount_type="percent", discount_value=10, label="Buy 3 and save 10%"),
            DiscountTier(min_qty=5, discount_type="percent", discount_value=15, label="Buy 5 and save 15%")
        ])
    if db.query(Product).count() == 0:
        category_by_name = {c.name: c.id for c in db.query(Category).all()}
        # Illustrative sample catalogue across every category known so far.
        # All rows are flagged as samples until the client confirms exact SKUs and pricing.
        demo_products = [
            ("Royal Oud Attar", "Attar", 499, 399, "Oud-inspired attar. SAMPLE listing: replace with confirmed product details.", "royal-oud.svg", True),
            ("Musk Al Tahara Attar", "Attar", 399, 329, "Soft clean musk-inspired attar. SAMPLE listing.", "white-musk.svg", True),
            ("Rose Gold Attar", "Attar", 349, 299, "Floral rose-inspired concentrated fragrance. SAMPLE listing.", "rose-attar.svg", False),
            ("Oud Royale Eau de Parfum", "Perfume", 999, 849, "Oud-inspired signature spray fragrance. SAMPLE listing.", "oud-perfume.svg", True),
            ("Amber Nights Perfume", "Perfume", 899, 749, "Warm amber-inspired fragrance. SAMPLE listing.", "amber-perfume.svg", True),
            ("White Musk Perfume", "Perfume", 799, 699, "Clean musk-inspired fragrance. SAMPLE listing.", "musk-perfume.svg", False),
            ("Royal Oud Bakhoor", "Bakhoor", 599, 499, "Rich oud-inspired bakhoor. SAMPLE listing.", "oud-bakhoor.svg", True),
            ("Arabian Nights Bakhoor", "Bakhoor", 549, 449, "Warm oriental-inspired home fragrance. SAMPLE listing.", "arabian-bakhoor.svg", False),
            ("Sandalwood Bakhoor", "Bakhoor", 499, 429, "Woody sandalwood-inspired aromatic blend. SAMPLE listing.", "sandal-bakhoor.svg", False),
            ("Amber Glow Scented Candle", "Scented Candles", 599, 499, "Warm amber-inspired candle. SAMPLE listing.", "amber-candle.svg", True),
            ("Rose Oud Scented Candle", "Scented Candles", 649, 549, "Floral woody-inspired candle. SAMPLE listing.", "rose-candle.svg", False),
            ("Vanilla Woods Candle", "Scented Candles", 549, 469, "Cosy vanilla and woods-inspired candle. SAMPLE listing.", "vanilla-candle.svg", False),
            ("Luxury Oud Room Spray", "Room Freshener", 399, 329, "Oud-inspired room fragrance spray. SAMPLE listing.", "oud-room.svg", True),
            ("Fresh Linen Room Freshener", "Room Freshener", 349, 299, "Fresh linen-inspired room fragrance. SAMPLE listing.", "linen-room.svg", False),
            ("Rose Mist Room Freshener", "Room Freshener", 349, 299, "Light floral-inspired room fragrance. SAMPLE listing.", "rose-room.svg", False),
            ("Car Perfume - Midnight Oud", "Car Freshener", 299, 249, "Woody oud-inspired car fragrance. SAMPLE listing.", "midnight-car.svg", True),
            ("Car Freshener - Aqua Drive", "Car Freshener", 249, 199, "Fresh aquatic-inspired car fragrance. SAMPLE listing.", "aqua-car.svg", False),
            ("Car Perfume - Musk Elite", "Car Freshener", 299, 249, "Smooth musk-inspired car fragrance. SAMPLE listing.", "musk-car.svg", False),
        ]
        for name, cat, price, sale, desc, image, featured in demo_products:
            db.add(Product(name=name, slug=slugify(name), category_id=category_by_name.get(cat),
                           description=desc, price=price, sale_price=sale, stock=25,
                           sku="UA-DEMO-"+image.replace('.svg','').upper(),
                           image="/static/products/"+image, active=True, featured=featured, is_demo=True))
    defaults = {"store_name":"USMANIYA AROMAS","tagline":"An Aroma Beyond Words",
                "announcement":"Discover your signature fragrance",
                "hero_title":"A Fragrance That Becomes Your Signature",
                "hero_subtitle":"Explore premium attars, perfumes and home fragrances.",
                "logo":"/static/brand-mark.svg","hero_image":"/static/hero.svg",
                "shipping_note":"Pan-India delivery | Secure checkout", "whatsapp_number":os.getenv("WHATSAPP_BUSINESS_NUMBER","919169433243")}
    for k,v in defaults.items():
        if not db.get(StoreSetting,k): set_setting(db,k,v)
    db.commit(); db.close()

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    db=request_db_session()
    product_rows=db.query(Product).filter_by(active=True).order_by(Product.featured.desc(),Product.id.desc()).all()
    data={"request":request,"categories":db.query(Category).filter_by(active=True).order_by(Category.sort_order).all(),
          "products":product_rows,"store_products":[product_dict(p, db) for p in product_rows],
          "tiers":db.query(DiscountTier).filter_by(active=True).order_by(DiscountTier.min_qty).all(),
          "store_name":setting(db,"store_name","USMANIYA AROMAS"),"tagline":setting(db,"tagline","An Aroma Beyond Words"),
          "announcement":setting(db,"announcement",""),"hero_title":setting(db,"hero_title",""),
          "hero_subtitle":setting(db,"hero_subtitle",""),"logo":setting(db,"logo","/static/brand-mark.svg"),
          "hero_image":setting(db,"hero_image","/static/hero.svg"),"shipping_note":setting(db,"shipping_note",""),"whatsapp_number":setting(db,"whatsapp_number",os.getenv("WHATSAPP_BUSINESS_NUMBER","919169433243")),"is_logged_in":bool(request.session.get("user_id")),"user_phone":request.session.get("user_phone","")}
    db.close()
    return templates.TemplateResponse("index.html",data)


@app.post("/api/auth/request-otp")
async def request_otp(request: Request):
    try: data = await request.json()
    except Exception: raise HTTPException(400, "Invalid JSON body")
    phone = re.sub(r"\D", "", str(data.get("phone", "")))[-10:]
    if not re.fullmatch(r"[6-9]\d{9}", phone): raise HTTPException(400, "Enter a valid 10-digit Indian mobile number.")
    # Production must integrate an SMS provider; never expose a fixed OTP in a production response.
    if IS_PRODUCTION and not os.getenv("OTP_PROVIDER_CONFIGURED"):
        raise HTTPException(503, "OTP service is not configured. Please contact the store.")
    otp = os.getenv("DEMO_OTP", "1111") if not IS_PRODUCTION else None
    request.session["pending_phone"] = phone
    request.session["pending_otp_hash"] = hashlib.sha256(otp.encode()).hexdigest() if otp else None
    request.session["otp_expires"] = int(time.time()) + 300
    request.session["otp_attempts"] = 0
    result = {"ok": True, "message": "OTP request accepted."}
    if not IS_PRODUCTION: result["demo_otp"] = otp
    return result

@app.post("/api/auth/verify-otp")
async def verify_otp(request: Request):
    try: data = await request.json()
    except Exception: raise HTTPException(400, "Invalid JSON body")
    phone = re.sub(r"\D", "", str(data.get("phone", "")))[-10:]
    otp = str(data.get("otp", ""))[:10]
    expected_hash = request.session.get("pending_otp_hash")
    if request.session.get("pending_phone") != phone or not expected_hash:
        raise HTTPException(400, "Request a new OTP first.")
    if int(time.time()) > int(request.session.get("otp_expires", 0)):
        request.session.pop("pending_otp_hash", None); raise HTTPException(400, "OTP expired. Request a new one.")
    attempts = int(request.session.get("otp_attempts", 0)) + 1
    request.session["otp_attempts"] = attempts
    if attempts > 5:
        request.session.pop("pending_otp_hash", None); raise HTTPException(429, "Too many incorrect attempts. Request a new OTP.")
    if not hmac.compare_digest(hashlib.sha256(otp.encode()).hexdigest(), expected_hash):
        raise HTTPException(400, "Invalid mobile number or OTP.")
    db = request_db_session()
    try:
        user = db.query(User).filter_by(phone=phone).first()
        if not user:
            user = User(phone=phone); db.add(user); db.commit(); db.refresh(user)
        # Rotate session contents after authentication to reduce session fixation risk.
        request.session.clear()
        request.session["user_id"] = user.id
        request.session["user_phone"] = user.phone
        return {"ok": True, "user": {"id": user.id, "phone": user.phone, "name": user.name, "email": user.email}}
    except Exception:
        db.rollback(); raise
    finally:
        db.close()

@app.get("/api/auth/me")
def auth_me(request: Request):
    uid=request.session.get("user_id")
    if not uid: return {"authenticated":False}
    db=request_db_session(); user=db.get(User,uid)
    if not user: request.session.clear(); db.close(); return {"authenticated":False}
    result={"authenticated":True,"user":{"id":user.id,"phone":user.phone,"name":user.name,"email":user.email}}
    db.close(); return result

@app.post("/api/auth/logout")
def auth_logout(request: Request):
    # Clear the complete signed session, not only selected customer keys.
    request.session.clear()
    response = JSONResponse({"ok": True, "authenticated": False})
    response.delete_cookie("ua_session", path="/", secure=SESSION_COOKIE_SECURE,
                           httponly=True, samesite="lax")
    return response

def current_user(request: Request, db):
    uid=request.session.get("user_id")
    if not uid:
        db.close()
        raise HTTPException(401,"Please login first.")
    user=db.get(User,uid)
    if not user:
        db.close()
        raise HTTPException(401,"Please login first.")
    return user

@app.get("/api/account")
def account_data(request: Request):
    db=request_db_session(); user=current_user(request,db)
    addresses=db.query(Address).filter_by(user_id=user.id).all()
    orders=db.query(Order).filter_by(user_id=user.id).order_by(Order.id.desc()).all()
    notices=db.query(BroadcastNotification).order_by(BroadcastNotification.id.desc()).limit(30).all()
    result={"user":{"name":user.name,"phone":user.phone,"email":user.email},
      "addresses":[{"id":a.id,"label":a.label,"recipient_name":a.recipient_name,"phone":a.phone,"address":a.address,"pincode":a.pincode,"is_default":a.is_default} for a in addresses],
      "orders":[{"id":o.id,"order_number":o.order_number,"status":o.order_status,"payment_status":o.payment_status,"payment_method":o.payment_method,"subtotal":o.subtotal,"discount":o.discount,"total":o.total,"items":json.loads(o.items_json or "[]"),"created_at":o.created_at.strftime("%d %b %Y, %I:%M %p")} for o in orders],
      "notifications":[{"id":n.id,"title":n.title,"message":n.message,"created_at":n.created_at.strftime("%d %b %Y")} for n in notices]}
    db.close(); return result

@app.put("/api/account/profile")
async def update_profile(request: Request):
    d=await request.json(); db=request_db_session(); user=current_user(request,db)
    user.name=str(d.get("name","")).strip()[:160]; user.email=str(d.get("email","")).strip()[:160]
    if user.email and not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}", user.email):
        db.close(); raise HTTPException(400, "Enter a valid email address.")
    db.commit(); db.close(); return {"ok":True}

@app.post("/api/account/addresses")
async def add_address(request: Request):
    d=await request.json(); db=request_db_session(); user=current_user(request,db)
    address=str(d.get("address", "")).strip(); pincode=str(d.get("pincode", "")).strip()
    if not address or len(address)>1000 or not re.fullmatch(r"[1-9][0-9]{5}", pincode):
        db.close(); raise HTTPException(400,"Enter a valid address and 6-digit Indian PIN code.")
    if d.get("is_default"): 
        for a in db.query(Address).filter_by(user_id=user.id): a.is_default=False
    a=Address(user_id=user.id,label=d.get("label","Home"),recipient_name=d.get("recipient_name",user.name),phone=d.get("phone",user.phone),address=address,pincode=pincode,is_default=bool(d.get("is_default")))
    db.add(a); db.commit(); db.close(); return {"ok":True}

@app.delete("/api/account/addresses/{address_id}")
def delete_address(address_id:int, request: Request):
    db=request_db_session(); user=current_user(request,db); a=db.query(Address).filter_by(id=address_id,user_id=user.id).first()
    if a: db.delete(a); db.commit()
    db.close(); return {"ok":True}

@app.get("/api/orders/track/{order_number}")
def track_order(order_number:str, request: Request):
    db=request_db_session(); user=current_user(request,db)
    order=db.query(Order).filter_by(order_number=order_number,user_id=user.id).first()
    if not order: db.close(); raise HTTPException(404,"Order not found for your account.")
    result={"order_number":order.order_number,"status":order.order_status,"payment_status":order.payment_status,"total":order.total,"created_at":order.created_at.strftime("%d %b %Y, %I:%M %p"),"items":json.loads(order.items_json or "[]"),"address":order.address,"pincode":order.pincode}
    db.close(); return result


@app.post("/api/admin/orders/{order_id}/status")
async def update_order_status(order_id:int, request:Request):
    require_admin(request); d=await request.json()
    allowed={"new","confirmed","processing","packed","shipped","out_for_delivery","delivered","cancelled"}
    status=str(d.get("status","")).lower()
    if status not in allowed: raise HTTPException(400,"Invalid order status.")
    db=request_db_session(); order=db.get(Order,order_id)
    if not order: db.close(); raise HTTPException(404,"Order not found.")
    order.order_status=status; db.commit(); db.close(); return {"ok":True}

@app.post("/api/admin/notifications")
async def broadcast_notification(request: Request):
    require_admin(request); d=await request.json()
    title=str(d.get("title","")).strip(); message=str(d.get("message","")).strip()
    if not title or not message: raise HTTPException(400,"Title and message are required.")
    db=request_db_session(); n=BroadcastNotification(title=title,message=message); db.add(n); db.commit()
    count=db.query(User).count(); db.close()
    return {"ok":True,"users_notified":count}

@app.get("/api/catalog")
def catalog():
    db=request_db_session()
    result={"categories":[{"id":c.id,"name":c.name,"image":c.image} for c in db.query(Category).filter_by(active=True).order_by(Category.sort_order)],
            "products":[product_dict(p, db) for p in db.query(Product).filter_by(active=True).all()],
            "tiers":[{"min_qty":t.min_qty,"discount_type":t.discount_type,"discount_value":t.discount_value,"label":t.label} for t in db.query(DiscountTier).filter_by(active=True).order_by(DiscountTier.min_qty)]}
    db.close(); return result

@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    response = templates.TemplateResponse("admin.html", {"request":request,"logged_in":admin_ok(request)})
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return response

@app.post("/admin/login")
def login(request: Request, username: str=Form(...), password: str=Form(...)):
    configured_user = os.getenv("ADMIN_USERNAME")
    configured_password = os.getenv("ADMIN_PASSWORD")
    if not configured_user or not configured_password:
        logger.error("Admin login blocked: ADMIN_USERNAME/ADMIN_PASSWORD not configured")
        return RedirectResponse("/admin?error=config", status_code=303)
    if not hmac.compare_digest(username, configured_user) or not hmac.compare_digest(password, configured_password):
        logger.warning("Admin authentication failed")
        return RedirectResponse("/admin?error=1",status_code=303)
    # Replace any prior customer/OTP session with a fresh admin-only session.
    request.session.clear()
    request.session["admin"] = True
    request.session["admin_authenticated_at"] = int(time.time())
    response = RedirectResponse("/admin", status_code=303)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return response

@app.get("/api/admin/session")
def admin_session_status(request: Request):
    # Safe diagnostic: never return cookie contents or signing/session secrets.
    authenticated = admin_ok(request)
    return {"authenticated": authenticated, "session_max_age_seconds": SESSION_MAX_AGE_SECONDS,
            "cookie_name": "ua_session", "cookie_secure": SESSION_COOKIE_SECURE}

@app.post("/admin/logout")
def logout(request: Request):
    request.session.clear()
    response = RedirectResponse("/admin", status_code=303)
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return response


@app.get("/api/products/{pid}/reviews")
def product_reviews(pid:int):
    db=request_db_session()
    rows=db.query(ProductReview).filter_by(product_id=pid,approved=True).order_by(ProductReview.id.desc()).all()
    out=[{"rating":r.rating,"comment":r.comment,"created_at":r.created_at.strftime("%d %b %Y")} for r in rows]
    db.close(); return out

@app.post("/api/products/{pid}/reviews")
async def create_review(pid:int,request:Request):
    if not request.session.get("user_id"): raise HTTPException(401,"Login required to review.")
    d=await request.json()
    try: rating=int(d.get("rating",0))
    except (TypeError, ValueError): raise HTTPException(400,"Select 1 to 5 stars.")
    if rating<1 or rating>5: raise HTTPException(400,"Select 1 to 5 stars.")
    db=request_db_session(); user=db.get(User,request.session["user_id"])
    purchased=False
    for o in db.query(Order).filter_by(user_id=user.id,order_status='delivered').all():
        if any(int(i.get("product_id",0))==pid for i in json.loads(o.items_json or "[]")): purchased=True
    if not purchased: db.close(); raise HTTPException(403,"You can review this product after your order is delivered.")
    if db.query(ProductReview).filter_by(product_id=pid,user_id=user.id).first(): db.close(); raise HTTPException(409,"You have already reviewed this product.")
    db.add(ProductReview(product_id=pid,user_id=user.id,rating=rating,comment=str(d.get("comment",""))[:2000],approved=False)); db.commit(); db.close()
    return {"ok":True,"message":"Review submitted successfully."}

@app.get("/api/account/wishlist")
def get_wishlist(request:Request):
    db=request_db_session(); user=current_user(request,db)
    rows=db.query(WishlistItem).filter_by(user_id=user.id).all()
    out=[r.product_id for r in rows]; db.close(); return {"product_ids":out}

@app.post("/api/account/wishlist/{pid}")
def toggle_wishlist(pid:int,request:Request):
    db=request_db_session(); user=current_user(request,db)
    row=db.query(WishlistItem).filter_by(user_id=user.id,product_id=pid).first()
    if row: db.delete(row); added=False
    else: db.add(WishlistItem(user_id=user.id,product_id=pid)); added=True
    db.commit(); db.close(); return {"added":added}

@app.post("/api/admin/reviews/{rid}/approve")
def approve_review(rid:int,request:Request):
    require_admin(request); db=request_db_session(); r=db.get(ProductReview,rid)
    if not r: db.close(); raise HTTPException(404,"Review not found")
    r.approved=True; db.commit(); db.close(); return {"ok":True}

@app.get("/api/admin/reviews")
def admin_reviews(request:Request):
    require_admin(request); db=request_db_session()
    rows=db.query(ProductReview).order_by(ProductReview.id.desc()).all()
    out=[{"id":r.id,"product_id":r.product_id,"rating":r.rating,"comment":r.comment,"approved":r.approved} for r in rows]
    db.close(); return out

@app.post("/api/admin/coupons")
async def create_coupon(request:Request):
    require_admin(request); d=await request.json(); db=request_db_session()
    code=str(d.get("code","")).strip().upper()
    if not code: db.close(); raise HTTPException(400,"Coupon code required")
    c=db.query(Coupon).filter_by(code=code).first() or Coupon(code=code)
    c.discount_type=str(d.get("discount_type", "percent"))
    try: c.discount_value=float(d.get("discount_value", 0)); c.min_order=float(d.get("min_order", 0))
    except (TypeError, ValueError): db.close(); raise HTTPException(400, "Invalid coupon values")
    if c.discount_type not in {"percent", "fixed"} or c.discount_value <= 0 or c.min_order < 0 or (c.discount_type == "percent" and c.discount_value > 100):
        db.close(); raise HTTPException(400, "Coupon discount is outside allowed limits")
    c.active=bool(d.get("active",True))
    db.add(c); db.commit(); db.close(); return {"ok":True}

@app.post("/api/coupons/validate")
async def validate_coupon(request:Request):
    d=await request.json(); db=request_db_session(); c=db.query(Coupon).filter_by(code=str(d.get("code","")).upper(),active=True).first()
    try: amount=float(d.get("subtotal",0))
    except (TypeError, ValueError): db.close(); raise HTTPException(400,"Invalid subtotal")
    if amount < 0 or amount > 10000000: db.close(); raise HTTPException(400,"Invalid subtotal")
    if not c or amount<c.min_order: db.close(); raise HTTPException(400,"Coupon invalid or minimum order not reached")
    discount=amount*c.discount_value/100 if c.discount_type=="percent" else c.discount_value
    db.close(); return {"discount":min(discount,amount),"code":c.code}

@app.post("/api/account/returns")
async def request_return(request:Request):
    d=await request.json(); db=request_db_session(); user=current_user(request,db)
    order=db.query(Order).filter_by(order_number=d.get("order_number"),user_id=user.id).first()
    if not order: db.close(); raise HTTPException(404,"Order not found")
    db.add(ReturnRequest(order_id=order.id,user_id=user.id,reason=str(d.get("reason",""))[:1500]))
    db.commit(); db.close(); return {"ok":True,"message":"Return request submitted."}

@app.get("/api/account/invoice/{order_number}")
def invoice(order_number:str,request:Request):
    from fastapi.responses import Response
    from io import BytesIO
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    db=request_db_session()
    try:
        user=current_user(request,db)
        o=db.query(Order).filter_by(order_number=order_number,user_id=user.id).first()
        if not o: raise HTTPException(404,"Order not found")
        settings={k:setting(db,k,"") for k in ["store_name","gstin","business_address","business_email"]}
        buf=BytesIO(); doc=SimpleDocTemplate(buf,pagesize=A4,rightMargin=36,leftMargin=36,topMargin=36,bottomMargin=36)
        styles=getSampleStyleSheet(); story=[Paragraph(settings["store_name"] or "USMANIYA AROMAS",styles["Title"]),Paragraph("INVOICE / ORDER RECEIPT",styles["Heading2"]),Paragraph(f"Order: {o.order_number} | Date: {o.created_at.strftime('%d-%m-%Y')}",styles["Normal"]),Paragraph(f"Customer: {o.customer_name} | Phone: {o.phone}",styles["Normal"]),Paragraph(f"Address: {o.address}, PIN: {o.pincode}",styles["Normal"]),Paragraph(f"GSTIN: {settings['gstin'] or 'Not configured'}",styles["Normal"]),Spacer(1,12)]
        rows=[["Item","Variant","Qty","Unit Price","Amount"]]
        for item in json.loads(o.items_json or "[]"):
            q=int(item.get("quantity",0)); price=float(item.get("unit_price",0)); rows.append([str(item.get("name",""))[:60],str(item.get("variant",""))[:25],str(q),f"Rs. {price:.2f}",f"Rs. {q*price:.2f}"])
        rows += [["","","","Subtotal",f"Rs. {o.subtotal:.2f}"],["","","","Discount",f"- Rs. {o.discount:.2f}"],["","","","Shipping",f"Rs. {float(o.shipping_charge or 0):.2f}"],["","","","Total",f"Rs. {o.total:.2f}"]]
        table=Table(rows,colWidths=[185,85,35,85,90],repeatRows=1); table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#eee7d5")),("GRID",(0,0),(-1,-1),0.4,colors.grey),("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("ALIGN",(2,1),(-1,-1),"RIGHT"),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)])); story.append(table)
        story += [Spacer(1,12),Paragraph("Order receipt generated electronically. Configure GSTIN and applicable tax breakup before using this as a statutory GST tax invoice.",styles["Italic"])]
        doc.build(story)
        return Response(buf.getvalue(),media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="invoice-{o.order_number}.pdf"'})
    finally: db.close()

@app.get("/api/admin/data")
def admin_data(request: Request):
    require_admin(request); db=request_db_session()
    data={"categories":[{"id":c.id,"name":c.name,"active":c.active,"sort_order":c.sort_order} for c in db.query(Category).all()],
          "products":[product_dict(p, db) for p in db.query(Product).all()],
          "tiers":[{"id":t.id,"min_qty":t.min_qty,"discount_type":t.discount_type,"discount_value":t.discount_value,"active":t.active,"label":t.label} for t in db.query(DiscountTier).order_by(DiscountTier.min_qty)],
          "orders":[{"id":o.id,"number":o.order_number,"customer":o.customer_name,"phone":o.phone,"total":o.total,"payment":o.payment_method,"status":o.order_status,"created":o.created_at.strftime("%d %b %Y")} for o in db.query(Order).order_by(Order.id.desc()).limit(100)],
          "settings":{k:setting(db,k,"") for k in ["store_name","tagline","announcement","hero_title","hero_subtitle","logo","hero_image","shipping_note","whatsapp_number"]}}
    db.close(); return data

@app.post("/api/admin/categories")
async def save_category(request:Request):
    require_admin(request); d=await request.json(); db=request_db_session()
    c=db.get(Category,d.get("id")) if d.get("id") else Category()
    c.name=d["name"].strip(); c.slug=c.slug if c.id else slugify(c.name)
    c.active=bool(d.get("active",True)); c.sort_order=int(d.get("sort_order",0))
    db.add(c); db.commit(); db.close(); return {"ok":True}

@app.delete("/api/admin/categories/{cid}")
def delete_category(cid:int,request:Request):
    require_admin(request); db=request_db_session()
    try:
        c=db.get(Category,cid)
        if not c: return {"ok":True,"deleted":False}
        # Preserve products and historical orders: detach products before removing category.
        db.query(Product).filter_by(category_id=cid).update({Product.category_id:None}, synchronize_session=False)
        db.delete(c); db.commit()
        return {"ok":True,"deleted":True,"products_uncategorised":True}
    except Exception:
        db.rollback(); raise
    finally: db.close()

@app.post("/api/admin/products")
async def save_product(request:Request):
    require_admin(request); d=await request.json(); db=request_db_session()
    p=db.get(Product,d.get("id")) if d.get("id") else Product()
    name=str(d.get("name", "")).strip()
    try: price=float(d.get("price")); sale_price=float(d["sale_price"]) if d.get("sale_price") not in (None, "") else None; stock=int(d.get("stock", 0))
    except (TypeError, ValueError): db.close(); raise HTTPException(400, "Invalid product price or stock")
    if not name or len(name)>180 or price<0 or (sale_price is not None and (sale_price<0 or sale_price>price)) or stock<0 or stock>1000000:
        db.close(); raise HTTPException(400, "Product name, price, sale price or stock is invalid")
    p.name=name; p.slug=p.slug if p.id else slugify(p.name)
    p.category_id=d.get("category_id") or None; p.description=str(d.get("description", ""))[:5000]; p.notes=str(d.get("notes", ""))[:3000]
    p.price=price; p.sale_price=sale_price
    p.stock=stock; p.sku=str(d.get("sku", ""))[:80]; p.image=str(d.get("image", ""))[:500]
    p.active=bool(d.get("active",True)); p.featured=bool(d.get("featured",False)); p.is_demo=False
    db.add(p); db.flush()
    if "variants" in d:
        db.query(ProductVariant).filter_by(product_id=p.id).delete()
        for v in d.get("variants",[]):
            db.add(ProductVariant(product_id=p.id,label=str(v.get("label","")).strip(),price=float(v.get("price",0)),sale_price=float(v["sale_price"]) if v.get("sale_price") not in (None,"") else None,stock=int(v.get("stock",0)),sku=str(v.get("sku",""))))
    db.commit(); db.close(); return {"ok":True}

@app.delete("/api/admin/products/{pid}")
def delete_product(pid:int,request:Request):
    require_admin(request); db=request_db_session()
    try:
        p=db.get(Product,pid)
        if not p: return {"ok":True,"deleted":False}
        # Soft-delete so existing orders/reviews retain their product references.
        p.active=False; p.featured=False
        db.query(ProductVariant).filter_by(product_id=pid).update({ProductVariant.active:False}, synchronize_session=False)
        db.commit()
        return {"ok":True,"deleted":True,"soft_deleted":True}
    except Exception:
        db.rollback(); raise
    finally: db.close()

@app.post("/api/admin/tiers")
async def save_tier(request:Request):
    require_admin(request); d=await request.json(); db=request_db_session()
    t=db.get(DiscountTier,d.get("id")) if d.get("id") else DiscountTier()
    t.min_qty=int(d["min_qty"]); t.discount_type=d["discount_type"]
    t.discount_value=float(d["discount_value"]); t.label=d.get("label","")
    t.active=bool(d.get("active",True)); db.add(t); db.commit(); db.close(); return {"ok":True}

@app.delete("/api/admin/tiers/{tid}")
def delete_tier(tid:int,request:Request):
    require_admin(request); db=request_db_session(); t=db.get(DiscountTier,tid)
    if t: db.delete(t); db.commit()
    db.close(); return {"ok":True}

@app.post("/api/admin/settings")
async def save_settings(request:Request):
    require_admin(request); d=await request.json(); db=request_db_session()
    for k,v in d.items():
        if k in ["store_name","tagline","announcement","hero_title","hero_subtitle","shipping_note","whatsapp_number","gstin","business_address","business_email"]: set_setting(db,k,str(v))
    db.commit(); db.close(); return {"ok":True}

@app.get("/media/{media_id}")
def get_stored_image(media_id: str):
    from fastapi.responses import Response
    db=request_db_session()
    try:
        item=db.get(StoredImage,media_id)
        if not item: raise HTTPException(404,"Image not found")
        return Response(item.data,media_type=item.content_type,headers={"Cache-Control":"public, max-age=31536000, immutable","X-Content-Type-Options":"nosniff"})
    finally: db.close()

@app.post("/api/admin/upload/{kind}")
async def upload_image(kind:str,request:Request,file:UploadFile=File(...)):
    require_admin(request)
    if kind not in ["logo","hero","product"]: raise HTTPException(400,"Invalid image type")
    ext=Path(file.filename or "").suffix.lower()
    if ext not in [".png",".jpg",".jpeg",".webp"]: raise HTTPException(400,"Use PNG, JPG or WEBP")
    content=await file.read()
    if len(content)>5*1024*1024: raise HTTPException(400,"Maximum image size is 5 MB")
    try:
        from PIL import Image
        import io
        im=Image.open(io.BytesIO(content)); im.verify()
        im=Image.open(io.BytesIO(content)); w,h=im.size
        if im.format not in {"PNG", "JPEG", "WEBP"}: raise ValueError("Unsupported image format")
    except Exception: raise HTTPException(400,"Invalid image")
    if kind=="logo" and (w<300 or h<80): raise HTTPException(400,"Logo minimum size: 300 x 80 px")
    if kind=="hero" and (w<1200 or h<400): raise HTTPException(400,"Hero banner minimum size: 1200 x 400 px")
    if kind=="product" and (w<500 or h<500): raise HTTPException(400,"Product image minimum size: 500 x 500 px")
    name=f"{kind}-{uuid.uuid4().hex}{ext}"; media_id=uuid.uuid4().hex
    content_type={"PNG":"image/png","JPEG":"image/jpeg","WEBP":"image/webp"}[im.format]
    db=request_db_session()
    try:
        db.add(StoredImage(id=media_id,filename=name,content_type=content_type,data=content))
        image_url=f"/media/{media_id}"
        if kind in ["logo","hero"]: set_setting(db,"hero_image" if kind=="hero" else "logo",image_url)
        db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()
    return {"ok":True,"url":image_url,"width":w,"height":h}

@app.post("/api/checkout")
async def checkout(request:Request):
    if not request.session.get("user_id"):
        raise HTTPException(401,"Please login with your mobile number first.")
    d=await request.json()
    required=["customer_name","phone","address","pincode","payment_method","items"]
    if any(not d.get(k) for k in required): raise HTTPException(400,"Please complete all required checkout fields.")
    if d["payment_method"] not in ["cod","online"]: raise HTTPException(400,"Invalid payment method")
    if len(d["customer_name"])>160 or len(d["address"])>1000 or not re.fullmatch(r"[1-9][0-9]{5}", str(d["pincode"])) or not re.fullmatch(r"[6-9][0-9]{9}", re.sub(r"\D", "", str(d["phone"]))[-10:]):
        raise HTTPException(400,"Please enter valid customer, mobile, address and PIN code details.")
    if not isinstance(d["items"], list) or len(d["items"])>50: raise HTTPException(400,"Invalid cart items")
    db=request_db_session(); items=[]; subtotal=0; mrp_subtotal=0; qty=0
    for item in d["items"]:
        p=db.get(Product,int(item["product_id"]))
        q=int(item.get("quantity",0))
        if not p or not p.active or q<1: continue
        variant_id=item.get("variant_id")
        try: variant=db.get(ProductVariant,int(variant_id)) if variant_id else None
        except (TypeError, ValueError): db.close(); raise HTTPException(400,"Invalid product size.")
        if variant and variant.product_id != p.id: db.close(); raise HTTPException(400,"Invalid product size.")
        if variant:
            if q>variant.stock: db.close(); raise HTTPException(400,f"Only {variant.stock} units available.")
            unit=variant.sale_price if variant.sale_price is not None else variant.price
            mrp_unit=variant.price
            if not variant.active: db.close(); raise HTTPException(400,"Selected size is unavailable.")
            variant.stock -= q
            variant_label=variant.label
        else:
            if q>p.stock: db.close(); raise HTTPException(400,f"Only {p.stock} units available for {p.name}")
            unit=p.sale_price if p.sale_price is not None else p.price
            mrp_unit=p.price
            p.stock-=q
            variant_label=""
        subtotal+=unit*q; mrp_subtotal+=mrp_unit*q; qty+=q
        items.append({"product_id":p.id,"variant_id":variant.id if variant else None,"variant":variant_label,"name":p.name,"quantity":q,"unit_price":unit})
    if not items: db.close(); raise HTTPException(400,"Your cart is empty")
    tier_discount,label=calculate_discount(db,qty,subtotal)
    discounted_total=round(subtotal-tier_discount,2)
    discount=round(max(0,mrp_subtotal-discounted_total),2)
    shipping_charge=50.0 if d["payment_method"] == "cod" else 0.0
    total=round(discounted_total+shipping_charge,2)
    order=Order(order_number="UA-"+datetime.now().strftime("%y%m%d")+"-"+uuid.uuid4().hex[:6].upper(),
                customer_name=d["customer_name"],phone=d["phone"],email=d.get("email",""),
                address=d["address"],pincode=d["pincode"],payment_method=d["payment_method"],
                payment_status="pending",order_status="new",subtotal=mrp_subtotal,discount=discount,total=total,shipping_charge=shipping_charge,
                items_json=json.dumps(items),user_id=request.session.get("user_id"))
    if d["payment_method"]=="online":
        key=os.getenv("RAZORPAY_KEY_ID"); secret=os.getenv("RAZORPAY_KEY_SECRET")
        if not key or not secret: db.close(); raise HTTPException(503,"Online payment is not configured yet. Please use COD or contact the store.")
        import razorpay
        client=razorpay.Client(auth=(key,secret))
        rz=client.order.create({"amount":int(round(total*100)),"currency":"INR","receipt":order.order_number})
        order.payment_status="awaiting_payment"
        order.razorpay_order_id=rz["id"]
        db.add(order); db.commit()
        oid=order.id; db.close()
        return {"order_id":oid,"order_number":order.order_number,"subtotal":mrp_subtotal,"discount":discount,"shipping_charge":shipping_charge,"total":total,"razorpay_order_id":rz["id"],"key":key}
    db.add(order)
    db.commit(); result={"ok":True,"order_number":order.order_number,"subtotal":mrp_subtotal,"total":total,"discount":discount,"discount_label":label,"shipping_charge":shipping_charge}
    db.close(); return result

@app.post("/api/payment/verify")
async def verify_payment(request:Request):
    d=await request.json()
    key=os.getenv("RAZORPAY_KEY_SECRET","")
    if not all(isinstance(d.get(k), str) and 1 <= len(d[k]) <= 128 for k in ["razorpay_order_id", "razorpay_payment_id", "razorpay_signature"]):
        raise HTTPException(400, "Invalid payment verification data")
    try: order_id=int(d.get("order_id"))
    except (TypeError, ValueError): raise HTTPException(400, "Invalid order reference")
    msg=f'{d.get("razorpay_order_id","")}|{d.get("razorpay_payment_id","")}'.encode()
    expected=hmac.new(key.encode(),msg,hashlib.sha256).hexdigest()
    if not key or not hmac.compare_digest(expected,d.get("razorpay_signature","")): raise HTTPException(400,"Payment verification failed")
    db=request_db_session(); order=db.query(Order).filter_by(id=order_id).first()
    if not order: db.close(); raise HTTPException(404,"Order not found")
    if order.user_id != request.session.get("user_id"):
        db.close(); raise HTTPException(403, "You cannot verify another customer's order.")
    if order.razorpay_order_id != d.get("razorpay_order_id"): db.close(); raise HTTPException(400,"Payment order mismatch")
    if order.payment_status == "paid": db.close(); return {"ok":True,"order_number":order.order_number}
    order.payment_status="paid"; order.order_status="confirmed"
    db.commit(); result={"ok":True,"order_number":order.order_number}; db.close(); return result

@app.get("/health")
def health():
    try:
        with engine.connect() as conn: conn.execute(text("SELECT 1"))
        return {"status":"ok", "database":"ok"}
    except SQLAlchemyError:
        logger.exception("Health check database failure")
        raise HTTPException(503, "Database unavailable")
