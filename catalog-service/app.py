import os

# Telemetry must be configured before Flask is imported
if os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor()

from flask import Flask, jsonify, request
from products_seed import SEED_PRODUCTS

app = Flask(__name__)
_container = None


def get_container():
    """Return the Cosmos container, or None to use in-memory data."""
    global _container
    conn = os.getenv("COSMOS_CONNECTION_STRING")
    if _container is None and conn:
        from azure.cosmos import CosmosClient
        client = CosmosClient.from_connection_string(conn)
        _container = client.get_database_client("minishop").get_container_client("products")
    return _container


def load_products():
    c = get_container()
    if c is None:
        return SEED_PRODUCTS
    query = "SELECT c.id, c.category, c.name, c.price, c.stock, c.icon, c.description FROM c"
    return list(c.query_items(query, enable_cross_partition_query=True))

@app.route("/")
def index():
    return jsonify(status="ok", service="catalog")

@app.get("/api/health")
def health():
    return jsonify(status="ok", backend="cosmos" if get_container() else "memory")


@app.get("/api/products")
def list_products():
    items = load_products()
    category = request.args.get("category")
    if category:
        items = [p for p in items if p["category"] == category]
    return jsonify(sorted(items, key=lambda p: p["id"]))


@app.get("/api/products/<product_id>")
def get_product(product_id):
    for p in load_products():
        if p["id"] == product_id:
            return jsonify(p)
    return jsonify(error="not found"), 404


if __name__ == "__main__":
    app.run(port=5001, debug=True)