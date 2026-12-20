import os
from azure.cosmos import CosmosClient
from products_seed import SEED_PRODUCTS

client = CosmosClient.from_connection_string(os.environ["COSMOS_CONNECTION_STRING"])
container = client.get_database_client("minishop").get_container_client("products")
for p in SEED_PRODUCTS:
    container.upsert_item(p)
    print("upserted", p["id"])