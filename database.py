import os
import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Optional
import pandas as pd
from sqlalchemy import create_engine, inspect, text

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///pulse_bi.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

IS_SQLITE = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if IS_SQLITE else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)


def init_db() -> None:
    """Create tables and safely migrate schema columns for owner and last_updated tracking."""
    pk_column = "id INTEGER PRIMARY KEY AUTOINCREMENT" if IS_SQLITE else "id SERIAL PRIMARY KEY"

    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS workspaces (
                workspace_id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                owner_name TEXT NOT NULL DEFAULT 'Not Provided',
                owner_contact TEXT NOT NULL DEFAULT '-',
                industry TEXT NOT NULL,
                monthly_profit_target REAL NOT NULL,
                created_at TEXT NOT NULL,
                last_updated TEXT NOT NULL
            )
        """))

        conn.execute(text(f"""
            CREATE TABLE IF NOT EXISTS transactions (
                {pk_column},
                workspace_id TEXT NOT NULL DEFAULT 'DEMO-STORE',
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
                grand_total REAL NOT NULL DEFAULT 0.0,
                net_profit REAL NOT NULL
            )
        """))

        inspector = inspect(engine)
        if "workspaces" in inspector.get_table_names():
            ws_cols = {col["name"] for col in inspector.get_columns("workspaces")}
            if "owner_name" not in ws_cols:
                conn.execute(text("ALTER TABLE workspaces ADD COLUMN owner_name TEXT NOT NULL DEFAULT 'Not Provided'"))
            if "owner_contact" not in ws_cols:
                conn.execute(text("ALTER TABLE workspaces ADD COLUMN owner_contact TEXT NOT NULL DEFAULT '-'"))
            if "last_updated" not in ws_cols:
                conn.execute(text("ALTER TABLE workspaces ADD COLUMN last_updated TEXT"))
                conn.execute(text("UPDATE workspaces SET last_updated = created_at WHERE last_updated IS NULL"))

        if "transactions" in inspector.get_table_names():
            tx_cols = {col["name"] for col in inspector.get_columns("transactions")}
            if "workspace_id" not in tx_cols:
                conn.execute(text("ALTER TABLE transactions ADD COLUMN workspace_id TEXT NOT NULL DEFAULT 'DEMO-STORE'"))
            if "grand_total" not in tx_cols:
                conn.execute(text("ALTER TABLE transactions ADD COLUMN grand_total REAL NOT NULL DEFAULT 0.0"))

        demo_exists = conn.execute(
            text("SELECT COUNT(*) FROM workspaces WHERE workspace_id = 'DEMO-STORE'")
        ).scalar()
        if demo_exists == 0:
            demo_created = (datetime.now() - timedelta(days=90)).isoformat()
            conn.execute(
                text("""
                    INSERT INTO workspaces (
                        workspace_id, business_name, owner_name, owner_contact,
                        industry, monthly_profit_target, created_at, last_updated
                    ) VALUES (
                        'DEMO-STORE', :name, 'PulseBI System', 'demo@pulsebi.app',
                        :industry, :target, :created_at, :last_updated
                    )
                """),
                {
                    "name": "Namma Fresh Mart (Sample Demo)",
                    "industry": "Retail & Supermarket",
                    "target": 450000.0,
                    "created_at": demo_created,
                    "last_updated": datetime.now().isoformat(),
                },
            )
            _seed_demo_data(conn, "DEMO-STORE")


def _seed_demo_data(conn, workspace_id: str) -> None:
    branches = ["Main City Branch", "North Express Store", "No Branch (Online)"]
    catalog = [
        ("Cold Pressed Groundnut Oil (1L)", "Groceries", 240.0, 175.0, 5.0),
        ("Artisanal Filter Coffee Powder (500g)", "Beverages", 380.0, 230.0, 5.0),
        ("Organic Millet Cookies Pack", "Snacks", 150.0, 85.0, 12.0),
        ("A2 Gir Cow Ghee (500ml)", "Dairy", 720.0, 540.0, 12.0),
        ("Protein Energy Bar Box", "Health Foods", 450.0, 280.0, 18.0),
    ]

    now = datetime.now()
    records = []
    for days_ago in range(60, -1, -1):
        current_date = now - timedelta(days=days_ago)
        for _ in range(random.randint(4, 9)):
            branch_name = random.choice(branches)
            item_name, category, price, cost, gst = random.choice(catalog)
            qty = random.randint(1, 3)
            gross_rev = round(price * qty, 2)
            gst_amt = round(gross_rev * (gst / 100.0), 2)
            grand_tot = round(gross_rev + gst_amt, 2)
            net_profit = round((price - cost) * qty, 2)
            tx_time = current_date.replace(
                hour=random.randint(9, 21),
                minute=random.randint(0, 59),
                second=random.randint(0, 59),
            )
            records.append({
                "workspace_id": workspace_id,
                "invoice_id": f"DEMO-{tx_time.strftime('%Y%m%d')}-{random.randint(1000, 9999)}",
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
                "grand_total": grand_tot,
                "net_profit": net_profit,
            })

    conn.execute(
        text("""
            INSERT INTO transactions (
                workspace_id, invoice_id, timestamp, branch, item_name, category,
                quantity, unit_price, unit_cost, gst_percent,
                gross_revenue, gst_amount, grand_total, net_profit
            ) VALUES (
                :workspace_id, :invoice_id, :timestamp, :branch, :item_name, :category,
                :quantity, :unit_price, :unit_cost, :gst_percent,
                :gross_revenue, :gst_amount, :grand_total, :net_profit
            )
        """),
        records,
    )


def create_workspace(
    business_name: str,
    owner_name: str,
    owner_contact: str,
    industry: str,
    monthly_target: float,
) -> Dict:
    ws_id = f"DB-{uuid.uuid4().hex[:6].upper()}"
    now_ts = datetime.now().isoformat()
    clean_owner = owner_name.strip() if owner_name.strip() else "Not Provided"
    clean_contact = owner_contact.strip() if owner_contact.strip() else "-"

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO workspaces (
                    workspace_id, business_name, owner_name, owner_contact,
                    industry, monthly_profit_target, created_at, last_updated
                ) VALUES (
                    :ws_id, :name, :owner_name, :owner_contact,
                    :industry, :target, :created_at, :last_updated
                )
            """),
            {
                "ws_id": ws_id,
                "name": business_name.strip(),
                "owner_name": clean_owner,
                "owner_contact": clean_contact,
                "industry": industry,
                "target": float(monthly_target),
                "created_at": now_ts,
                "last_updated": now_ts,
            },
        )

    return {
        "workspace_id": ws_id,
        "business_name": business_name.strip(),
        "owner_name": clean_owner,
        "owner_contact": clean_contact,
        "industry": industry,
        "monthly_profit_target": float(monthly_target),
        "created_at": now_ts,
        "last_updated": now_ts,
    }


