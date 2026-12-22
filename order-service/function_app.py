import json
import logging
import os
import uuid
from datetime import datetime, timezone

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

_memory_orders = []   # local fallback when Cosmos is not configured
_container = None


def get_container():
    global _container
    conn = os.getenv("COSMOS_CONNECTION_STRING")
    if _container is None and conn:
        from azure.cosmos import CosmosClient
        client = CosmosClient.from_connection_string(conn)
        _container = client.get_database_client("minishop").get_container_client("orders")
    return _container


def now():
    return datetime.now(timezone.utc).isoformat()


def reply(data, status=200):
    return func.HttpResponse(json.dumps(data), status_code=status, mimetype="application/json")


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return reply({"status": "ok", "backend": "cosmos" if get_container() else "memory"})


@app.route(route="orders", methods=["GET", "POST"])
def orders(req: func.HttpRequest) -> func.HttpResponse:
    c = get_container()

    if req.method == "POST":
        try:
            body = req.get_json()
        except ValueError:
            return reply({"error": "invalid JSON"}, 400)
        if not body.get("customerId") or not body.get("items"):
            return reply({"error": "customerId and items are required"}, 400)
        order = {
            "id": str(uuid.uuid4()),
            "customerId": body["customerId"].strip().lower(),
            "items": body["items"],
            "total": round(sum(i["price"] * i["qty"] for i in body["items"]), 2),
            "status": "PENDING",
            "createdAt": now(),
        }
        if c:
            c.create_item(order)
        else:
            _memory_orders.append(order)
        logging.info("Order %s created for %s", order["id"], order["customerId"])
        return reply(order, 201)

    customer = (req.params.get("customerId") or "").strip().lower()
    if not customer:
        return reply({"error": "customerId query parameter required"}, 400)
    if c:
        items = list(c.query_items(
            "SELECT * FROM c WHERE c.customerId = @cid ORDER BY c.createdAt DESC",
            parameters=[{"name": "@cid", "value": customer}],
            partition_key=customer))
    else:
        items = [o for o in _memory_orders if o["customerId"] == customer]
    return reply(items)


@app.timer_trigger(schedule="0 */1 * * * *", arg_name="timer", run_on_startup=False)
def fulfil_orders(timer: func.TimerRequest) -> None:
    """Every minute, move PENDING orders to FULFILLED (async, decoupled processing)."""
    c = get_container()
    if c:
        pending = list(c.query_items("SELECT * FROM c WHERE c.status = 'PENDING'",
                                     enable_cross_partition_query=True))
    else:
        pending = [o for o in _memory_orders if o["status"] == "PENDING"]
    for o in pending:
        o["status"] = "FULFILLED"
        o["fulfilledAt"] = now()
        if c:
            c.upsert_item(o)
    logging.info("Fulfilled %d order(s)", len(pending))