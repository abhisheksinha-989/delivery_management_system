"""Fill an empty FastShip database with clean demo data.

Run from the project root while uvicorn, Redis and Postgres are up:
    python seed.py
"""
import asyncio

import httpx
from redis import Redis
from sqlalchemy import text

from app.config import db_settings
from app.database.session import engine
from app.utils import generate_url_safe_token

PASSWORD = "password123"  # local demo accounts only

SELLERS = [
    {"name": "Rainforest", "email": "rainforest@example.com", "address": "MG Road", "zip_code": 11001},
    {"name": "Clockwork", "email": "clockwork@example.com", "address": "Park Street", "zip_code": 11002},
]
PARTNERS = [
    {"name": "Swift", "email": "swift@example.com",
     "serviceable_zip_codes": [11001, 11002, 11003, 11004], "max_handling_capacity": 20},
    {"name": "Falcon", "email": "falcon@example.com",
     "serviceable_zip_codes": [11005, 11006, 11007, 11008], "max_handling_capacity": 20},
]
# seller, content, weight, destination, tags, final status
SHIPMENTS = [
    (0, "power bank", 0.4, 11003, ["standard"], "placed"),
    (0, "mechanical keyboard", 1.2, 11006, ["fragile"], "in_transit"),
    (0, "study table", 22, 11002, ["heavy"], "out_for_delivery"),
    (1, "wall clock", 1.5, 11007, ["fragile", "gift"], "delivered"),
    (1, "passport cover", 0.2, 11004, ["documents"], "delivered"),
    (1, "usb cable", 0.1, 11008, ["express"], "cancelled"),
]
STEPS = ["in_transit", "out_for_delivery", "delivered"]

api = httpx.Client(base_url="http://localhost:8000", timeout=30)
codes = Redis(host=db_settings.REDIS_HOST, port=db_settings.REDIS_PORT,
              password=db_settings.REDIS_PASSWORD, db=1, decode_responses=True)


def call(method: str, url: str, **kwargs):
    response = api.request(method, url, **kwargs)
    if response.is_error:
        raise SystemExit(f"{method} {url} -> {response.status_code}: {response.text}")
    return response.json()


def auth(role: str, email: str) -> dict:
    token = call("POST", f"/{role}/token", data={"username": email, "password": PASSWORD})
    return {"Authorization": f"Bearer {token['access_token']}"}


async def verify_all():
    async with engine.begin() as connection:
        for table in ("seller", "delivery_partner"):
            await connection.execute(text(f"UPDATE {table} SET email_verified = true"))
    await engine.dispose()


def main():
    for seller in SELLERS:
        call("POST", "/seller/signup", json={**seller, "password": PASSWORD})
    for partner in PARTNERS:
        call("POST", "/partner/signup", json={**partner, "password": PASSWORD})
    asyncio.run(verify_all())

    sellers = [auth("seller", s["email"]) for s in SELLERS]
    partners = [auth("partner", p["email"]) for p in PARTNERS]

    for number, (who, content, weight, destination, tags, final) in enumerate(SHIPMENTS, 1):
        shipment = call("POST", "/shipment/", headers=sellers[who], json={
            "content": content, "weight": weight, "destination": destination,
            "client_contact_email": f"customer{number}@example.com",
        })
        id = shipment["id"]

        for tag in tags:
            call("POST", "/shipment/tag", headers=sellers[who], params={"id": id, "tag": tag})

        if final == "cancelled":
            call("POST", "/shipment/cancel", headers=sellers[who], params={"id": id})
        elif final in STEPS:
            partner = partners[0 if destination in PARTNERS[0]["serviceable_zip_codes"] else 1]
            for status in STEPS[: STEPS.index(final) + 1]:
                update = {"status": status, "location": destination}
                if status == "delivered":
                    update["verification_code"] = int(codes.get(f"code:{id}"))
                call("PATCH", "/shipment/", headers=partner, params={"id": id}, json=update)

        if final == "delivered":
            token = generate_url_safe_token({"id": id}, salt="review")
            call("POST", "/shipment/review", params={"token": token},
                 data={"rating": 5, "comment": "Arrived on time"})

        print(f"{content}: {final}")


if __name__ == "__main__":
    main()