def get_workspace(workspace_id: str) -> Optional[Dict]:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT * FROM workspaces WHERE workspace_id = :ws_id"),
            {"ws_id": workspace_id.strip().upper()},
        ).mappings().first()
        if not row:
            return None
        data = dict(row)
        if not data.get("last_updated"):
            data["last_updated"] = data["created_at"]
        return data


def get_all_workspaces_summary() -> pd.DataFrame:
    """Return every created business database with timestamps, bill counts, sales, and profit."""
    query = text("""
        SELECT
            w.workspace_id,
            w.business_name,
            w.owner_name,
            w.owner_contact,
            w.industry,
            w.monthly_profit_target,
            w.created_at,
            COALESCE(w.last_updated, w.created_at) AS last_updated,
            COUNT(t.id) AS total_bills,
            COALESCE(SUM(t.grand_total), 0) AS total_grand_sales,
            COALESCE(SUM(t.net_profit), 0) AS total_net_profit
        FROM workspaces w
        LEFT JOIN transactions t ON w.workspace_id = t.workspace_id
        GROUP BY
            w.workspace_id, w.business_name, w.owner_name, w.owner_contact,
            w.industry, w.monthly_profit_target, w.created_at, w.last_updated
        ORDER BY w.created_at DESC
    """)
    with engine.connect() as conn:
        return pd.read_sql_query(query, conn)


