# BookNest — Online Bookstore & Order Management Platform

A full-stack **Online Bookstore** built with **Python, Django, Tailwind CSS, SQLite/PostgreSQL, and SSLCommerz Payment Gateway**.

## Key Features

### Customer Website
- **Homepage:** Responsive navbar, hero campaign banner, trending & featured books, latest releases, category & author highlights, special offers section, and footer.
- **Book Catalog & Discovery:** Search by title, author, publisher, or ISBN; filter by category, author, price range, and special offers; sort by newest, price low-to-high, price high-to-low, or title; pagination.
- **Book Detail Page:** Interactive front/back/sample cover image gallery, full metadata (publisher, edition, format, ISBN, year), regular & discount pricing, stock badge, quantity selector, **Add to Cart**, **Buy Now**, **Wishlist**, **Reader Reviews & Ratings**, and **Related Books**.
- **Authentication & Account Management:** Registration, Login, Logout, Forgot Password (reset flow), Change Password, Profile & Avatar management, and multiple saved Shipping Addresses.
- **Shopping Cart & Coupons:** One active cart per user, duplicate book quantity incrementing, strict stock validation against `book.stock`, subtotal/grand total calculation, and promo codes (`BOOKNEST10`, `WELCOME50`).
- **Checkout & Order Lifecycle:** Saved-address quick fill, dynamic Inside Dhaka (৳60) vs. Outside Dhaka (৳120) delivery charge (free on ৳1,500+), Cash on Delivery (COD), SSLCommerz Sandbox online payment, order history, order status tracking, cancellation for `Pending` orders (with automatic stock restoration), and printable PDF Invoice.
- **SSLCommerz Integration (Server-Side Validated):** Payment initiation, Success/Fail/Cancel/IPN callbacks, transaction ID storage, and strict server-side transaction validation against SSLCommerz's Validation API (`tran_id`, `val_id`, `amount`, `currency`, `status`) before ever marking an order as `Paid`. Includes a DEBUG-only local Sandbox Simulator when credentials are not yet configured.

### Admin Dashboard (`/dashboard/`)
- **Overview Analytics:** Total Sales, Total Orders, Total Books, Total Customers, Order Status summary, Low-Stock Alerts (`stock <= 5`), and Recent Orders.
- **Category & Author Management:** Full Add, Edit, Delete, and View CRUD.
- **Book Management:** Full CRUD with cover image upload, multi-image gallery uploads, regular & discount pricing, stock tracking, and homepage flags.
- **Order Management:** Filter/search all orders, inspect payment & SSLCommerz transaction records, update Order Status (`Pending`, `Confirmed`, `Processing`, `Shipped`, `Delivered`, `Cancelled`) & Payment Status, and manage customer delivery details.
- **Coupon Management:** Create and delete promo codes.

---

## Modular Django App Structure

| App | Responsibility |
| --- | --- |
| `accounts` | User registration, login/logout, password change/reset, `Profile`, `Address` |
| `books` | `Category`, `Author`, `Book`, `BookImage`, `Review`, `Wishlist`, catalog search/filter/sort |
| `cart` | `Cart`, `CartItem`, stock validation, Buy Now, coupon application |
| `orders` | `Coupon`, `Order`, `OrderItem`, checkout, order lifecycle, printable invoice |
| `payments` | `Payment`, SSLCommerz Sandbox initiation, callbacks, IPN & server-side validation |
| `dashboard` | Staff-only analytics, low-stock alerts, Category/Author/Book/Order/Coupon CRUD |

---

## Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    User ||--|| Profile : has
    User ||--o{ Address : saves
    User ||--o{ Cart : owns
    User ||--o{ Order : places
    User ||--o{ Review : writes
    User ||--o{ Wishlist : saves

    Category ||--o{ Book : categorizes
    Author ||--o{ Book : writes
    Author }o--o{ Book : co_authors
    Book ||--o{ BookImage : has_gallery
    Book ||--o{ Review : receives
    Book ||--o{ Wishlist : wishlisted_in
    Book ||--o{ CartItem : added_to
    Book ||--o{ OrderItem : ordered_in

    Cart ||--o{ CartItem : contains
    Coupon ||--o{ Order : discounts
    Order ||--o{ OrderItem : contains
    Order ||--o{ Payment : paid_via
```

---

## Installation & Setup Instructions

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/sahariaoex2022/shopping-cart.git
cd shopping-cart
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your keys (never commit `.env` to Git):
```bash
cp .env.example .env
```
To test with the **live SSLCommerz Sandbox**, register a free sandbox store at [https://developer.sslcommerz.com/registration/](https://developer.sslcommerz.com/registration/) and set:
```env
SSLCOMMERZ_STORE_ID=your_sandbox_store_id
SSLCOMMERZ_STORE_PASSWD=your_sandbox_store_password
SSLCOMMERZ_IS_SANDBOX=True
```
*(If left blank while `DEBUG=True`, BookNest automatically offers a local SSLCommerz Sandbox Simulator so you can demonstrate Success with server-side validation, Failure, and Cancel flows immediately.)*

### 3. Migrate, Seed Sample Books & Start Server
```bash
python manage.py migrate
python manage.py seed_books
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser.

---

## Demo Credentials

| Role | Username | Password | Access |
| --- | --- | --- | --- |
| **Admin / Staff** | `admin` | `admin123` | Storefront + `/dashboard/` + `/admin/` |
| **Customer** | `reader` | `reader123` | Storefront, Cart, Wishlist, Checkout, My Orders |

### Demo Promo Codes
- `BOOKNEST10` — 10% off on orders of ৳300+
- `WELCOME50` — ৳50 off on orders of ৳200+

---

## Running Automated Tests
```bash
python manage.py test -v 2
```

## Deploying to Render (Free)
- **Build Command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate && python manage.py seed_books`
- **Start Command:** `gunicorn bookstore.wsgi:application --bind 0.0.0.0:$PORT`
- **Environment Variables:** `SECRET_KEY`, `DEBUG=False`, `SSLCOMMERZ_STORE_ID`, `SSLCOMMERZ_STORE_PASSWD`, `SSLCOMMERZ_IS_SANDBOX=True`
