from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import uuid
from database import get_workspace, init_db, insert_pos_transaction

app = FastAPI(
    title="PulseBI Automated POS Webhook API",
    description="Captures live invoices into a specific business database workspace.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class BillLineItem(BaseModel):
    item_name: str
    category: str = Field(default="General")
    quantity: int = Field(..., gt=0)
    unit_price: float = Field(..., gt=0)
    unit_cost: float = Field(..., ge=0)
    gst_percent: float = Field(default=5.0, ge=0, le=28)


class POSWebhookPayload(BaseModel):
    workspace_id: str = Field(default="DEMO-STORE", description="Target Business Database ID (e.g. DB-A1B2C3)")
    invoice_id: Optional[str] = None
    branch: Optional[str] = Field(default=None, description="Branch name or omit if single-store/no branch")
    timestamp: Optional[str] = None
    items: List[BillLineItem]


@app.on_event("startup")
def startup_event():
    init_db()


@app.get("/")
@app.get("/health")
def health_check():
    return {"status": "online", "service": "PulseBI Multi-Tenant Billing Engine"}


@app.post("/webhook/pos", status_code=201)
def receive_pos_bill(payload: POSWebhookPayload):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Invoice must contain at least one item.")

    ws = get_workspace(payload.workspace_id)
    if not ws:
        raise HTTPException(status_code=404, detail=f"Database '{payload.workspace_id}' not found.")

    inv_id = payload.invoice_id or f"POS-{uuid.uuid4().hex[:8].upper()}"
    branch_label = payload.branch.strip() if payload.branch and payload.branch.strip() else "No Branch (Main Store)"

    total_subtotal = 0.0
    total_gst = 0.0
    total_grand = 0.0
    total_profit = 0.0

    for item in payload.items:
        record = insert_pos_transaction(
            workspace_id=ws["workspace_id"],
            invoice_id=inv_id,
            branch=branch_label,
            item_name=item.item_name,
            category=item.category,
            quantity=item.quantity,
            unit_price=item.unit_price,
            unit_cost=item.unit_cost,
            gst_percent=item.gst_percent,
            timestamp=payload.timestamp,
        )
        total_subtotal += record["gross_revenue"]
        total_gst += record["gst_amount"]
        total_grand += record["grand_total"]
        total_profit += record["net_profit"]

    return {
        "message": f"Bill synced to {ws['business_name']} ({ws['workspace_id']})",
        "workspace_id": ws["workspace_id"],
        "invoice_id": inv_id,
        "branch": branch_label,
        "subtotal": round(total_subtotal, 2),
        "gst_amount": round(total_gst, 2),
        "grand_total": round(total_grand, 2),
        "total_net_profit": round(total_profit, 2),
        "items_processed": len(payload.items),
    }