def update_workspace(
    workspace_id: str,
    business_name: str,
    industry: str,
    monthly_target: float,
    owner_name: Optional[str] = None,
    owner_contact: Optional[str] = None,
) -> None:
    now_ts = datetime.now().isoformat()
    with engine.begin() as conn:
        if owner_name is not None and owner_contact is not None:
            conn.execute(
                text("""
                    UPDATE workspaces
                    SET business_name = :name,
                        owner_name = :owner_name,
                        owner_contact = :owner_contact,
                        industry = :industry,
                        monthly_profit_target = :target,
                        last_updated = :last_updated
                    WHERE workspace_id = :ws_id
                """),
                {
                    "ws_id": workspace_id,
                    "name": business_name.strip(),
                    "owner_name": owner_name.strip() if owner_name.strip() else "Not Provided",
                    "owner_contact": owner_contact.strip() if owner_contact.strip() else "-",
                    "industry": industry,
                    "target": float(monthly_target),
                    "last_updated": now_ts,
                },
            )
        else:
            conn.execute(
                text("""
                    UPDATE workspaces
                    SET business_name = :name,
                        industry = :industry,
                        monthly_profit_target = :target,
                        last_updated = :last_updated
                    WHERE workspace_id = :ws_id
                """),
                {
                    "ws_id": workspace_id,
                    "name": business_name.strip(),
                    "industry": industry,
                    "target": float(monthly_target),
                    "last_updated": now_ts,
                },
            )


def clear_workspace_transactions(workspace_id: str) -> None:
    clean_id = workspace_id.strip().upper()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM transactions WHERE workspace_id = :ws_id"), {"ws_id": clean_id})
        conn.execute(
            text("UPDATE workspaces SET last_updated = :ts WHERE workspace_id = :ws_id"),
            {"ts": datetime.now().isoformat(), "ws_id": clean_id},
        )


def delete_workspace(workspace_id: str) -> bool:
    clean_id = workspace_id.strip().upper()
    if clean_id == "DEMO-STORE":
        return False
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM transactions WHERE workspace_id = :ws_id"), {"ws_id": clean_id})
        conn.execute(text("DELETE FROM workspaces WHERE workspace_id = :ws_id"), {"ws_id": clean_id})
    return True


def insert_pos_transaction(
    workspace_id: str,
    invoice_id: str,
    branch: str,
    item_name: str,
    category: str,
    quantity: int,
    unit_price: float,
    unit_cost: float,
    gst_percent: float = 5.0,
    timestamp: Optional[str] = None,
) -> Dict:
    ts = timestamp or datetime.now().isoformat()
    clean_branch = branch.strip() if branch and branch.strip() else "No Branch (Main Store)"
    gross_revenue = round(unit_price * quantity, 2)
    gst_amount = round(gross_revenue * (gst_percent / 100.0), 2)
    grand_total = round(gross_revenue + gst_amount, 2)
    net_profit = round((unit_price - unit_cost) * quantity, 2)

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO transactions (
                    workspace_id, invoice_id, timestamp, branch, item_name, category,
                    quantity, unit_price, unit_cost, gst_percent,
                    gross_revenue, gst_amount, grand_total, net_profit
                ) VALUES (
                    :workspace_id, :invoice_id, :timestamp, :branch, :item_name, :category,
                    :quantity, :unit_price, :unit_cost, :gst_percent,
                    :gross_revenue, :gst_amount, :grand_total, :net_profit
                )
            """),
            {
                "workspace_id": workspace_id,
                "invoice_id": invoice_id,
                "timestamp": ts,
                "branch": clean_branch,
                "item_name": item_name.strip(),
                "category": category,
                "quantity": quantity,
                "unit_price": unit_price,
                "unit_cost": unit_cost,
                "gst_percent": gst_percent,
                "gross_revenue": gross_revenue,
                "gst_amount": gst_amount,
                "grand_total": grand_total,
                "net_profit": net_profit,
            },
        )
        conn.execute(
            text("UPDATE workspaces SET last_updated = :ts WHERE workspace_id = :ws_id"),
            {"ts": datetime.now().isoformat(), "ws_id": workspace_id},
        )

    return {
        "workspace_id": workspace_id,
        "invoice_id": invoice_id,
        "branch": clean_branch,
        "item_name": item_name.strip(),
        "gross_revenue": gross_revenue,
        "gst_amount": gst_amount,
        "grand_total": grand_total,
        "net_profit": net_profit,
        "timestamp": ts,
    }


def load_workspace_transactions(workspace_id: str) -> pd.DataFrame:
    with engine.connect() as conn:
        df = pd.read_sql_query(
            text("SELECT * FROM transactions WHERE workspace_id = :ws_id ORDER BY timestamp DESC"),
            conn,
            params={"ws_id": workspace_id},
        )
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"], format="ISO8601")
        df["grand_total"] = df.apply(
            lambda r: r["grand_total"] if r["grand_total"] > 0 else round(r["gross_revenue"] + r["gst_amount"], 2),
            axis=1,
        )
    return df