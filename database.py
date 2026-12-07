import os
import random
from datetime import datetime, timedelta
from typing import Dict, Optional
import pandas as pd
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///pulse_bi.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

IS_SQLITE = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if IS_SQLITE else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)


def init_db() -> None:
    pk_column = "id INTEGER PRIMARY KEY AUTOINCREMENT" if IS_SQLITE else "id SERIAL PRIMARY KEY"
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS business_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                business_name TEXT NOT NULL,
                industry TEXT NOT NULL,
                monthly_profit_target REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS transactions (
                {pk_column},
                invoice_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                branch TEXT NOT NULL,
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                unit_cost REAL NOT NULL,
                gst_percent REAL NOT NULL,
                gross_revenue REAL NOT NULL,
                gst_amount REAL NOT NULL,
                net_profit REAL NOT NULL
            )
        """))

        if conn.execute(text("SELECT COUNT(*) FROM business_profile")).scalar() == 0:
            conn.execute(
                text("""
                    INSERT INTO business_profile (id, business_name, industry, monthly_profit_target, updated_at)
                    VALUES (1, :name, :industry, :target, :updated_at)
                """),
                {
                    "name": "Namma Fresh Mart & Cafe",
                    "industry": "Retail & Supermarket",
                    "target": 450000.0,
                    "updated_at": datetime.now().isoformat(),
                },
            )

        if conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar() == 0:
            _seed_initial_data(conn)


def _seed_initial_data(conn) -> None:
    branches = [
        ("Bengaluru - Indiranagar", 1.25),
        ("Mumbai - Bandra West", 1.15),
        ("Hyderabad - Jubilee Hills", 0.90),
    ]
    catalog = [
        ("Cold Pressed Groundnut Oil (1L)", "Groceries", 240.0, 175.0, 5.0),
        ("Artisanal Filter Coffee Powder (500g)", "Beverages", 380.0, 230.0, 5.0),
        ("Organic Millet Cookies Pack", "Snacks", 150.0, 85.0, 12.0),
        ("Alphonso Mango Smoothie", "Cafe Menu", 190.0, 75.0, 5.0),
        ("A2 Gir Cow Ghee (500ml)", "Dairy", 720.0, 540.0, 12.0),
        ("Protein Energy Bar Box", "Health Foods", 450.0, 280.0, 18.0),
        ("Sourdough Multigrain Loaf", "Bakery", 160.0, 82.0, 5.0),
    ]

    now = datetime.now()
    records = []
    for days_ago in range(180, -1, -1):
        current_date = now - timedelta(days=days_ago)
        daily_tx_count = random.randint(10, 18) if current_date.weekday() >= 5 else random.randint(6, 12)
        for _ in range(daily_tx_count):
            branch_name = random.choices([b[0] for b in branches], weights=[b[1] for b in branches], k=1)[0]
            item_name, category, price, cost, gst = random.choice(catalog)
            qty = random.randint(1, 4)
            gross_rev = round(price * qty, 2)
            gst_amt = round(gross_rev * (gst / 100.0), 2)
            net_profit = round((price - cost) * qty, 2)
            tx_time = current_date.replace(
                hour=random.randint(9, 21),
                minute=random.randint(0, 59),
                second=random.randint(0, 59),
            )
            records.append({
                "invoice_id": f"INV-{tx_time.strftime('%Y%m%d')}-{random.randint(1000, 9999)}",
                "timestamp": tx_time.isoformat(),
                "branch": branch_name,
                "item_name": item_name,
                "category": category,
                "quantity": qty,
                "unit_price": price,
                "unit_cost": cost,
                "gst_percent": gst,
                "gross_revenue": gross_rev,
                "gst_amount": gst_amt,
                "net_profit": net_profit,
            })

    conn.execute(
        text("""
            INSERT INTO transactions (
                invoice_id, timestamp, branch, item_name, category,
                quantity, unit_price, unit_cost, gst_percent,
                gross_revenue, gst_amount, net_profit
            ) VALUES (
                :invoice_id, :timestamp, :branch, :item_name, :category,
                :quantity, :unit_price, :unit_cost, :gst_percent,
                :gross_revenue, :gst_amount, :net_profit
            )
        """),
        records,
    )


def get_business_profile() -> Dict:
    with engine.connect() as conn:
        row = conn.execute(text("SELECT * FROM business_profile WHERE id = 1")).mappings().first()
        return dict(row)


def update_business_profile(business_name: str, industry: str, monthly_target: float) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("""
                UPDATE business_profile
                SET business_name = :name, industry = :industry,
                    monthly_profit_target = :target, updated_at = :updated_at
                WHERE id = 1
            """),
            {"name": business_name, "industry": industry, "target": monthly_target, "updated_at": datetime.now().isoformat()},
        )


def insert_pos_transaction(
    invoice_id: str, branch: str, item_name: str, category: str,
    quantity: int, unit_price: float, unit_cost: float,
    gst_percent: float = 5.0, timestamp: Optional[str] = None,
) -> Dict:
    ts = timestamp or datetime.now().isoformat()
    gross_revenue = round(unit_price * quantity, 2)
    gst_amount = round(gross_revenue * (gst_percent / 100.0), 2)
    net_profit = round((unit_price - unit_cost) * quantity, 2)

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO transactions (
                    invoice_id, timestamp, branch, item_name, category,
                    quantity, unit_price, unit_cost, gst_percent,
                    gross_revenue, gst_amount, net_profit
                ) VALUES (
                    :invoice_id, :timestamp, :branch, :item_name, :category,
                    :quantity, :unit_price, :unit_cost, :gst_percent,
                    :gross_revenue, :gst_amount, :net_profit
                )
            """),
            {
                "invoice_id": invoice_id, "timestamp": ts, "branch": branch,
                "item_name": item_name, "category": category, "quantity": quantity,
                "unit_price": unit_price, "unit_cost": unit_cost, "gst_percent": gst_percent,
                "gross_revenue": gross_revenue, "gst_amount": gst_amount, "net_profit": net_profit,
            },
        )
    return {
        "invoice_id": invoice_id, "branch": branch, "item_name": item_name,
        "gross_revenue": gross_revenue, "gst_amount": gst_amount,
        "net_profit": net_profit, "timestamp": ts,
    }


def load_all_transactions() -> pd.DataFrame:
    df = pd.read_sql_query(text("SELECT * FROM transactions ORDER BY timestamp DESC"), engine)
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
    return df
