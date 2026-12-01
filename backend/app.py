import os
from datetime import date, timedelta
from functools import wraps

from flask import Flask, render_template, redirect, url_for, request, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector


# =========================================================
# APP CONFIG
# =========================================================

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-dev-key-change-this")
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", "Omdongare@2121"),
    "database": os.getenv("DB_NAME", "daily_basket"),
    "auth_plugin": "mysql_native_password",
}

# =========================================================
# DATABASE HELPERS
# =========================================================

def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)


def fetch_one(query, params=()):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(query, params)
        return cursor.fetchone()
    finally:
        cursor.close()
        db.close()


def fetch_all(query, params=()):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        db.close()


def execute_query(query, params=(), commit=True):
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(query, params)
        if commit:
            db.commit()
        return cursor.lastrowid
    finally:
        cursor.close()
        db.close()


# =========================================================
# AUTH HELPERS
# =========================================================

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def customer_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "CUSTOMER":
            return redirect(url_for("admin_dashboard"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "ADMIN":
            return redirect(url_for("customer_dashboard"))
        return view(*args, **kwargs)
    return wrapped


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():
    user_id = session.get("user_id")

    products = fetch_all("""
        SELECT
            p.product_id,
            p.product_name,
            p.brand,
            p.description,
            p.unit,
            p.price,
            p.discount_percent,
            p.min_order_qty,
            p.status,
            c.category_name
        FROM products p
        LEFT JOIN categories c
            ON p.category_id = c.category_id
        WHERE p.status = 'ACTIVE'
        ORDER BY p.product_name
    """)

    recommendations = []
    recurring = []
    wishlist_count = 0

    monthly_budget = 0
    monthly_spent = 0
    remaining_budget = 0
    budget_percentage = 0

    if user_id:
        recommendations = fetch_all("""
            SELECT
                p.product_id,
                p.product_name,
                p.brand,
                p.price,
                p.discount_percent,
                p.unit
            FROM products p
            WHERE p.status = 'ACTIVE'
            ORDER BY p.product_name
            LIMIT 6
        """)

        recurring = fetch_all("""
            SELECT
                rp.recurring_id,
                rp.product_id,
                p.product_name,
                p.brand,
                p.price,
                rp.quantity,
                rp.frequency,
                rp.next_purchase_date,
                rp.status
            FROM recurring_purchases rp
            JOIN products p
                ON rp.product_id = p.product_id
            WHERE rp.user_id = %s
              AND rp.status = 'ACTIVE'
            ORDER BY rp.next_purchase_date
            LIMIT 6
        """, (user_id,))

        wishlist_row = fetch_one("""
            SELECT COUNT(*) AS total
            FROM wishlist
            WHERE user_id = %s
        """, (user_id,))

        wishlist_count = wishlist_row["total"] if wishlist_row else 0

        budget_row = fetch_one("""
            SELECT budget_amount
            FROM budgets
            WHERE user_id = %s
              AND YEAR(month_year) = YEAR(CURDATE())
              AND MONTH(month_year) = MONTH(CURDATE())
            ORDER BY budget_id DESC
            LIMIT 1
        """, (user_id,))

        monthly_budget = float(
            budget_row["budget_amount"]
        ) if budget_row else 0

        spent_row = fetch_one("""
            SELECT COALESCE(SUM(total_amount), 0) AS monthly_spent
            FROM orders
            WHERE user_id = %s
              AND status <> 'CANCELLED'
              AND YEAR(order_date) = YEAR(CURDATE())
              AND MONTH(order_date) = MONTH(CURDATE())
        """, (user_id,))

        monthly_spent = float(
            spent_row["monthly_spent"]
        ) if spent_row else 0

        remaining_budget = monthly_budget - monthly_spent

        if monthly_budget > 0:
            budget_percentage = (
                monthly_spent / monthly_budget
            ) * 100

    return render_template(
        "index.html",
        products=products,
        recommendations=recommendations,
        recurring=recurring,
        wishlist_count=wishlist_count,
        budget=monthly_budget,
        monthly_spending=monthly_spent,
        monthly_budget=monthly_budget,
        monthly_spent=monthly_spent,
        remaining_budget=remaining_budget,
        budget_percentage=budget_percentage
    )


# =========================================================
# PRODUCTS PAGE
# =========================================================

@app.route("/products")
@customer_required
def products_page():
    products = fetch_all("""
        SELECT
            p.product_id,
            p.product_name,
            p.brand,
            p.description,
            p.unit,
            p.price,
            p.discount_percent,
            p.min_order_qty,
            p.status,
            c.category_name
        FROM products p
        LEFT JOIN categories c
            ON p.category_id = c.category_id
        WHERE p.status = 'ACTIVE'
        ORDER BY p.product_name
    """)

    return render_template("products.html", products=products)


# =========================================================
# AUTHENTICATION
# =========================================================

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not full_name or not email or not password:
            flash("Please fill all required fields.", "error")
            return redirect(url_for("register"))

        existing = fetch_one("""
            SELECT user_id FROM users WHERE email = %s
        """, (email,))

        if existing:
            flash("Email already registered.", "error")
            return redirect(url_for("register"))

        password_hash = generate_password_hash(password)

        try:
            execute_query("""
                INSERT INTO users
                    (full_name, email, phone, password, role, status)
                VALUES
                    (%s, %s, %s, %s, 'CUSTOMER', 'ACTIVE')
            """, (full_name, email, phone, password_hash))

            flash("Registration successful. Please login.", "success")
            return redirect(url_for("login"))
        except mysql.connector.Error as e:
            flash(f"Registration error: {e}", "error")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = fetch_one("""
            SELECT
                user_id, full_name, email, phone,
                password, role, status
            FROM users
            WHERE email = %s
            LIMIT 1
        """, (email,))

        if not user:
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        if user["status"] != "ACTIVE":
            flash("Your account is inactive.", "error")
            return redirect(url_for("login"))

        stored_password = user["password"]
        valid = False

        try:
            valid = check_password_hash(stored_password, password)
        except (ValueError, TypeError):
            valid = False

        if not valid and stored_password == password:
            valid = True
            execute_query("""
                UPDATE users
                SET password = %s
                WHERE user_id = %s
            """, (generate_password_hash(password), user["user_id"]))

        if not valid:
            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        session.clear()
        session["user_id"] = user["user_id"]
        session["full_name"] = user["full_name"]
        session["role"] = user["role"]

        if user["role"] == "ADMIN":
            return redirect(url_for("admin_dashboard"))
        elif user["role"] == "DELIVERY_BOY":
            return redirect(url_for("delivery_dashboard"))

        return redirect(url_for("customer_dashboard"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# =========================================================
# CUSTOMER DASHBOARD
# =========================================================

@app.route("/customer/dashboard")
@customer_required
def customer_dashboard():
    user_id = session["user_id"]

    row = fetch_one("""
        SELECT COUNT(*) AS total_orders
        FROM orders WHERE user_id = %s
    """, (user_id,))
    total_orders = row["total_orders"] if row else 0

    row = fetch_one("""
        SELECT COALESCE(SUM(total_amount), 0) AS total_spent
        FROM orders
        WHERE user_id = %s AND order_status <> 'CANCELLED'
    """, (user_id,))
    total_spent = row["total_spent"] if row else 0

    row = fetch_one("""
        SELECT COALESCE(SUM(ci.quantity), 0) AS cart_items
        FROM cart c
        JOIN cart_items ci ON c.cart_id = ci.cart_id
        WHERE c.user_id = %s
    """, (user_id,))
    cart_items = row["cart_items"] if row else 0

    row = fetch_one("""
        SELECT COUNT(*) AS wishlist_count
        FROM wishlist WHERE user_id = %s
    """, (user_id,))
    wishlist_count = row["wishlist_count"] if row else 0

    row = fetch_one("""
        SELECT budget_amount
        FROM budgets
        WHERE user_id = %s
        ORDER BY month_year DESC
        LIMIT 1
    """, (user_id,))
    budget = row["budget_amount"] if row else 0

    row = fetch_one("""
        SELECT COALESCE(SUM(total_amount), 0) AS monthly_spending
        FROM orders
        WHERE user_id = %s
          AND order_status <> 'CANCELLED'
          AND MONTH(order_date) = MONTH(CURDATE())
          AND YEAR(order_date) = YEAR(CURDATE())
    """, (user_id,))
    monthly_spending = row["monthly_spending"] if row else 0

    row = fetch_one("""
        SELECT COALESCE(AVG(total_amount), 0) AS average_order_value
        FROM orders
        WHERE user_id = %s
          AND order_status <> 'CANCELLED'
    """, (user_id,))
    average_order_value = row["average_order_value"] if row else 0

    top_products = fetch_all("""
        SELECT
            p.product_name,
            SUM(oi.quantity) AS total_quantity,
            SUM(oi.item_total) AS total_spent
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE o.user_id = %s
          AND o.order_status <> 'CANCELLED'
        GROUP BY p.product_id, p.product_name
        ORDER BY total_quantity DESC
        LIMIT 5
    """, (user_id,))

    monthly_history = fetch_all("""
        SELECT
            DATE_FORMAT(order_date, '%Y-%m') AS month,
            COUNT(*) AS order_count,
            COALESCE(SUM(total_amount), 0) AS spending
        FROM orders
        WHERE user_id = %s
          AND order_status <> 'CANCELLED'
        GROUP BY DATE_FORMAT(order_date, '%Y-%m')
        ORDER BY month DESC
        LIMIT 6
    """, (user_id,))

    recent_orders = fetch_all("""
        SELECT order_id, total_amount, order_status, order_date
        FROM orders
        WHERE user_id = %s
        ORDER BY order_id DESC
        LIMIT 5
    """, (user_id,))

    return render_template(
        "customer_dashboard.html",
        total_orders=total_orders,
        total_spent=total_spent,
        cart_items=cart_items,
        wishlist_count=wishlist_count,
        budget=budget,
        monthly_spending=monthly_spending,
        average_order_value=average_order_value,
        top_products=top_products,
        monthly_history=monthly_history,
        recent_orders=recent_orders
    )

# =========================================================
# FLUTTER APP - LOGIN API
# =========================================================

@app.route("/api/mobile/login", methods=["POST"])
def mobile_login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({
            "success": False,
            "message": "Email and password are required"
        }), 400

    user = fetch_one("""
        SELECT user_id, full_name, email, phone, password, role, status
        FROM users
        WHERE email = %s
        LIMIT 1
    """, (email,))

    if not user:
        return jsonify({
            "success": False,
            "message": "Invalid email or password"
        }), 401

    if user["status"] != "ACTIVE":
        return jsonify({
            "success": False,
            "message": "Your account is not active"
        }), 403

    stored_password = user["password"]

    # Support hashed passwords and existing legacy plaintext passwords
    if not check_password_hash(stored_password, password):
        if stored_password != password:
            return jsonify({
                "success": False,
                "message": "Invalid email or password"
            }), 401

        # Upgrade a legacy plaintext password to a hash
        execute_query("""
            UPDATE users
            SET password = %s
            WHERE user_id = %s
        """, (generate_password_hash(password), user["user_id"]))

    return jsonify({
        "success": True,
        "message": "Login successful",
        "user": {
            "user_id": user["user_id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "phone": user["phone"],
            "role": user["role"]
        }
    }), 200


# =========================================================
# MOBILE APP - PRODUCTS API
# =========================================================

@app.route("/api/products")
def api_products():
    products = fetch_all("""
        SELECT
            p.product_id, p.product_name, p.brand, p.description,
            p.unit, p.price, p.discount_percent, p.min_order_qty,
            p.status, c.category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.category_id
        WHERE p.status = 'ACTIVE'
        ORDER BY p.product_name
    """)
    return products


# =========================================================
# MOBILE FEATURES: WISHLIST, CATEGORIES AND NOTIFICATIONS
# =========================================================

@app.route("/api/mobile/categories", methods=["GET"])
def mobile_categories():
    rows = fetch_all("""
        SELECT DISTINCT c.category_name
        FROM categories c
        JOIN products p ON p.category_id = c.category_id
        WHERE p.status = 'ACTIVE' AND c.category_name IS NOT NULL
        ORDER BY c.category_name
    """)
    return jsonify({"success": True, "categories": [r["category_name"] for r in rows]})


@app.route("/api/mobile/wishlist/<int:user_id>", methods=["GET"])
def mobile_wishlist(user_id):
    items = fetch_all("""
        SELECT w.wishlist_id, p.product_id, p.product_name, p.brand,
               p.unit, p.price, p.discount_percent, c.category_name,
               ROUND(p.price - (p.price * COALESCE(p.discount_percent, 0) / 100), 2)
                   AS discounted_price
        FROM wishlist w
        JOIN products p ON p.product_id = w.product_id
        LEFT JOIN categories c ON c.category_id = p.category_id
        WHERE w.user_id = %s AND p.status = 'ACTIVE'
        ORDER BY w.wishlist_id DESC
    """, (user_id,))
    return jsonify({"success": True, "items": items})


@app.route("/api/mobile/wishlist", methods=["POST"])
def mobile_wishlist_add():
    data = request.get_json(silent=True) or {}
    try:
        user_id = int(data.get("user_id", 1))
        product_id = int(data.get("product_id"))
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "Valid user_id and product_id are required."}), 400

    product = fetch_one("SELECT product_id FROM products WHERE product_id=%s AND status='ACTIVE'", (product_id,))
    if not product:
        return jsonify({"success": False, "message": "Product not found."}), 404
    existing = fetch_one("SELECT wishlist_id FROM wishlist WHERE user_id=%s AND product_id=%s", (user_id, product_id))
    if existing:
        return jsonify({"success": True, "message": "Already in wishlist."})
    execute_query("INSERT INTO wishlist (user_id, product_id) VALUES (%s, %s)", (user_id, product_id))
    return jsonify({"success": True, "message": "Added to wishlist."}), 201


@app.route("/api/mobile/wishlist/<int:user_id>/<int:product_id>", methods=["DELETE"])
def mobile_wishlist_remove(user_id, product_id):
    execute_query("DELETE FROM wishlist WHERE user_id=%s AND product_id=%s", (user_id, product_id))
    return jsonify({"success": True, "message": "Removed from wishlist."})


@app.route("/api/mobile/notifications/<int:user_id>", methods=["GET"])
def mobile_notifications(user_id):
    # Notifications are derived from real orders/delivery records, so no extra
    # database table or migration is required.
    rows = fetch_all("""
        SELECT o.order_id, o.order_status, o.payment_status, o.order_date,
               d.delivery_status, d.tracking_number, d.expected_delivery_date
        FROM orders o
        LEFT JOIN deliveries d ON d.order_id = o.order_id
        WHERE o.user_id = %s
        ORDER BY o.order_id DESC
        LIMIT 50
    """, (user_id,))
    notifications = []
    for row in rows:
        oid = row.get("order_id")
        order_status = str(row.get("order_status") or "PLACED").replace("_", " ").title()
        delivery_status = str(row.get("delivery_status") or "NOT ASSIGNED").replace("_", " ").title()
        notifications.append({
            "id": f"order-{oid}",
            "title": f"Order #{oid} update",
            "message": f"Order: {order_status}. Delivery: {delivery_status}.",
            "order_id": oid,
            "tracking_number": row.get("tracking_number"),
            "expected_delivery_date": str(row.get("expected_delivery_date")) if row.get("expected_delivery_date") else None,
            "created_at": str(row.get("order_date")) if row.get("order_date") else None,
            "is_read": False,
        })
    return jsonify({"success": True, "notifications": notifications})


# =========================================================
# SMART GROCERY SUGGESTIONS
# =========================================================

@app.route("/smart-suggestions")
@customer_required
def smart_suggestions():
    user_id = session["user_id"]

    suggestions = fetch_all("""
        SELECT
            p.product_id, p.product_name, p.brand, p.unit, p.price,
            COUNT(DISTINCT o.order_id) AS purchase_count,
            SUM(oi.quantity) AS total_quantity
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE o.user_id = %s
          AND o.order_status <> 'CANCELLED'
        GROUP BY p.product_id, p.product_name, p.brand, p.unit, p.price
        HAVING COUNT(DISTINCT o.order_id) >= 2
        ORDER BY purchase_count DESC, total_quantity DESC
        LIMIT 10
    """, (user_id,))

    return render_template("smart_suggestions.html", suggestions=suggestions)


# =========================================================
# CART
# =========================================================

def get_or_create_cart(user_id, cursor):
    cursor.execute("""
        SELECT cart_id FROM cart
        WHERE user_id = %s LIMIT 1
    """, (user_id,))
    cart = cursor.fetchone()

    if cart:
        return cart["cart_id"]

    cursor.execute("""
        INSERT INTO cart (user_id) VALUES (%s)
    """, (user_id,))
    return cursor.lastrowid


def get_cart_items_for_user(user_id, cursor):
    print("CHECKOUT/CART USER ID =", user_id)

    cursor.execute("""
        SELECT
            ci.cart_item_id,
            ci.product_id,
            ci.quantity,
            p.product_name,
            p.price,
            p.discount_percent,
            ROUND(
                p.price - (p.price * p.discount_percent / 100), 2
            ) AS unit_price,
            ROUND(
                ci.quantity *
                (p.price - (p.price * p.discount_percent / 100)), 2
            ) AS item_total
        FROM cart c
        JOIN cart_items ci ON c.cart_id = ci.cart_id
        JOIN products p ON ci.product_id = p.product_id
        WHERE c.user_id = %s
    """, (user_id,))

    items = cursor.fetchall()
    print("CART ITEMS FOUND =", items)
    return items


@app.route("/add-to-cart/<int:product_id>", methods=["POST", "GET"])
@customer_required
def add_to_cart(product_id):
    user_id = session["user_id"]
    quantity = int(request.form.get("quantity", 1))

    if quantity < 1:
        quantity = 1

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT product_id, min_order_qty, status
            FROM products WHERE product_id = %s
        """, (product_id,))
        product = cursor.fetchone()

        if not product or product["status"] != "ACTIVE":
            flash("Product is unavailable.", "error")
            return redirect(request.referrer or url_for("home"))

        quantity = max(quantity, int(product["min_order_qty"] or 1))
        cart_id = get_or_create_cart(user_id, cursor)

        cursor.execute("""
            SELECT cart_item_id, quantity
            FROM cart_items
            WHERE cart_id = %s AND product_id = %s
        """, (cart_id, product_id))
        item = cursor.fetchone()

        if item:
            cursor.execute("""
                UPDATE cart_items
                SET quantity = quantity + %s
                WHERE cart_item_id = %s
            """, (quantity, item["cart_item_id"]))
        else:
            cursor.execute("""
                INSERT INTO cart_items (cart_id, product_id, quantity)
                VALUES (%s, %s, %s)
            """, (cart_id, product_id, quantity))

        db.commit()
        flash("Product added to cart.", "success")
        return redirect(request.referrer or url_for("cart"))

    except mysql.connector.Error as e:
        db.rollback()
        flash(f"Cart error: {e}", "error")
        return redirect(request.referrer or url_for("home"))
    finally:
        cursor.close()
        db.close()


@app.route("/api/cart/add", methods=["POST"])
def api_cart_add():
    data = request.get_json() or {}
    user_id = data.get("user_id")
    product_id = data.get("product_id")
    quantity = data.get("quantity", 1)

    if not user_id or not product_id:
        return {"success": False, "message": "user_id and product_id are required"}, 400

    try:
        user_id = int(user_id)
        product_id = int(product_id)
        quantity = max(int(quantity), 1)

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT product_id, min_order_qty, status
                FROM products WHERE product_id = %s
            """, (product_id,))
            product = cursor.fetchone()

            if not product or product["status"] != "ACTIVE":
                return {"success": False, "message": "Product is unavailable"}, 404

            quantity = max(quantity, int(product["min_order_qty"] or 1))
            cart_id = get_or_create_cart(user_id, cursor)

            cursor.execute("""
                SELECT cart_item_id, quantity
                FROM cart_items
                WHERE cart_id = %s AND product_id = %s
            """, (cart_id, product_id))
            item = cursor.fetchone()

            if item:
                cursor.execute("""
                    UPDATE cart_items
                    SET quantity = %s
                    WHERE cart_item_id = %s
                """, (int(item["quantity"]) + quantity, item["cart_item_id"]))
            else:
                cursor.execute("""
                    INSERT INTO cart_items (cart_id, product_id, quantity)
                    VALUES (%s, %s, %s)
                """, (cart_id, product_id, quantity))

            db.commit()

            return {
                "success": True,
                "message": "Product added to cart",
                "product_id": product_id
            }
        finally:
            cursor.close()
            db.close()

    except Exception as e:
        print("MOBILE CART ERROR:", e)
        return {"success": False, "message": "Unable to add product to cart"}, 500


@app.route("/api/cart/<int:user_id>")
def api_cart(user_id):
    try:
        items = fetch_all("""
            SELECT
                ci.cart_item_id, ci.quantity, p.product_id,
                p.product_name, p.brand, p.unit, p.price,
                p.discount_percent,
                ROUND(p.price - (p.price * p.discount_percent / 100), 2)
                    AS discounted_price,
                ROUND(
                    ci.quantity *
                    (p.price - (p.price * p.discount_percent / 100)), 2
                ) AS item_total
            FROM cart c
            JOIN cart_items ci ON c.cart_id = ci.cart_id
            JOIN products p ON ci.product_id = p.product_id
            WHERE c.user_id = %s
            ORDER BY ci.cart_item_id DESC
        """, (user_id,))

        subtotal = sum(float(item["item_total"] or 0) for item in items)
        delivery_charge = 0 if subtotal >= 500 or subtotal == 0 else 40
        total = subtotal + delivery_charge

        return {
            "success": True,
            "items": items,
            "subtotal": round(subtotal, 2),
            "delivery_charge": delivery_charge,
            "total": round(total, 2)
        }

    except Exception as e:
        print("MOBILE CART FETCH ERROR:", e)
        return {"success": False, "message": "Unable to load cart"}, 500


@app.route("/api/cart/increase/<int:cart_item_id>", methods=["POST"])
def api_cart_increase(cart_item_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            UPDATE cart_items ci
            JOIN cart c ON ci.cart_id = c.cart_id
            SET ci.quantity = ci.quantity + 1
            WHERE ci.cart_item_id = %s AND c.user_id = 1
        """, (cart_item_id,))
        db.commit()
        cursor.close()
        db.close()
        return {"success": True, "message": "Quantity increased"}
    except Exception as e:
        print("CART INCREASE ERROR:", e)
        return {"success": False, "message": "Unable to increase quantity"}, 500


@app.route("/api/cart/decrease/<int:cart_item_id>", methods=["POST"])
def api_cart_decrease(cart_item_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT ci.quantity
            FROM cart_items ci
            JOIN cart c ON ci.cart_id = c.cart_id
            WHERE ci.cart_item_id = %s AND c.user_id = 1
        """, (cart_item_id,))
        item = cursor.fetchone()

        if not item:
            cursor.close()
            db.close()
            return {"success": False, "message": "Cart item not found"}, 404

        quantity = int(item["quantity"])

        if quantity <= 1:
            cursor.execute("""
                DELETE ci FROM cart_items ci
                JOIN cart c ON ci.cart_id = c.cart_id
                WHERE ci.cart_item_id = %s AND c.user_id = 1
            """, (cart_item_id,))
        else:
            cursor.execute("""
                UPDATE cart_items
                SET quantity = quantity - 1
                WHERE cart_item_id = %s
            """, (cart_item_id,))

        db.commit()
        cursor.close()
        db.close()
        return {"success": True, "message": "Quantity decreased"}

    except Exception as e:
        print("CART DECREASE ERROR:", e)
        return {"success": False, "message": "Unable to decrease quantity"}, 500


@app.route("/api/cart/remove/<int:cart_item_id>", methods=["DELETE"])
def api_cart_remove(cart_item_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        cursor.execute("""
            DELETE ci FROM cart_items ci
            JOIN cart c ON ci.cart_id = c.cart_id
            WHERE ci.cart_item_id = %s AND c.user_id = 1
        """, (cart_item_id,))
        db.commit()
        cursor.close()
        db.close()
        return {"success": True, "message": "Item removed from cart"}
    except Exception as e:
        print("CART REMOVE ERROR:", e)
        return {"success": False, "message": "Unable to remove item"}, 500


@app.route("/cart")
@customer_required
def cart():
    user_id = session["user_id"]

    items = fetch_all("""
        SELECT
            ci.cart_item_id, ci.quantity, p.product_id,
            p.product_name, p.brand, p.unit, p.price,
            p.discount_percent,
            ROUND(p.price - (p.price * p.discount_percent / 100), 2)
                AS discounted_price,
            ROUND(
                ci.quantity *
                (p.price - (p.price * p.discount_percent / 100)), 2
            ) AS item_total
        FROM cart c
        JOIN cart_items ci ON c.cart_id = ci.cart_id
        JOIN products p ON ci.product_id = p.product_id
        WHERE c.user_id = %s
        ORDER BY ci.cart_item_id DESC
    """, (user_id,))

    subtotal = sum(float(item["item_total"] or 0) for item in items)
    delivery_charge = 0 if subtotal >= 500 or subtotal == 0 else 40
    total = subtotal + delivery_charge

    return render_template(
        "cart.html",
        items=items,
        subtotal=subtotal,
        delivery_charge=delivery_charge,
        total=total
    )


def update_cart_quantity(cart_item_id, change):
    user_id = session["user_id"]

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT ci.quantity
            FROM cart_items ci
            JOIN cart c ON ci.cart_id = c.cart_id
            WHERE ci.cart_item_id = %s AND c.user_id = %s
        """, (cart_item_id, user_id))
        item = cursor.fetchone()

        if not item:
            return False

        new_quantity = int(item["quantity"]) + change

        if new_quantity <= 0:
            cursor.execute("""
                DELETE FROM cart_items WHERE cart_item_id = %s
            """, (cart_item_id,))
        else:
            cursor.execute("""
                UPDATE cart_items
                SET quantity = %s
                WHERE cart_item_id = %s
            """, (new_quantity, cart_item_id))

        db.commit()
        return True
    finally:
        cursor.close()
        db.close()


@app.route("/cart/increase/<int:cart_item_id>")
@customer_required
def increase_cart(cart_item_id):
    update_cart_quantity(cart_item_id, 1)
    return redirect(url_for("cart"))


@app.route("/cart/decrease/<int:cart_item_id>")
@customer_required
def decrease_cart(cart_item_id):
    update_cart_quantity(cart_item_id, -1)
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:cart_item_id>")
@customer_required
def remove_cart_item(cart_item_id):
    execute_query("""
        DELETE ci FROM cart_items ci
        JOIN cart c ON ci.cart_id = c.cart_id
        WHERE ci.cart_item_id = %s AND c.user_id = %s
    """, (cart_item_id, session["user_id"]))
    return redirect(url_for("cart"))


# =========================================================
# WISHLIST
# =========================================================

@app.route("/wishlist")
@customer_required
def wishlist():
    user_id = session["user_id"]

    items = fetch_all("""
        SELECT
            w.wishlist_id, p.product_id, p.product_name, p.brand,
            p.unit, p.price, p.discount_percent,
            ROUND(p.price - (p.price * p.discount_percent / 100), 2)
                AS discounted_price
        FROM wishlist w
        JOIN products p ON w.product_id = p.product_id
        WHERE w.user_id = %s
        ORDER BY w.wishlist_id DESC
    """, (user_id,))

    return render_template("wishlist.html", items=items)


@app.route("/wishlist/add/<int:product_id>")
@customer_required
def add_wishlist(product_id):
    user_id = session["user_id"]

    existing = fetch_one("""
        SELECT wishlist_id FROM wishlist
        WHERE user_id = %s AND product_id = %s
    """, (user_id, product_id))

    if not existing:
        execute_query("""
            INSERT INTO wishlist (user_id, product_id)
            VALUES (%s, %s)
        """, (user_id, product_id))

    return redirect(url_for("wishlist"))


@app.route("/wishlist/remove/<int:wishlist_id>")
@customer_required
def remove_wishlist(wishlist_id):
    execute_query("""
        DELETE FROM wishlist
        WHERE wishlist_id = %s AND user_id = %s
    """, (wishlist_id, session["user_id"]))
    return redirect(url_for("wishlist"))


# =========================================================
# LOCATION APIs
# =========================================================

@app.route("/api/districts/<int:state_id>")
@customer_required
def get_districts(state_id):
    districts = fetch_all("""
        SELECT district_id, district_name
        FROM districts WHERE state_id = %s
        ORDER BY district_name
    """, (state_id,))
    return jsonify(districts)


@app.route("/api/talukas/<int:district_id>")
@customer_required
def get_talukas(district_id):
    talukas = fetch_all("""
        SELECT taluka_id, taluka_name
        FROM talukas WHERE district_id = %s
        ORDER BY taluka_name
    """, (district_id,))
    return jsonify(talukas)


@app.route("/api/villages/<int:taluka_id>")
@customer_required
def get_villages(taluka_id):
    villages = fetch_all("""
        SELECT village_id, village_name, pincode
        FROM villages WHERE taluka_id = %s
        ORDER BY village_name
    """, (taluka_id,))
    return jsonify(villages)


# =========================================================
# ADDRESS
# =========================================================

@app.route("/address", methods=["GET", "POST"])
@customer_required
def address():
    user_id = session["user_id"]

    if request.method == "POST":
        address_line = request.form.get("address_line", "").strip()
        address_type = request.form.get("address_type", "HOME").strip()
        state_id = request.form.get("state_id", type=int)
        district_id = request.form.get("district_id", type=int)
        taluka_id = request.form.get("taluka_id", type=int)
        village_id = request.form.get("village_id", type=int)
        pincode = request.form.get("pincode", "").strip()

        if not address_line or not state_id or not district_id or not taluka_id or not village_id or not pincode:
            flash("Please select complete address details.", "error")
            return redirect(url_for("address"))

        location = fetch_one("""
            SELECT s.state_name, d.district_name, t.taluka_name, v.village_name
            FROM states s
            JOIN districts d ON d.state_id = s.state_id
            JOIN talukas t ON t.district_id = d.district_id
            JOIN villages v ON v.taluka_id = t.taluka_id
            WHERE s.state_id = %s
              AND d.district_id = %s
              AND t.taluka_id = %s
              AND v.village_id = %s
        """, (state_id, district_id, taluka_id, village_id))

        if not location:
            flash("Invalid address selection.", "error")
            return redirect(url_for("address"))

        execute_query("""
            INSERT INTO addresses
                (user_id, address_line, city, state, pincode,
                 address_type, is_default)
            VALUES
                (%s, %s, %s, %s, %s, %s, 0)
        """, (
            user_id, address_line, location["village_name"],
            location["state_name"], pincode, address_type
        ))

        flash("Address added successfully.", "success")
        return redirect(url_for("checkout"))

    addresses = fetch_all("""
        SELECT * FROM addresses
        WHERE user_id = %s
        ORDER BY is_default DESC, address_id DESC
    """, (user_id,))

    states = fetch_all("""
        SELECT state_id, state_name FROM states
        ORDER BY state_name
    """)

    return render_template("address.html", addresses=addresses, states=states)


# =========================================================
# CHECKOUT
# =========================================================

@app.route("/api/mobile/checkout/<int:user_id>", methods=["GET"])
def mobile_checkout(user_id):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        items = get_cart_items_for_user(user_id, cursor)

        cursor.execute("""
            SELECT address_id, address_line, city, state, pincode,
                   address_type, is_default
            FROM addresses
            WHERE user_id = %s
            ORDER BY is_default DESC, address_id DESC
        """, (user_id,))
        addresses = cursor.fetchall()

        ensure_today_delivery_slots(cursor)

        cursor.execute("""
            SELECT slot_id, slot_date, start_time, end_time
            FROM delivery_slots
            WHERE status = 'AVAILABLE'
              AND slot_date = CURDATE()
              AND booked_count < capacity
              AND (
                  (start_time = '06:00:00' AND end_time = '08:00:00')
                  OR (start_time = '08:00:00' AND end_time = '10:00:00')
                  OR (start_time = '10:00:00' AND end_time = '12:00:00')
                  OR (start_time = '18:00:00' AND end_time = '20:00:00')
              )
            ORDER BY slot_date, start_time
        """)
        delivery_slots = cursor.fetchall()

        for slot in delivery_slots:
            if slot["slot_date"] is not None:
                slot["slot_date"] = slot["slot_date"].isoformat()
            if slot["start_time"] is not None:
                slot["start_time"] = str(slot["start_time"])
            if slot["end_time"] is not None:
                slot["end_time"] = str(slot["end_time"])

        subtotal = sum(float(item["item_total"] or 0) for item in items)
        discount = 0
        delivery_charge = 0 if subtotal >= 500 or subtotal == 0 else 40
        total = subtotal - discount + delivery_charge

        return jsonify({
            "success": True,
            "items": items,
            "addresses": addresses,
            "delivery_slots": delivery_slots,
            "subtotal": round(subtotal, 2),
            "discount": round(discount, 2),
            "delivery_charge": round(delivery_charge, 2),
            "total": round(total, 2)
        })

    except Exception as e:
        print("MOBILE CHECKOUT ERROR =", str(e))
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@app.route("/api/mobile/place-order", methods=["POST"])
def mobile_place_order():
    data = request.get_json() or {}
    user_id = data.get("user_id", 1)
    address_id = data.get("address_id")
    slot_id = data.get("slot_id")

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        if not address_id:
            cursor.execute("""
                SELECT address_id FROM addresses
                WHERE user_id = %s
                ORDER BY is_default DESC, address_id DESC
                LIMIT 1
            """, (user_id,))
            address = cursor.fetchone()
            if address:
                address_id = address["address_id"]

        if not address_id:
            return jsonify({"success": False, "message": "Please select an address."}), 400

        items = get_cart_items_for_user(user_id, cursor)

        if not items:
            return jsonify({"success": False, "message": "Your cart is empty."}), 400

        subtotal = sum(float(item["item_total"] or 0) for item in items)
        discount = 0
        delivery_charge = 0 if subtotal >= 500 or subtotal == 0 else 40
        total = subtotal - discount + delivery_charge

        cursor.execute("""
            INSERT INTO orders
            (
                user_id, address_id, slot_id, subtotal, discount_amount,
                delivery_charge, total_amount, order_status,
                payment_status, status
            )
            VALUES
            (%s, %s, %s, %s, %s, %s, %s,
             'PLACED', 'PENDING', 'PLACED')
        """, (
            user_id, address_id, slot_id, subtotal,
            discount, delivery_charge, total
        ))
        order_id = cursor.lastrowid
        tracking_number = f"DB{order_id:06d}"
        expected_date = None
        if slot_id:
            cursor.execute("SELECT slot_date FROM delivery_slots WHERE slot_id=%s", (slot_id,))
            slot_row = cursor.fetchone()
            if slot_row:
                expected_date = slot_row.get("slot_date")

        cursor.execute("""
            SELECT order_id
            FROM deliveries
            WHERE order_id = %s
            LIMIT 1
        """, (order_id,))

        existing_delivery = cursor.fetchone()

        if not existing_delivery:
            cursor.execute("""
                INSERT INTO deliveries
                   (order_id, delivery_status, tracking_number, expected_delivery_date)
                VALUES (%s, 'NOT_ASSIGNED', %s, %s)
            """, (order_id, tracking_number, expected_date))

        for item in items:
            cursor.execute("""
                INSERT INTO order_items
                    (order_id, product_id, quantity, unit_price, item_total)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                order_id, item["product_id"], item["quantity"],
                item["unit_price"], item["item_total"]
            ))

        cursor.execute("""
            SELECT cart_id FROM cart
            WHERE user_id = %s LIMIT 1
        """, (user_id,))
        cart_row = cursor.fetchone()

        if cart_row:
            cursor.execute("""
                DELETE FROM cart_items WHERE cart_id = %s
            """, (cart_row["cart_id"],))

        db.commit()

        print("MOBILE ORDER CREATED =", order_id)

        return jsonify({
            "success": True,
            "message": "Order placed successfully",
            "order_id": order_id,
            "subtotal": round(subtotal, 2),
            "discount": round(discount, 2),
            "delivery_charge": round(delivery_charge, 2),
            "total": round(total, 2)
        })

    except Exception as e:
        db.rollback()
        print("MOBILE PLACE ORDER ERROR =", str(e))
        return jsonify({"success": False, "message": str(e)}), 500
    finally:
        cursor.close()
        db.close()


@app.route("/checkout")
@customer_required
def checkout():
    user_id = session["user_id"]
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        items = get_cart_items_for_user(user_id, cursor)

        cursor.execute("""
            SELECT * FROM addresses
            WHERE user_id = %s
            ORDER BY is_default DESC, address_id DESC
        """, (user_id,))
        addresses = cursor.fetchall()

        cursor.execute("""
    SELECT *
    FROM delivery_slots
    WHERE status = 'AVAILABLE'
      AND slot_date >= CURDATE()
      AND booked_count < capacity
      AND (
          (start_time = '06:00:00' AND end_time = '08:00:00')
          OR (start_time = '08:00:00' AND end_time = '10:00:00')
          OR (start_time = '10:00:00' AND end_time = '12:00:00')
          OR (start_time = '18:00:00' AND end_time = '20:00:00')
      )
    ORDER BY slot_date, start_time
""")
        delivery_slots = cursor.fetchall()

        subtotal = sum(float(i["item_total"] or 0) for i in items)
        discount = 0
        delivery_charge = 0 if subtotal >= 500 or subtotal == 0 else 40
        total = subtotal - discount + delivery_charge

        return render_template(
            "checkout.html",
            items=items,
            addresses=addresses,
            delivery_slots=delivery_slots,
            subtotal=subtotal,
            discount=discount,
            delivery_charge=delivery_charge,
            total=total
        )
    finally:
        cursor.close()
        db.close()


@app.route("/payment")
@customer_required
def payment():
    user_id = session["user_id"]

    row = fetch_one("""
        SELECT * FROM addresses
        WHERE user_id = %s
        ORDER BY is_default DESC, address_id DESC
        LIMIT 1
    """, (user_id,))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        cart_items = get_cart_items_for_user(user_id, cursor)
        cart_total = sum(float(item["item_total"] or 0) for item in cart_items)

        return render_template(
            "payment.html",
            address=row,
            cart_items=cart_items,
            cart_total=cart_total
        )
    finally:
        cursor.close()
        db.close()


@app.route("/place-order", methods=["POST"])
@customer_required
def place_order():
    user_id = session["user_id"]
    address_id = request.form.get("address_id", type=int)
    slot_id = request.form.get("slot_id", type=int)

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        if not address_id:
            cursor.execute("""
                SELECT address_id FROM addresses
                WHERE user_id = %s
                ORDER BY is_default DESC, address_id DESC
                LIMIT 1
            """, (user_id,))
            address = cursor.fetchone()
            address_id = address["address_id"] if address else None

        if not address_id:
            flash("Please add an address before placing the order.", "error")
            return redirect(url_for("address"))

        items = get_cart_items_for_user(user_id, cursor)

        if not items:
            flash("Your cart is empty.", "error")
            return redirect(url_for("cart"))

        subtotal = sum(float(i["item_total"] or 0) for i in items)
        discount = 0
        delivery_charge = 0 if subtotal >= 500 else 40
        total = subtotal - discount + delivery_charge

        cursor.execute("""
            INSERT INTO orders
                (user_id, address_id, slot_id, subtotal,
                 discount_amount, delivery_charge, total_amount,
                 order_status, payment_status, status)
            VALUES
                (%s, %s, %s, %s, %s, %s, %s,
                 'PLACED', 'PENDING', 'PLACED')
        """, (
            user_id, address_id, slot_id, subtotal,
            discount, delivery_charge, total
        ))
        order_id = cursor.lastrowid
        tracking_number = f"DB{order_id:06d}"
        expected_date = date.today() + timedelta(days=2)
        cursor.execute("""
            INSERT INTO deliveries
                (order_id, delivery_status, tracking_number, expected_delivery_date)
            VALUES (%s, 'NOT_ASSIGNED', %s, %s)
        """, (order_id, tracking_number, expected_date))

        for item in items:
            cursor.execute("""
                INSERT INTO order_items
                    (order_id, product_id, quantity, unit_price, item_total)
                VALUES (%s, %s, %s, %s, %s)
            """, (
                order_id, item["product_id"], item["quantity"],
                item["unit_price"], item["item_total"]
            ))

        cursor.execute("""
            SELECT cart_id FROM cart
            WHERE user_id = %s LIMIT 1
        """, (user_id,))
        cart_row = cursor.fetchone()

        if cart_row:
            cursor.execute("""
                DELETE FROM cart_items WHERE cart_id = %s
            """, (cart_row["cart_id"],))

        db.commit()
        flash("Order placed successfully.", "success")
        return redirect(url_for("order_success", order_id=order_id))

    except mysql.connector.Error as e:
        db.rollback()
        print("PLACE ORDER MYSQL ERROR =", e)
        flash(f"Order error: {e}", "error")
        return redirect(url_for("checkout"))
    finally:
        cursor.close()
        db.close()


@app.route("/order-success/<int:order_id>")
@customer_required
def order_success(order_id):
    order = fetch_one("""
        SELECT order_id, total_amount, order_status, order_date
        FROM orders
        WHERE order_id = %s AND user_id = %s
    """, (order_id, session["user_id"]))

    if not order:
        return redirect(url_for("my_orders"))

    return render_template("order_success.html", order=order)


# =========================================================
# MOBILE ORDERS
# =========================================================

def ensure_delivery_tracking_for_user(user_id):
    """Create tracking rows for older orders that predate mobile tracking."""
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("""
            INSERT INTO deliveries
                (order_id, delivery_status, tracking_number, expected_delivery_date)
            SELECT o.order_id, 'NOT_ASSIGNED',
                   CONCAT('DB', LPAD(o.order_id, 6, '0')),
                   DATE(o.order_date) + INTERVAL 2 DAY
            FROM orders o
            LEFT JOIN deliveries d ON d.order_id = o.order_id
            WHERE o.user_id = %s AND d.order_id IS NULL
        """, (user_id,))
        db.commit()
    finally:
        cursor.close()
        db.close()


@app.route("/api/mobile/orders/<int:user_id>/<int:order_id>", methods=["GET"])
def mobile_order_details(user_id, order_id):
    from datetime import date, datetime, time, timedelta
    from decimal import Decimal

    order = fetch_one("""
        SELECT
            o.order_id, o.user_id, o.subtotal,
            o.discount_amount, o.delivery_charge, o.total_amount,
            o.order_status, o.payment_status, o.order_date,
            o.slot_id, ds.slot_date, ds.start_time, ds.end_time
        FROM orders o
        LEFT JOIN delivery_slots ds ON ds.slot_id = o.slot_id
        WHERE o.order_id = %s AND o.user_id = %s
    """, (order_id, user_id))

    if not order:
        return jsonify({
            "success": False,
            "message": "Order not found"
        }), 404

    items = fetch_all("""
        SELECT
            oi.order_item_id, oi.product_id, oi.quantity,
            oi.unit_price, oi.item_total,
            p.product_name, p.brand, p.unit
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        WHERE oi.order_id = %s
    """, (order_id,))

    delivery = fetch_one("""
        SELECT
            delivery_id, delivery_person_name, delivery_person_phone,
            assigned_at, delivered_at, delivery_status,
            tracking_number, expected_delivery_date
        FROM deliveries
        WHERE order_id = %s
        LIMIT 1
    """, (order_id,))

    # Convert database values into JSON-compatible values.
    def convert_value(value):
        if isinstance(value, timedelta):
            total_seconds = int(value.total_seconds())
            hours, remainder = divmod(total_seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

        if isinstance(value, (datetime, date, time)):
            return value.isoformat()

        if isinstance(value, Decimal):
            return float(value)

        return value

    def convert_row(row):
        if row is None:
            return None

        return {
            key: convert_value(value)
            for key, value in row.items()
        }

    order = convert_row(order)
    items = [convert_row(item) for item in items]
    delivery = convert_row(delivery)

    return jsonify({
        "success": True,
        "order": order,
        "items": items,
        "delivery": delivery
    })
@app.route("/api/mobile/orders/<int:user_id>", methods=["GET"])
def mobile_orders(user_id):
    from datetime import date, datetime, time, timedelta
    from decimal import Decimal

    process_due_subscriptions_for_user(user_id)
    ensure_delivery_tracking_for_user(user_id)

    orders = fetch_all("""
        SELECT
            o.order_id, o.total_amount, o.order_status,
            o.payment_status, o.order_date, o.slot_id,
            ds.slot_date, ds.start_time, ds.end_time,
            d.delivery_status, d.tracking_number,
            d.expected_delivery_date
        FROM orders o
        LEFT JOIN delivery_slots ds ON o.slot_id = ds.slot_id
        LEFT JOIN deliveries d ON o.order_id = d.order_id
        WHERE o.user_id = %s
        ORDER BY o.order_id DESC
    """, (user_id,))

    def convert_value(value):
        if isinstance(value, timedelta):
            seconds = int(value.total_seconds())
            hours, remainder = divmod(seconds, 3600)
            minutes, seconds = divmod(remainder, 60)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

        if isinstance(value, (datetime, date, time)):
            return value.isoformat()

        if isinstance(value, Decimal):
            return float(value)

        return value

    for order in orders:
        for key, value in order.items():
            order[key] = convert_value(value)

    return jsonify({
        "success": True,
        "orders": orders
    })

# =========================================================
# MY ORDERS
# =========================================================

@app.route("/my-orders")
@customer_required
def my_orders():
    process_due_subscriptions_for_user(session["user_id"])

    orders = fetch_all("""
        SELECT
            o.order_id, o.total_amount, o.order_status,
            o.payment_status, o.order_date,
            d.delivery_status, d.tracking_number,
            d.expected_delivery_date
        FROM orders o
        LEFT JOIN deliveries d ON o.order_id = d.order_id
        WHERE o.user_id = %s
        ORDER BY o.order_id DESC
    """, (session["user_id"],))

    return render_template("my_orders.html", orders=orders)


@app.route("/my-orders/<int:order_id>")
@customer_required
def my_order_details(order_id):
    order = fetch_one("""
        SELECT * FROM orders
        WHERE order_id = %s AND user_id = %s
    """, (order_id, session["user_id"]))

    if not order:
        return redirect(url_for("my_orders"))

    items = fetch_all("""
        SELECT oi.*, p.product_name, p.brand, p.unit
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        WHERE oi.order_id = %s
    """, (order_id,))

    delivery = fetch_one("""
        SELECT delivery_id, delivery_status,
               tracking_number, expected_delivery_date
        FROM deliveries
        WHERE order_id = %s
        LIMIT 1
    """, (order_id,))

    return render_template(
        "my_order_details.html",
        order=order,
        items=items,
        delivery=delivery
    )


# =========================================================
# RECURRING PURCHASES
# =========================================================

@app.route("/recurring")
@customer_required
def recurring():
    rows = fetch_all("""
        SELECT
            rp.*, p.product_name, p.brand, p.unit, p.price
        FROM recurring_purchases rp
        JOIN products p ON rp.product_id = p.product_id
        WHERE rp.user_id = %s
        ORDER BY rp.next_purchase_date
    """, (session["user_id"],))

    return render_template("recurring.html", recurring=rows)


@app.route("/recurring/pause/<int:recurring_id>")
@customer_required
def pause_recurring(recurring_id):
    execute_query("""
        UPDATE recurring_purchases
        SET status = 'PAUSED'
        WHERE recurring_id = %s AND user_id = %s
    """, (recurring_id, session["user_id"]))
    return redirect(url_for("recurring"))


@app.route("/recurring/resume/<int:recurring_id>")
@customer_required
def resume_recurring(recurring_id):
    execute_query("""
        UPDATE recurring_purchases
        SET status = 'ACTIVE'
        WHERE recurring_id = %s AND user_id = %s
    """, (recurring_id, session["user_id"]))
    return redirect(url_for("recurring"))


@app.route("/recurring/cancel/<int:recurring_id>")
@customer_required
def cancel_recurring(recurring_id):
    execute_query("""
        UPDATE recurring_purchases
        SET status = 'CANCELLED'
        WHERE recurring_id = %s AND user_id = %s
    """, (recurring_id, session["user_id"]))
    return redirect(url_for("recurring"))


# =========================================================
# FAMILY SHOPPING
# =========================================================

@app.route("/family")
@customer_required
def family():
    user_id = session["user_id"]

    family_data = fetch_one("""
        SELECT * FROM family
        WHERE created_by = %s LIMIT 1
    """, (user_id,))

    members = []
    shopping_items = []

    products = fetch_all("""
        SELECT product_id, product_name, price
        FROM products
        WHERE status = 'ACTIVE'
        ORDER BY product_name
    """)

    if family_data:
        family_id = family_data["family_id"]

        members = fetch_all("""
            SELECT
                fm.family_member_id, fm.family_id, fm.user_id,
                u.full_name, u.email
            FROM family_members fm
            JOIN users u ON fm.user_id = u.user_id
            WHERE fm.family_id = %s
        """, (family_id,))

        shopping_items = fetch_all("""
            SELECT * FROM family_shopping_list
            WHERE family_id = %s
            ORDER BY status, list_item_id DESC
        """, (family_id,))

    return render_template(
        "family.html",
        family=family_data,
        members=members,
        shopping_items=shopping_items,
        products=products
    )


@app.route("/family/create", methods=["POST"])
@customer_required
def create_family():
    user_id = session["user_id"]
    family_name = request.form.get("family_name", "My Family").strip()

    existing = fetch_one("""
        SELECT family_id FROM family
        WHERE created_by = %s LIMIT 1
    """, (user_id,))

    if not existing:
        family_id = execute_query("""
            INSERT INTO family (family_name, created_by)
            VALUES (%s, %s)
        """, (family_name, user_id))

        execute_query("""
            INSERT INTO family_members (family_id, user_id)
            VALUES (%s, %s)
        """, (family_id, user_id))

    return redirect(url_for("family"))


@app.route("/family/add-member", methods=["POST"])
@customer_required
def add_family_member():
    family_data = fetch_one("""
        SELECT family_id FROM family
        WHERE created_by = %s LIMIT 1
    """, (session["user_id"],))

    if not family_data:
        return redirect(url_for("family"))

    email = request.form.get("email", "").strip().lower()

    user = fetch_one("""
        SELECT user_id FROM users
        WHERE email = %s AND role = 'CUSTOMER'
        LIMIT 1
    """, (email,))

    if user:
        existing = fetch_one("""
            SELECT family_member_id
            FROM family_members
            WHERE family_id = %s AND user_id = %s
        """, (family_data["family_id"], user["user_id"]))

        if not existing:
            execute_query("""
                INSERT INTO family_members (family_id, user_id)
                VALUES (%s, %s)
            """, (family_data["family_id"], user["user_id"]))

    return redirect(url_for("family"))


@app.route("/family/add-item", methods=["POST"])
@customer_required
def add_family_item():
    family_data = fetch_one("""
        SELECT family_id FROM family
        WHERE created_by = %s LIMIT 1
    """, (session["user_id"],))

    if not family_data:
        return redirect(url_for("family"))

    product_id = request.form.get("product_id", type=int)
    quantity = request.form.get("quantity", type=int) or 1

    if product_id:
        execute_query("""
            INSERT INTO family_shopping_list
                (family_id, product_id, quantity, added_by, status)
            VALUES
                (%s, %s, %s, %s, 'PENDING')
        """, (
            family_data["family_id"],
            product_id,
            quantity,
            session["user_id"]
        ))

    return redirect(url_for("family"))


@app.route("/family/item/bought/<int:list_item_id>")
@customer_required
def family_item_bought(list_item_id):
    execute_query("""
        UPDATE family_shopping_list fsl
        JOIN family f ON fsl.family_id = f.family_id
        SET fsl.is_bought = 1
        WHERE fsl.list_item_id = %s AND f.created_by = %s
    """, (list_item_id, session["user_id"]))
    return redirect(url_for("family"))


@app.route("/family/item/delete/<int:list_item_id>")
@customer_required
def family_item_delete(list_item_id):
    execute_query("""
        DELETE fsl
        FROM family_shopping_list fsl
        JOIN family f ON fsl.family_id = f.family_id
        WHERE fsl.list_item_id = %s AND f.created_by = %s
    """, (list_item_id, session["user_id"]))
    return redirect(url_for("family"))


# =========================================================
# BUDGET
# =========================================================

@app.route("/budget", methods=["GET", "POST"])
@customer_required
def budget():
    user_id = session["user_id"]

    if request.method == "POST":
        amount = request.form.get("budget_amount", type=float)

        if amount is None or amount < 0:
            flash("Enter a valid budget.", "error")
            return redirect(url_for("budget"))

        current_month = date.today().replace(day=1)

        existing = fetch_one("""
            SELECT budget_id FROM budgets
            WHERE user_id = %s AND month_year = %s LIMIT 1
        """, (user_id, current_month))

        if existing:
            execute_query("""
                UPDATE budgets
                SET budget_amount = %s
                WHERE budget_id = %s
            """, (amount, existing["budget_id"]))
        else:
            execute_query("""
                INSERT INTO budgets (user_id, month_year, budget_amount)
                VALUES (%s, %s, %s)
            """, (user_id, current_month, amount))

        flash("Monthly budget updated.", "success")
        return redirect(url_for("budget"))

    row = fetch_one("""
        SELECT budget_amount FROM budgets
        WHERE user_id = %s
        ORDER BY month_year DESC LIMIT 1
    """, (user_id,))
    budget_amount = float(row["budget_amount"]) if row else 0

    row = fetch_one("""
        SELECT COALESCE(SUM(total_amount), 0) AS spending
        FROM orders
        WHERE user_id = %s
          AND order_status <> 'CANCELLED'
          AND MONTH(order_date) = MONTH(CURDATE())
          AND YEAR(order_date) = YEAR(CURDATE())
    """, (user_id,))
    monthly_spending = float(row["spending"]) if row else 0

    remaining = budget_amount - monthly_spending
    percentage = (monthly_spending / budget_amount) * 100 if budget_amount > 0 else 0

    return render_template(
        "budget.html",
        budget=budget_amount,
        monthly_spending=monthly_spending,
        remaining=remaining,
        percentage=percentage
    )


# =========================================================
# COMPLETE MY GROCERY
# =========================================================

@app.route("/complete-grocery")
@customer_required
def complete_grocery():
    user_id = session["user_id"]

    products = fetch_all("""
        SELECT
            p.product_id, p.product_name, p.brand, p.unit,
            p.price, p.discount_percent,
            COUNT(DISTINCT o.order_id) AS purchase_count,
            MAX(o.order_date) AS last_purchased
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE o.user_id = %s
          AND o.order_status <> 'CANCELLED'
        GROUP BY
            p.product_id, p.product_name, p.brand, p.unit,
            p.price, p.discount_percent
        ORDER BY purchase_count DESC, last_purchased DESC
        LIMIT 20
    """, (user_id,))

    return render_template("complete_grocery.html", products=products)


# =========================================================
# REVIEWS
# =========================================================

@app.route("/reviews")
@customer_required
def reviews():
    products = fetch_all("""
        SELECT
            p.product_id, p.product_name, p.brand,
            COALESCE(AVG(r.rating), 0) AS average_rating,
            COUNT(r.review_id) AS review_count
        FROM products p
        LEFT JOIN reviews r ON p.product_id = r.product_id
        WHERE p.status = 'ACTIVE'
        GROUP BY p.product_id, p.product_name, p.brand
        ORDER BY p.product_name
    """)

    my_reviews = fetch_all("""
        SELECT
            r.review_id, r.product_id, r.rating, r.review_text,
            r.created_at, p.product_name
        FROM reviews r
        JOIN products p ON r.product_id = p.product_id
        WHERE r.user_id = %s
        ORDER BY r.created_at DESC
    """, (session["user_id"],))

    return render_template(
        "reviews.html",
        products=products,
        my_reviews=my_reviews
    )


@app.route("/reviews/add", methods=["POST"])
@customer_required
def add_review():
    user_id = session["user_id"]
    product_id = request.form.get("product_id", type=int)
    rating = request.form.get("rating", type=int)
    review_text = request.form.get("review_text", "").strip()

    if not product_id or not rating or rating < 1 or rating > 5:
        flash("Rating must be between 1 and 5.", "error")
        return redirect(url_for("reviews"))

    purchased = fetch_one("""
        SELECT oi.product_id
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        WHERE o.user_id = %s
          AND oi.product_id = %s
          AND o.order_status <> 'CANCELLED'
        LIMIT 1
    """, (user_id, product_id))

    if not purchased:
        flash("You can review only products you have purchased.", "error")
        return redirect(url_for("reviews"))

    existing = fetch_one("""
        SELECT review_id FROM reviews
        WHERE user_id = %s AND product_id = %s LIMIT 1
    """, (user_id, product_id))

    if existing:
        execute_query("""
            UPDATE reviews
            SET rating = %s, review_text = %s
            WHERE review_id = %s
        """, (rating, review_text, existing["review_id"]))
    else:
        execute_query("""
            INSERT INTO reviews
                (user_id, product_id, rating, review_text)
            VALUES (%s, %s, %s, %s)
        """, (user_id, product_id, rating, review_text))

    flash("Review saved.", "success")
    return redirect(url_for("reviews"))


# =========================================================
# ADMIN DASHBOARD
# =========================================================

@app.route("/admin")
@admin_required
def admin_dashboard():
    row = fetch_one("""
        SELECT COUNT(*) AS total_customers
        FROM users WHERE role = 'CUSTOMER'
    """)
    total_customers = row["total_customers"] if row else 0

    row = fetch_one("""
        SELECT COUNT(*) AS total_products
        FROM products WHERE status = 'ACTIVE'
    """)
    total_products = row["total_products"] if row else 0

    row = fetch_one("""
        SELECT COUNT(*) AS total_orders FROM orders
    """)
    total_orders = row["total_orders"] if row else 0

    row = fetch_one("""
        SELECT COALESCE(SUM(total_amount), 0) AS revenue
        FROM orders WHERE order_status <> 'CANCELLED'
    """)
    revenue = row["revenue"] if row else 0

    low_stock = fetch_all("""
        SELECT i.inventory_id, i.product_id, p.product_name,
               i.quantity, i.minimum_stock
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        WHERE i.quantity <= i.minimum_stock
        ORDER BY i.quantity
    """)

    recent_orders = fetch_all("""
        SELECT o.order_id, o.user_id, u.full_name,
               o.total_amount, o.order_status, o.order_date
        FROM orders o
        JOIN users u ON o.user_id = u.user_id
        ORDER BY o.order_id DESC
        LIMIT 10
    """)

    return render_template(
        "admin_dashboard.html",
        total_customers=total_customers,
        total_products=total_products,
        total_orders=total_orders,
        revenue=revenue,
        low_stock=low_stock,
        recent_orders=recent_orders
    )


# =========================================================
# ADMIN PRODUCTS
# =========================================================

@app.route("/admin/products")
@admin_required
def admin_products():
    products = fetch_all("""
        SELECT p.*, c.category_name
        FROM products p
        LEFT JOIN categories c ON p.category_id = c.category_id
        ORDER BY p.product_id DESC
    """)

    categories = fetch_all("""
        SELECT * FROM categories ORDER BY category_name
    """)

    return render_template(
        "admin_products.html",
        products=products,
        categories=categories
    )


@app.route("/admin/products/add", methods=["POST"])
@admin_required
def add_product():
    category_id = request.form.get("category_id", type=int)
    product_name = request.form.get("product_name", "").strip()
    brand = request.form.get("brand", "").strip()
    description = request.form.get("description", "").strip()
    unit = request.form.get("unit", "").strip()
    price = request.form.get("price", type=float)
    discount_percent = request.form.get("discount_percent", type=float) or 0
    min_order_qty = request.form.get("min_order_qty", type=int) or 1

    execute_query("""
        INSERT INTO products
            (category_id, product_name, brand, description, unit,
             price, discount_percent, min_order_qty, status)
        VALUES
            (%s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
    """, (
        category_id, product_name, brand, description, unit,
        price, discount_percent, min_order_qty
    ))

    flash("Product added.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/products/deactivate/<int:product_id>")
@admin_required
def deactivate_product(product_id):
    execute_query("""
        UPDATE products SET status = 'INACTIVE'
        WHERE product_id = %s
    """, (product_id,))
    return redirect(url_for("admin_products"))


# =========================================================
# ADMIN INVENTORY
# =========================================================

@app.route("/admin/inventory")
@admin_required
def admin_inventory():
    inventory = fetch_all("""
        SELECT i.*, p.product_name, p.brand
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        ORDER BY i.expiry_date
    """)

    products = fetch_all("""
        SELECT product_id, product_name
        FROM products
        WHERE status = 'ACTIVE'
        ORDER BY product_name
    """)

    return render_template(
        "admin_inventory.html",
        inventory=inventory,
        products=products
    )


@app.route("/admin/inventory/update/<int:inventory_id>", methods=["POST"])
@admin_required
def update_inventory(inventory_id):
    quantity = request.form.get("quantity", type=int)
    minimum_stock = request.form.get("minimum_stock", type=int)

    execute_query("""
        UPDATE inventory
        SET quantity = %s, minimum_stock = %s
        WHERE inventory_id = %s
    """, (quantity, minimum_stock, inventory_id))

    return redirect(url_for("admin_inventory"))


@app.route("/admin/inventory-alerts")
@admin_required
def inventory_alerts():
    low_stock = fetch_all("""
        SELECT i.*, p.product_name, p.brand
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        WHERE i.quantity <= i.minimum_stock
        ORDER BY i.quantity
    """)

    expired = fetch_all("""
        SELECT i.*, p.product_name, p.brand
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        WHERE i.expiry_date < CURDATE()
        ORDER BY i.expiry_date
    """)

    expiring_soon = fetch_all("""
        SELECT i.*, p.product_name, p.brand
        FROM inventory i
        JOIN products p ON i.product_id = p.product_id
        WHERE i.expiry_date >= CURDATE()
          AND i.expiry_date <= DATE_ADD(CURDATE(), INTERVAL 30 DAY)
        ORDER BY i.expiry_date
    """)

    return render_template(
        "admin_inventory_alerts.html",
        low_stock=low_stock,
        expired=expired,
        expiring_soon=expiring_soon
    )


# =========================================================
# ADMIN CUSTOMERS
# =========================================================

@app.route("/admin/customers")
@admin_required
def admin_customers():
    customers = fetch_all("""
        SELECT user_id, full_name, email, phone, status, created_at
        FROM users
        WHERE role = 'CUSTOMER'
        ORDER BY user_id DESC
    """)

    return render_template("admin_customers.html", customers=customers)


@app.route("/admin/customers/update/<int:user_id>", methods=["POST"])
@admin_required
def update_customer(user_id):
    status = request.form.get("status", "ACTIVE")

    execute_query("""
        UPDATE users
        SET status = %s
        WHERE user_id = %s AND role = 'CUSTOMER'
    """, (status, user_id))

    return redirect(url_for("admin_customers"))


# =========================================================
# ADMIN ORDERS
# =========================================================

@app.route("/admin/orders")
@admin_required
def admin_orders():
    orders = fetch_all("""
        SELECT
            o.order_id, o.user_id, u.full_name, u.email,
            o.total_amount, o.order_status,
            o.payment_status, o.order_date
        FROM orders o
        JOIN users u ON o.user_id = u.user_id
        ORDER BY o.order_id DESC
    """)

    return render_template("admin_orders.html", orders=orders)


@app.route("/admin/orders/<int:order_id>")
@admin_required
def admin_order_details(order_id):
    order = fetch_one("""
        SELECT o.*, u.full_name, u.email, u.phone
        FROM orders o
        JOIN users u ON o.user_id = u.user_id
        WHERE o.order_id = %s
    """, (order_id,))

    if not order:
        return redirect(url_for("admin_orders"))

    items = fetch_all("""
        SELECT oi.*, p.product_name, p.brand, p.unit
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        WHERE oi.order_id = %s
    """, (order_id,))

    delivery = fetch_one("""
        SELECT delivery_id, delivery_status, tracking_number,
               expected_delivery_date
        FROM deliveries
        WHERE order_id = %s LIMIT 1
    """, (order_id,))

    return render_template(
        "admin_order_details.html",
        order=order,
        items=items,
        delivery=delivery
    )


@app.route("/admin/orders/update/<int:order_id>", methods=["POST"])
@admin_required
def update_order(order_id):
    status = request.form.get("order_status", "PLACED")
    payment_status = request.form.get("payment_status")

    if payment_status:
        execute_query("""
            UPDATE orders
            SET order_status = %s, payment_status = %s, status = %s
            WHERE order_id = %s
        """, (status, payment_status, status, order_id))
    else:
        execute_query("""
            UPDATE orders
            SET order_status = %s, status = %s
            WHERE order_id = %s
        """, (status, status, order_id))

    return redirect(url_for("admin_order_details", order_id=order_id))


# =========================================================
# ADMIN DELIVERIES
# =========================================================

@app.route("/admin/deliveries")
@admin_required
def admin_deliveries():
    deliveries = fetch_all("""
        SELECT
            d.*, o.user_id, u.full_name, u.phone
        FROM deliveries d
        JOIN orders o ON d.order_id = o.order_id
        JOIN users u ON o.user_id = u.user_id
        ORDER BY d.delivery_id DESC
    """)

    return render_template("admin_deliveries.html", deliveries=deliveries)


@app.route("/admin/deliveries/update/<int:delivery_id>", methods=["POST"])
@admin_required
def update_delivery(delivery_id):
    delivery_status = request.form.get("delivery_status", "PENDING")
    tracking_number = request.form.get("tracking_number", "").strip()
    expected_date = request.form.get("expected_delivery_date") or None

    execute_query("""
        UPDATE deliveries
        SET delivery_status = %s,
            tracking_number = %s,
            expected_delivery_date = %s
        WHERE delivery_id = %s
    """, (
        delivery_status, tracking_number, expected_date, delivery_id
    ))

    return redirect(url_for("admin_deliveries"))


@app.route("/my-deliveries")
@customer_required
def my_deliveries():
    deliveries = fetch_all("""
        SELECT d.*, o.order_id, o.total_amount
        FROM deliveries d
        JOIN orders o ON d.order_id = o.order_id
        WHERE o.user_id = %s
        ORDER BY d.delivery_id DESC
    """, (session["user_id"],))

    return render_template("my_deliveries.html", deliveries=deliveries)


# =========================================================
# ADMIN REVIEWS
# =========================================================

@app.route("/admin/reviews")
@admin_required
def admin_reviews():
    reviews_data = fetch_all("""
        SELECT
            r.review_id, r.rating, r.review_text, r.created_at,
            p.product_name, u.full_name, u.email
        FROM reviews r
        JOIN products p ON r.product_id = p.product_id
        JOIN users u ON r.user_id = u.user_id
        ORDER BY r.review_id DESC
    """)

    return render_template("admin_reviews.html", reviews=reviews_data)


@app.route("/admin/reviews/delete/<int:review_id>")
@admin_required
def delete_review(review_id):
    execute_query("""
        DELETE FROM reviews WHERE review_id = %s
    """, (review_id,))
    return redirect(url_for("admin_reviews"))


# =========================================================
# ADMIN REPORTS
# =========================================================

@app.route("/admin/reports")
@admin_required
def admin_reports():
    sales_summary = fetch_one("""
        SELECT
            COUNT(*) AS total_orders,
            COALESCE(SUM(total_amount), 0) AS total_revenue,
            COALESCE(AVG(total_amount), 0) AS average_order_value
        FROM orders
        WHERE order_status <> 'CANCELLED'
    """)

    top_products = fetch_all("""
        SELECT
            p.product_name,
            SUM(oi.quantity) AS total_quantity,
            SUM(oi.item_total) AS revenue
        FROM order_items oi
        JOIN orders o ON oi.order_id = o.order_id
        JOIN products p ON oi.product_id = p.product_id
        WHERE o.order_status <> 'CANCELLED'
        GROUP BY p.product_id, p.product_name
        ORDER BY total_quantity DESC
        LIMIT 10
    """)

    monthly_sales = fetch_all("""
        SELECT
            DATE_FORMAT(order_date, '%Y-%m') AS month,
            COUNT(*) AS order_count,
            COALESCE(SUM(total_amount), 0) AS revenue
        FROM orders
        WHERE order_status <> 'CANCELLED'
        GROUP BY DATE_FORMAT(order_date, '%Y-%m')
        ORDER BY month DESC
        LIMIT 12
    """)

    return render_template(
        "admin_reports.html",
        sales_summary=sales_summary,
        top_products=top_products,
        monthly_sales=monthly_sales
    )


# =========================================================
# SMART GROCERY SUBSCRIPTION
# =========================================================

def calculate_subscription_delivery_dates(start_date, end_date, frequency_type,
                                           interval_days=None, monthly_day=None):
    """Return every actual delivery date for one subscription item."""
    if isinstance(start_date, str):
        start_date = date.fromisoformat(start_date)
    if isinstance(end_date, str):
        end_date = date.fromisoformat(end_date)

    dates = []

    if start_date > end_date:
        return dates

    if frequency_type == "DAILY":
        current = start_date
        while current <= end_date:
            dates.append(current)
            current += timedelta(days=1)

    elif frequency_type == "WEEKLY":
        current = start_date
        while current <= end_date:
            dates.append(current)
            current += timedelta(days=7)

    elif frequency_type == "CUSTOM_DAYS":
        step = int(interval_days or 0)
        if step <= 0:
            return dates

        current = start_date
        while current <= end_date:
            dates.append(current)
            current += timedelta(days=step)

    elif frequency_type == "MONTHLY":
        target_day = int(monthly_day or 1)

        year = start_date.year
        month = start_date.month

        while True:
            # Monthly day is intentionally limited to 1..28 during creation,
            # so every generated month is safe.
            candidate = date(year, month, target_day)

            if candidate >= start_date and candidate <= end_date:
                dates.append(candidate)

            if year == end_date.year and month == end_date.month:
                break

            if month == 12:
                year += 1
                month = 1
            else:
                month += 1

    return dates


def calculate_next_delivery_date(current_date, frequency_type,
                                 interval_days=None, monthly_day=None):
    """Calculate the next date after a generated delivery."""
    if isinstance(current_date, str):
        current_date = date.fromisoformat(current_date)

    if frequency_type == "DAILY":
        return current_date + timedelta(days=1)

    if frequency_type == "WEEKLY":
        return current_date + timedelta(days=7)

    if frequency_type == "CUSTOM_DAYS":
        return current_date + timedelta(days=int(interval_days or 1))

    if frequency_type == "MONTHLY":
        target_day = int(monthly_day or 1)
        year = current_date.year
        month = current_date.month

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

        return date(year, month, target_day)

    return current_date + timedelta(days=1)


def get_default_address_id(cursor, user_id):
    cursor.execute("""
        SELECT address_id
        FROM addresses
        WHERE user_id = %s
        ORDER BY is_default DESC, address_id DESC
        LIMIT 1
    """, (user_id,))

    row = cursor.fetchone()
    return row["address_id"] if row else None

def ensure_today_delivery_slots(cursor):
    """Create today's four delivery slots only when they do not exist."""

    cursor.execute("""
        SELECT CURDATE() AS today
    """)
    today = cursor.fetchone()["today"]

    slots = [
        ("06:00:00", "08:00:00"),
        ("08:00:00", "10:00:00"),
        ("10:00:00", "12:00:00"),
        ("18:00:00", "20:00:00"),
    ]

    for start_time, end_time in slots:
        cursor.execute("""
            SELECT slot_id
            FROM delivery_slots
            WHERE slot_date = %s
              AND start_time = %s
              AND end_time = %s
            LIMIT 1
        """, (today, start_time, end_time))

        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO delivery_slots
                    (slot_date, start_time, end_time,
                     capacity, booked_count, status)
                VALUES (%s, %s, %s, 20, 0, 'AVAILABLE')
            """, (today, start_time, end_time))

def get_delivery_slot_for_date(cursor, delivery_date, preferred_slot="6 AM - 8 AM"):
    """Return an available slot for a subscription's selected time window.

    If that time window has not been seeded for the date yet, create it with
    the default capacity. Existing FULL/CLOSED slots are not bypassed.
    """
    slot_times = {
        "6 AM - 8 AM": ("06:00:00", "08:00:00"),
        "8 AM - 10 AM": ("08:00:00", "10:00:00"),
        "10 AM - 12 PM": ("10:00:00", "12:00:00"),
        "6 PM - 8 PM": ("18:00:00", "20:00:00"),
    }
    if preferred_slot not in slot_times:
        preferred_slot = "6 AM - 8 AM"
    start_time, end_time = slot_times[preferred_slot]

    cursor.execute("""
        SELECT slot_id, capacity, booked_count, status
        FROM delivery_slots
        WHERE slot_date = %s
          AND start_time = %s
          AND end_time = %s
        LIMIT 1
        FOR UPDATE
    """, (delivery_date, start_time, end_time))
    slot = cursor.fetchone()

    if slot:
        if slot["status"] == "AVAILABLE" and slot["booked_count"] < slot["capacity"]:
            return slot
        return None

    # Seed the selected window for this date if no row exists.
    cursor.execute("""
        INSERT INTO delivery_slots
            (slot_date, start_time, end_time, capacity, booked_count, status)
        VALUES (%s, %s, %s, 20, 0, 'AVAILABLE')
    """, (delivery_date, start_time, end_time))
    slot_id = cursor.lastrowid
    return {
        "slot_id": slot_id,
        "capacity": 20,
        "booked_count": 0,
        "status": "AVAILABLE",
    }

def create_subscription_delivery_order(cursor, subscription, due_items, delivery_date):
    """
    Creates ONE combined order for all subscription items due on the same date.
    No new payment is collected because the subscription was prepaid.
    """

    user_id = subscription["user_id"]

    address_id = get_default_address_id(cursor, user_id)

    if not address_id:
        raise ValueError(
            "No address found for subscription user."
        )

    slot = get_delivery_slot_for_date(
        cursor, delivery_date, subscription.get("delivery_slot", "6 AM - 8 AM")
    )

    if not slot:
        raise ValueError(
            f"No available delivery slot for {delivery_date.isoformat()}."
        )

    subtotal = 0
    prepared_items = []

    for item in due_items:
        product = item["product"]

        price = float(product["price"] or 0)
        discount_percent = float(product["discount_percent"] or 0)

        unit_price = round(
            price - (price * discount_percent / 100),
            2
        )

        item_total = round(
            unit_price * int(item["quantity"]),
            2
        )

        subtotal += item_total

        prepared_items.append({
            "product_id": item["product_id"],
            "quantity": int(item["quantity"]),
            "unit_price": unit_price,
            "item_total": item_total
        })

    subtotal = round(subtotal, 2)

    # Subscription is prepaid, therefore do not charge a second
    # delivery fee on every generated delivery.
    discount = 0
    delivery_charge = 0
    total = subtotal

    cursor.execute("""
        INSERT INTO orders
        (
            user_id,
            address_id,
            slot_id,
            subtotal,
            discount_amount,
            delivery_charge,
            total_amount,
            order_status,
            payment_status,
            status
        )
        VALUES
        (
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            'PLACED',
            'PAID',
            'PLACED'
        )
    """, (
        user_id,
        address_id,
        slot["slot_id"],
        subtotal,
        discount,
        delivery_charge,
        total
    ))

    order_id = cursor.lastrowid

    for item in prepared_items:
        cursor.execute("""
            INSERT INTO order_items
            (
                order_id,
                product_id,
                quantity,
                unit_price,
                item_total
            )
            VALUES
            (
                %s,
                %s,
                %s,
                %s,
                %s
            )
        """, (
            order_id,
            item["product_id"],
            item["quantity"],
            item["unit_price"],
            item["item_total"]
        ))

    cursor.execute("""
        UPDATE delivery_slots
        SET booked_count = booked_count + 1,
            status = CASE
                WHEN booked_count + 1 >= capacity THEN 'FULL'
                ELSE status
            END
        WHERE slot_id = %s
    """, (slot["slot_id"],))

    cursor.execute("""
        INSERT INTO deliveries
        (
            order_id,
            delivery_status,
            tracking_number,
            expected_delivery_date
        )
        VALUES
        (
            %s,
            'PENDING',
            %s,
            %s
        )
    """, (
        order_id,
        f"DB{order_id:06d}",
        delivery_date
    ))

    return order_id


def process_due_subscriptions_for_user(user_id):
    """
    Generate all due subscription deliveries up to today.

    Important:
    - Existing normal orders are untouched.
    - Subscription is already PAID, so generated orders are PAID.
    - Multiple products due on the same date are combined into one order.
    - next_delivery_date is advanced only after an order is successfully created.
    - If there is no delivery slot/address, the transaction is rolled back.
    """
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    generated_orders = []

    try:
        cursor.execute("""
            SELECT
                subscription_id,
                user_id,
                start_date,
                end_date,
                total_amount,
                payment_status,
                subscription_status,
                delivery_slot
            FROM subscriptions
            WHERE user_id = %s
              AND payment_status = 'PAID'
              AND subscription_status = 'ACTIVE'
              AND start_date <= CURDATE()
              AND end_date >= CURDATE()
            ORDER BY subscription_id
            FOR UPDATE
        """, (user_id,))

        subscriptions = cursor.fetchall()

        for subscription in subscriptions:

            cursor.execute("""
                SELECT
                    si.subscription_item_id,
                    si.product_id,
                    si.quantity,
                    si.frequency_type,
                    si.interval_days,
                    si.monthly_day,
                    si.next_delivery_date,
                    si.item_status,
                    p.product_name,
                    p.price,
                    p.discount_percent,
                    p.status AS product_status
                FROM subscription_items si
                JOIN products p
                    ON si.product_id = p.product_id
                WHERE si.subscription_id = %s
                  AND si.item_status = 'ACTIVE'
                ORDER BY si.subscription_item_id
                FOR UPDATE
            """, (subscription["subscription_id"],))

            items = cursor.fetchall()

            if not items:
                continue

            # Group all items whose next delivery is due today or earlier.
            # We process the earliest due date first.
            while True:
                due_dates = [
                    item["next_delivery_date"]
                    for item in items
                    if item["next_delivery_date"] is not None
                    and item["next_delivery_date"] <= date.today()
                ]

                if not due_dates:
                    break

                due_date = min(due_dates)

                due_items = [
                    item for item in items
                    if item["next_delivery_date"] == due_date
                ]

                # Do not generate deliveries beyond subscription end date.
                if due_date > subscription["end_date"]:
                    break

                order_id = create_subscription_delivery_order(
                    cursor,
                    subscription,
                    due_items,
                    due_date
                )

                generated_orders.append(order_id)

                for item in due_items:
                    next_date = calculate_next_delivery_date(
                        item["next_delivery_date"],
                        item["frequency_type"],
                        item["interval_days"],
                        item["monthly_day"]
                    )

                    if next_date > subscription["end_date"]:
                        cursor.execute("""
                            UPDATE subscription_items
                            SET next_delivery_date = %s,
                                item_status = 'COMPLETED'
                            WHERE subscription_item_id = %s
                        """, (
                            next_date,
                            item["subscription_item_id"]
                        ))
                        item["next_delivery_date"] = next_date
                        item["item_status"] = "COMPLETED"
                    else:
                        cursor.execute("""
                            UPDATE subscription_items
                            SET next_delivery_date = %s
                            WHERE subscription_item_id = %s
                        """, (
                            next_date,
                            item["subscription_item_id"]
                        ))
                        item["next_delivery_date"] = next_date

                # Refresh in-memory active item list.
                items = [
                    item for item in items
                    if item["item_status"] == "ACTIVE"
                ]

            # If every subscription item has completed, complete subscription.
            cursor.execute("""
                SELECT COUNT(*) AS active_items
                FROM subscription_items
                WHERE subscription_id = %s
                  AND item_status = 'ACTIVE'
            """, (subscription["subscription_id"],))

            active_row = cursor.fetchone()

            if not active_row or int(active_row["active_items"]) == 0:
                cursor.execute("""
                    UPDATE subscriptions
                    SET subscription_status = 'COMPLETED'
                    WHERE subscription_id = %s
                """, (subscription["subscription_id"],))

        db.commit()

        if generated_orders:
            print(
                "SUBSCRIPTION ORDERS GENERATED =",
                generated_orders
            )

        return generated_orders

    except Exception as e:
        db.rollback()
        print("PROCESS SUBSCRIPTIONS ERROR =", str(e))
        return []

    finally:
        cursor.close()
        db.close()


@app.route("/api/mobile/subscription/products", methods=["GET"])
def subscription_products():
    products = fetch_all("""
        SELECT
            product_id,
            product_name,
            brand,
            unit,
            price,
            discount_percent
        FROM products
        WHERE status = 'ACTIVE'
        ORDER BY product_name
    """)

    return jsonify({
        "success": True,
        "products": products
    })


@app.route("/api/mobile/subscription/create", methods=["POST"])
def create_subscription():
    data = request.get_json() or {}

    user_id = data.get("user_id", 1)
    start_date = data.get("start_date")
    end_date = data.get("end_date")
    delivery_slot = data.get("delivery_slot", "6 AM - 8 AM")
    items = data.get("items", [])

    allowed_slots = [
        "6 AM - 8 AM",
        "8 AM - 10 AM",
        "10 AM - 12 PM",
        "6 PM - 8 PM",
    ]

    if delivery_slot not in allowed_slots:
        return jsonify({
            "success": False,
            "message": "Invalid delivery slot selected.",
        }), 400

    if not start_date or not end_date:
        return jsonify({
            "success": False,
            "message": "Start date and end date are required.",
        }), 400

    if not items:
        return jsonify({
            "success": False,
            "message": "Please select at least one product.",
        }), 400

    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": "Invalid start or end date.",
        }), 400

    if end < start:
        return jsonify({
            "success": False,
            "message": "End date must be on or after start date.",
        }), 400

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)

    try:
        total_amount = 0.0
        validated_items = []

        for item in items:
            product_id = item.get("product_id")
            try:
                quantity = int(item.get("quantity", 1))
            except (TypeError, ValueError):
                return jsonify({
                    "success": False,
                    "message": "Quantity must be a whole number.",
                }), 400

            frequency_type = item.get("frequency_type")
            interval_days = item.get("interval_days")
            monthly_day = item.get("monthly_day")

            if not product_id or quantity <= 0:
                return jsonify({
                    "success": False,
                    "message": "Invalid product or quantity.",
                }), 400

            if frequency_type not in ("DAILY", "WEEKLY", "CUSTOM_DAYS", "MONTHLY"):
                return jsonify({
                    "success": False,
                    "message": "Invalid frequency.",
                }), 400

            if frequency_type == "CUSTOM_DAYS":
                try:
                    interval_days = int(interval_days)
                except (TypeError, ValueError):
                    interval_days = 0
                if interval_days <= 0:
                    return jsonify({
                        "success": False,
                        "message": "Custom days must be greater than zero.",
                    }), 400

            if frequency_type == "MONTHLY":
                try:
                    monthly_day = int(monthly_day)
                except (TypeError, ValueError):
                    monthly_day = 0
                if monthly_day < 1 or monthly_day > 28:
                    return jsonify({
                        "success": False,
                        "message": "Monthly day must be between 1 and 28.",
                    }), 400

            cursor.execute("""
                SELECT product_id, product_name, price, discount_percent
                FROM products
                WHERE product_id = %s AND status = 'ACTIVE'
                LIMIT 1
            """, (product_id,))
            product = cursor.fetchone()

            if not product:
                return jsonify({
                    "success": False,
                    "message": "Product not found.",
                }), 400

            delivery_dates = calculate_subscription_delivery_dates(
                start, end, frequency_type, interval_days, monthly_day
            )
            if not delivery_dates:
                return jsonify({
                    "success": False,
                    "message": "No delivery dates could be generated.",
                }), 400

            price = float(product["price"] or 0)
            discount_percent = float(product["discount_percent"] or 0)
            final_price = round(price - (price * discount_percent / 100), 2)
            total_amount += final_price * quantity * len(delivery_dates)

            validated_items.append({
                "product_id": product_id,
                "quantity": quantity,
                "frequency_type": frequency_type,
                "interval_days": interval_days,
                "monthly_day": monthly_day,
                "next_delivery_date": delivery_dates[0],
            })

        cursor.execute("""
            INSERT INTO subscriptions
                (user_id, start_date, end_date, total_amount,
                 payment_status, subscription_status, delivery_slot)
            VALUES (%s, %s, %s, %s, 'PAID', 'ACTIVE', %s)
        """, (
            user_id,
            start_date,
            end_date,
            round(total_amount, 2),
            delivery_slot,
        ))
        subscription_id = cursor.lastrowid

        for item in validated_items:
            cursor.execute("""
                INSERT INTO subscription_items
                    (subscription_id, product_id, quantity, frequency_type,
                     interval_days, monthly_day, next_delivery_date, item_status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
            """, (
                subscription_id,
                item["product_id"],
                item["quantity"],
                item["frequency_type"],
                item["interval_days"],
                item["monthly_day"],
                item["next_delivery_date"],
            ))

        db.commit()
        generated_orders = process_due_subscriptions_for_user(user_id)

        return jsonify({
            "success": True,
            "message": "Smart Grocery Subscription created successfully.",
            "subscription_id": subscription_id,
            "total_amount": round(total_amount, 2),
            "payment_status": "PAID",
            "subscription_status": "ACTIVE",
            "delivery_slot": delivery_slot,
            "generated_order_ids": generated_orders,
        })

    except Exception as e:
        db.rollback()
        print("CREATE SUBSCRIPTION ERROR =", str(e))
        return jsonify({
            "success": False,
            "message": str(e),
        }), 500

    finally:
        cursor.close()
        db.close()


@app.route("/api/mobile/subscriptions/<int:user_id>", methods=["GET"])
def mobile_subscriptions(user_id):
    process_due_subscriptions_for_user(user_id)

    subscriptions = fetch_all("""
        SELECT
            subscription_id,
            start_date,
            end_date,
            total_amount,
            payment_status,
            subscription_status,
            delivery_slot,
            created_at
        FROM subscriptions
        WHERE user_id = %s
        ORDER BY subscription_id DESC
    """, (user_id,))

    return jsonify({
        "success": True,
        "subscriptions": subscriptions
    })


@app.route(
    "/api/mobile/subscriptions/<int:user_id>/<int:subscription_id>",
    methods=["GET"]
)
def mobile_subscription_details(user_id, subscription_id):
    process_due_subscriptions_for_user(user_id)

    subscription = fetch_one("""
        SELECT
            subscription_id,
            user_id,
            start_date,
            end_date,
            total_amount,
            payment_status,
            subscription_status,
            delivery_slot,
            created_at
        FROM subscriptions
        WHERE subscription_id = %s
          AND user_id = %s
        LIMIT 1
    """, (subscription_id, user_id))

    if not subscription:
        return jsonify({
            "success": False,
            "message": "Subscription not found."
        }), 404

    items = fetch_all("""
        SELECT
            si.subscription_item_id,
            si.product_id,
            si.quantity,
            si.frequency_type,
            si.interval_days,
            si.monthly_day,
            si.next_delivery_date,
            si.item_status,
            p.product_name,
            p.brand,
            p.unit,
            p.price,
            p.discount_percent
        FROM subscription_items si
        JOIN products p ON si.product_id = p.product_id
        WHERE si.subscription_id = %s
        ORDER BY si.subscription_item_id
    """, (subscription_id,))

    return jsonify({
        "success": True,
        "subscription": subscription,
        "items": items
    })


@app.route("/api/mobile/subscriptions/process/<int:user_id>", methods=["POST"])
def process_subscriptions_api(user_id):
    generated_orders = process_due_subscriptions_for_user(user_id)

    return jsonify({
        "success": True,
        "generated_order_ids": generated_orders,
        "generated_count": len(generated_orders)
    })


# =========================================================
# START SERVER
# =========================================================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
