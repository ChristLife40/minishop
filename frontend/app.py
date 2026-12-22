import os
import traceback

if os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor()

import requests
from flask import Flask, flash, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")

CATALOG_URL = os.getenv("CATALOG_URL", "http://localhost:5001").rstrip("/")
ORDER_URL = os.getenv("ORDER_URL", "http://localhost:7071/api").rstrip("/")
ORDER_KEY = os.getenv("ORDER_FUNCTION_KEY", "")
HEADERS = {"x-functions-key": ORDER_KEY} if ORDER_KEY else {}
VERSION = "v5"


def fetch_products():
    r = requests.get(f"{CATALOG_URL}/api/products", timeout=5)
    r.raise_for_status()
    return r.json()


@app.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/")
def index():
    try:
        products = fetch_products()
    except requests.RequestException:
        flash("Catalog service unavailable. Try again shortly.")
        products = []
    return render_template("index.html", products=products)


@app.post("/cart/add/<pid>")
def add_to_cart(pid):
    cart = session.get("cart", {})
    cart[pid] = cart.get(pid, 0) + 1
    session["cart"] = cart
    return redirect(url_for("index"))


@app.get("/cart")
def cart():
    try:
        catalog = {p["id"]: p for p in fetch_products()}
    except requests.RequestException:
        flash("Catalog service unavailable. Try again shortly.")
        return redirect(url_for("index"))
    lines = [{"product": catalog[pid], "qty": q, "subtotal": round(catalog[pid]["price"] * q, 2)}
             for pid, q in session.get("cart", {}).items() if pid in catalog]
    total = round(sum(l["subtotal"] for l in lines), 2)
    return render_template("cart.html", lines=lines, total=total)


@app.post("/checkout")
def checkout():
    email = request.form["email"].strip().lower()
    try:
        catalog = {p["id"]: p for p in fetch_products()}
    except requests.RequestException:
        flash("Catalog service unavailable. Try again shortly.")
        return redirect(url_for("cart"))
    items = [{"productId": pid, "name": catalog[pid]["name"], "qty": q, "price": catalog[pid]["price"]}
             for pid, q in session.get("cart", {}).items() if pid in catalog]
    if not items:
        flash("Your cart is empty.")
        return redirect(url_for("index"))
    try:
        r = requests.post(f"{ORDER_URL}/orders", json={"customerId": email, "items": items},
                          headers=HEADERS, timeout=10)
        r.raise_for_status()
    except requests.RequestException as e:
        app.logger.exception("Order creation failed: %s", e)
        flash("Order service error. Your cart is kept; try again.")
        return redirect(url_for("cart"))
    session["cart"] = {}
    flash("Order placed! It is processed asynchronously.")
    return redirect(url_for("orders", customer=email))


@app.get("/orders")
def orders():
    customer = request.args.get("customer", "").strip().lower()
    data = []
    if customer:
        try:
            r = requests.get(f"{ORDER_URL}/orders", params={"customerId": customer},
                             headers=HEADERS, timeout=10)
            r.raise_for_status()
            data = r.json()
        except requests.RequestException as e:
            app.logger.exception("Order lookup failed: %s", e)
            flash("Order service error. Check the logs.")
    return render_template("orders.html", orders=data, customer=customer)


# DEBUG ONLY: shows the real traceback in the browser. Remove after the lab works.
@app.errorhandler(Exception)
def handle_error(e):
    tb = traceback.format_exc()
    app.logger.error("Unhandled: %s", tb)
    return f"<pre>{tb}</pre>", 500


if __name__ == "__main__":
    app.run(port=5000, debug=True)