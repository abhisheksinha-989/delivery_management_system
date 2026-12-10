import sqlite3
from typing import Any

from app.schemas import ShipmentCreate, ShipmentUpdate  # type: ignore


class Database:
    def __init__(self):
        # Make connection with database
        self.conn = sqlite3.connect("sqlite.db", check_same_thread=False)
        # Get cursor to execute queries and fetch data
        self.cur = self.conn.cursor()
        # Create table if not exists
        self.create_table()
        

    def create_table(self):
        # Create a table with columns
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS shipment (
                id INTEGER PRIMARY KEY,
                content TEXT,
                weight REAL,
                destination INTEGER,
                status TEXT
            )
        """)

    def create(self, shipment: ShipmentCreate) -> int:
        self.cur.execute("SELECT MAX(id) FROM shipment")
        result = self.cur.fetchone()

        # MAX(id) is None when the table is empty
        new_id = (result[0] or 12700) + 1

        self.cur.execute(
            """
            INSERT INTO shipment (id, content, weight, destination, status)
            VALUES (:id, :content, :weight, :destination, :status)
            """,
            {"id": new_id, **shipment.model_dump(), "status": "placed"},
        )
        self.conn.commit()
        return new_id

    def get(self, id: int) -> dict[str, Any] | None:
        self.cur.execute(
            """
            SELECT id, content, weight, destination, status FROM shipment
            WHERE id = ?
            """,
            (id,),
        )
        row = self.cur.fetchone()

        if row is None:
            return None

        keys = ("id", "content", "weight", "destination", "status")
        return dict(zip(keys, row))

    def update(self, id: int, shipment: ShipmentUpdate) -> dict[str, Any]:
        self.cur.execute(
            """
            UPDATE shipment SET status = :status
            WHERE id = :id
        """,
            {"id": id, **shipment.model_dump()},
        )
        self.conn.commit()

        result = self.get(id)
        if result is None:
            raise ValueError(f"Shipment {id} not found")

        return result

    def delete(self, id: int):
        self.cur.execute(
            """
            DELETE FROM shipment
            WHERE id = ?
        """,
            (id,),
        )
        self.conn.commit()

    def close(self):
        print("...connection closed")
        self.conn.close()