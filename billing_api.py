from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from database import init_db, insert_pos_transaction

app = FastAPI(title="PulseBI Automated POS Webhook API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class BillLineItem(BaseModel):
    item_name: str
    category: str
    quantity: int = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)
    unit_cost: float = Field(..., ge=0)
    gst_percent: float = Field(default=5.0, ge=0, le=28)


class POSWebhookPayload(BaseModel):
    invoice_id: Optional[str] = None
    branch: str
    timestamp: Optional[str] = None
    items: List[BillLineItem]


@app.on_event("startup")
def startup_event():
    init_db()


@app.get("/")
@app.get("/health")
def health_check():
    return {"status": "online", "service": "PulseBI Automated Billing Engine"}


@app.post("/webhook/pos", status_code=201)
def receive_pos_bill(payload: POSWebhookPayload):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Invoice must contain at least one item.")
    inv_id = payload.invoice_id or f"POS-{uuid.uuid4().hex[:8].upper()}"
    total_profit = 0.0
    total_revenue = 0.0

    for item in payload.items:
        record = insert_pos_transaction(
            invoice_id=inv_id, branch=payload.branch, item_name=item.item_name,
            category=item.category, quantity=item.quantity, unit_price=item.unit_price,
            unit_cost=item.unit_cost, gst_percent=item.gst_percent, timestamp=payload.timestamp,
        )
        total_profit += record["net_profit"]
        total_revenue += record["gross_revenue"]

    return {
        "message": "Bill synced directly to PulseBI database",
        "invoice_id": inv_id,
        "branch": payload.branch,
        "total_revenue": round(total_revenue, 2),
        "total_net_profit": round(total_profit, 2),
        "items_processed": len(payload.items),
    }
