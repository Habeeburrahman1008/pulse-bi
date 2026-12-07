import os
import uuid
from datetime import datetime, timedelta
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from database import (
    create_workspace,
    get_workspace,
    init_db,
    insert_pos_transaction,
    load_workspace_transactions,
    update_workspace,
)

init_db()
st.set_page_config(
    page_title="PulseBI | Automated Business Growth & Profit Tracker",
    page_icon="📈",
    layout="wide",
)

API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000")

st.markdown("""
    <style>
    .strategy-box {
        background-color: #f0fdf4;
        border: 1px solid #bbf7d0;
        padding: 16px;
        border-radius: 8px;
        margin-bottom: 12px;
        color: #14532d;
    }
    .bill-blueprint {
        background-color: #f8fafc;
        border: 1.5px dashed #0f766e;
        padding: 14px;
        border-radius: 8px;
        margin-top: 8px;
        margin-bottom: 10px;
        color: #0f172a;
        font-size: 0.92rem;
    }
    </style>
""", unsafe_allow_html=True)

INDUSTRIES = [
    "Retail & Supermarket",
    "Cafe & Restaurant",
    "Pharmacy & Healthcare",
    "Electronics & Gadgets",
    "Fashion & Apparel",
    "Wholesale & Distribution",
    "Service & Agency",
    "Other Commercial Business",
]

# Resolve active database workspace from URL query param (?db=DB-XXXXXX) or session state
if "active_workspace_id" not in st.session_state:
    url_db = st.query_params.get("db", "")
    if url_db and get_workspace(url_db):
        st.session_state["active_workspace_id"] = url_db.strip().upper()
    else:
        st.session_state["active_workspace_id"] = None

active_ws_id = st.session_state["active_workspace_id"]
workspace = get_workspace(active_ws_id) if active_ws_id else None

# =====================================================================
# PUBLIC ONBOARDING SCREEN: CREATE A NEW DATABASE OR OPEN EXISTING ONE
# =====================================================================
if workspace is None:
    st.title("📈 PulseBI — Automated Profit & Growth Tracker")
    st.markdown(
        "Set up your dedicated business database in seconds. Once created, your database starts **fresh from today's date** "
        "and automatically calculates daily profits, GST, branch performance, and weekly reports."
    )

    col_new, col_existing = st.columns([3, 2], gap="large")

    with col_new:
        st.subheader("🆕 Create Your Business Database")
        with st.form("create_db_form"):
            new_b_name = st.text_input("1. Enter Your Business Name *", placeholder="e.g., Rahman Supermart")
            new_b_industry = st.selectbox("2. Select Business Type / Industry *", INDUSTRIES)
            new_b_target = st.number_input(
                "3. Monthly Net Profit Target (₹) *",
                min_value=1000.0,
                value=100000.0,
                step=10000.0,
            )
            create_clicked = st.form_submit_button(
                "🚀 Create Database & Start Tracking from Today",
                type="primary",
                use_container_width=True,
            )

            if create_clicked:
                if not new_b_name.strip():
                    st.error("Please enter your Business Name before creating the database.")
                else:
                    created = create_workspace(new_b_name, new_b_industry, new_b_target)
                    st.session_state["active_workspace_id"] = created["workspace_id"]
                    st.query_params["db"] = created["workspace_id"]
                    st.rerun()

    with col_existing:
        st.subheader("🔑 Open Existing Database")
        with st.form("open_existing_form"):
            lookup_id = st.text_input("Enter Your Database ID", placeholder="e.g., DB-A1B2C3")
            if st.form_submit_button("Open My Database", use_container_width=True):
                found = get_workspace(lookup_id)
                if found:
                    st.session_state["active_workspace_id"] = found["workspace_id"]
                    st.query_params["db"] = found["workspace_id"]
                    st.rerun()
                else:
                    st.error("Database ID not found. Please check the code or create a new database.")

        st.divider()
        st.caption("Just exploring the platform? Preview sample multi-branch charts:")
        if st.button("👀 Launch Interactive Sample Demo", use_container_width=True):
            st.session_state["active_workspace_id"] = "DEMO-STORE"
            st.query_params["db"] = "DEMO-STORE"
            st.rerun()

    st.stop()

# =====================================================================
# ACTIVE DATABASE WORKSPACE LOADED
# =====================================================================
created_dt = datetime.fromisoformat(workspace["created_at"])
df = load_workspace_transactions(workspace["workspace_id"])

# =====================================================================
# SIDEBAR: BUSINESS PROFILE, SWITCH/CREATE DB & LIVE POS BILLING
# =====================================================================
with st.sidebar:
    st.header("🗄️ Active Database")
    st.success(
        f"**ID:** `{workspace['workspace_id']}`\n\n"
        f"**Created On:** {created_dt.strftime('%d %b %Y, %I:%M %p')}"
    )
    if st.button("➕ Create / Switch Database", use_container_width=True):
        st.session_state["active_workspace_id"] = None
        if "db" in st.query_params:
            del st.query_params["db"]
        st.rerun()

    st.divider()
    st.header("🏢 Business Details")
    with st.form("business_settings_form"):
        b_name = st.text_input("Business Name", value=workspace["business_name"])
        curr_idx = INDUSTRIES.index(workspace["industry"]) if workspace["industry"] in INDUSTRIES else 0
        b_industry = st.selectbox("Business Type", INDUSTRIES, index=curr_idx)
        b_target = st.number_input(
            "Monthly Profit Target (₹)",
            min_value=1000.0,
            value=float(workspace["monthly_profit_target"]),
            step=10000.0,
        )
        if st.form_submit_button("Update Business Details", use_container_width=True):
            if b_name.strip():
                update_workspace(workspace["workspace_id"], b_name, b_industry, b_target)
                st.success("Details updated!")
                st.rerun()

    st.divider()

    # -----------------------------------------------------------------
    # LIVE POS BILLING SECTION (DYNAMIC BRANCH + GRAND TOTAL BLUEPRINT)
    # -----------------------------------------------------------------
    st.header("⚡ Live POS Billing Entry")
    st.caption(f"API Webhook: `{API_PUBLIC_URL}/webhook/pos`")

    no_branch = st.checkbox("No Branch (Single Store / Online)", value=False)
    if no_branch:
        branch_value = "No Branch (Main Store)"
        st.caption("📍 Branch: **No Branch (Main Store)**")
    else:
        branch_value = st.text_input(
            "Enter Branch Name",
            placeholder="e.g., Main Road / Indiranagar",
        )

    item_name = st.text_input("Product / Service Sold", placeholder="e.g., Filter Coffee 500g")
    item_category = st.selectbox(
        "Category",
        ["Groceries", "Beverages", "Dairy", "Snacks", "Electronics", "Apparel", "Pharmacy", "Service", "General"],
    )

    col_q, col_g = st.columns(2)
    qty = col_q.number_input("Quantity", min_value=1, max_value=10000, value=1, step=1)
    gst_percent = col_g.selectbox("GST %", [0.0, 5.0, 12.0, 18.0, 28.0], index=1)

    col_p, col_c = st.columns(2)
    unit_price = col_p.number_input("Selling Price (₹)", min_value=0.0, value=250.0, step=10.0)
    unit_cost = col_c.number_input("Purchase Cost (₹)", min_value=0.0, value=150.0, step=10.0)

    # Live Grand Total Blueprint Calculation
    base_subtotal = round(unit_price * qty, 2)
    gst_amount = round(base_subtotal * (gst_percent / 100.0), 2)
    grand_total = round(base_subtotal + gst_amount, 2)
    est_net_profit = round((unit_price - unit_cost) * qty, 2)
    display_branch = branch_value.strip() if branch_value.strip() else "⚠️ Enter Branch or tick No Branch"

    st.markdown(
        f"""
        <div class="bill-blueprint">
            <strong>🧾 Bill Blueprint (Live Preview)</strong><br>
            <hr style="margin:6px 0;">
            <b>Branch:</b> {display_branch}<br>
            <b>Base Amount ({qty} × ₹{unit_price:,.2f}):</b> ₹{base_subtotal:,.2f}<br>
            <b>GST ({gst_percent:.0f}%):</b> ₹{gst_amount:,.2f}<br>
            <b>Grand Total (Customer Bill):</b> <span style="font-size:1.05rem; color:#0f766e;"><b>₹{grand_total:,.2f}</b></span><br>
            <b>Your Net Profit:</b> <span style="color:#15803d;"><b>+₹{est_net_profit:,.2f}</b></span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("✅ Push Bill to Database", type="primary", use_container_width=True):
        if not no_branch and not branch_value.strip():
            st.error("Please enter a Branch Name or tick 'No Branch'.")
        elif not item_name.strip():
            st.error("Please enter the Product / Service name.")
        else:
            inv_id = f"INV-{datetime.now().strftime('%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
            res = insert_pos_transaction(
                workspace_id=workspace["workspace_id"],
                invoice_id=inv_id,
                branch=branch_value,
                item_name=item_name,
                category=item_category,
                quantity=int(qty),
                unit_price=float(unit_price),
                unit_cost=float(unit_cost),
                gst_percent=float(gst_percent),
            )
            st.success(
                f"Synced {res['invoice_id']} | Grand Total: ₹{res['grand_total']:,.2f} | Profit: +₹{res['net_profit']:,.2f}"
            )
            st.rerun()

# =====================================================================
# MAIN DASHBOARD HEADER & KPIs
# =====================================================================
st.title(f"📊 {workspace['business_name']} — Live Profit & Growth Tracker")
st.caption(
    f"Industry: **{workspace['industry']}** | Database ID: **`{workspace['workspace_id']}`** | "
    f"Tracking Since: **{created_dt.strftime('%d %b %Y')}** (Bookmark `?db={workspace['workspace_id']}`)"
)

now = datetime.now()
today_date = now.date()
yesterday_date = (now - timedelta(days=1)).date()
current_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

if df.empty:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Today's Net Profit", "₹0", "Ready for first bill")
    k2.metric("Today's Grand Total Billed", "₹0", "0 Bills Synced")
    k3.metric("Today's Net Margin", "0.0%", "Awaiting sales")
    k4.metric("Monthly Profit Target", "₹0", f"0.0% of ₹{workspace['monthly_profit_target']:,.0f}")

    st.info(
        f"🎉 Your database **`{workspace['workspace_id']}`** was created on **{created_dt.strftime('%d %b %Y')}** "
        f"and is actively listening for bills! Use the **Live POS Billing Entry** panel on the left sidebar to push your first bill "
        f"and watch your daily, weekly, monthly, and branch charts populate live."
    )
    st.stop()

# Compute KPIs when transactions exist
df["date"] = df["timestamp"].dt.date
today_df = df[df["date"] == today_date]
yesterday_df = df[df["date"] == yesterday_date]
month_df = df[df["timestamp"] >= current_month_start]

today_profit = today_df["net_profit"].sum()
profit_delta = today_profit - yesterday_df["net_profit"].sum()
today_grand_total = today_df["grand_total"].sum()
today_revenue = today_df["gross_revenue"].sum()
today_margin = (today_profit / today_revenue * 100) if today_revenue > 0 else 0.0
month_profit = month_df["net_profit"].sum()
target_completion = (
    (month_profit / workspace["monthly_profit_target"] * 100)
    if workspace["monthly_profit_target"] > 0 else 0.0
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Today's Net Profit", f"₹{today_profit:,.0f}", f"₹{profit_delta:,.0f} vs Yesterday")
k2.metric("Today's Grand Total (Incl. GST)", f"₹{today_grand_total:,.0f}", f"{len(today_df)} Bills Synced")
k3.metric("Today's Net Margin", f"{today_margin:.1f}%", "Healthy (>25%)" if today_margin >= 25 else "Needs Boost")
k4.metric("Monthly Profit Target", f"₹{month_profit:,.0f}", f"{target_completion:.1f}% Achieved")

st.divider()

tab_daily, tab_multi, tab_strategy, tab_report, tab_ledger = st.tabs([
    "📅 Daily Profit Tracker",
    "📈 Weekly / Monthly / Yearly & Branches",
    "🚀 AI Growth Strategy Playbook",
    "📑 Automated Weekly Report",
    "🧾 Live Billing Database",
])

with tab_daily:
    st.subheader("Daily Net Profit & Trend (Since Database Creation)")
    daily_df = (
        df[df["date"] >= (today_date - timedelta(days=30))]
        .groupby("date", as_index=False)
        .agg(
            Grand_Total=("grand_total", "sum"),
            Net_Profit=("net_profit", "sum"),
            Bills=("invoice_id", "nunique"),
        )
        .sort_values("date")
    )
    daily_df["7_Day_Avg"] = daily_df["Net_Profit"].rolling(7, min_periods=1).mean()
    fig_daily = go.Figure()
    fig_daily.add_trace(go.Bar(x=daily_df["date"], y=daily_df["Net_Profit"], name="Daily Net Profit (₹)", marker_color="#0f766e"))
    fig_daily.add_trace(go.Scatter(x=daily_df["date"], y=daily_df["7_Day_Avg"], name="7-Day Trend", line=dict(color="#f59e0b", width=3)))
    fig_daily.update_layout(height=380, hovermode="x unified")
    st.plotly_chart(fig_daily, use_container_width=True)

with tab_multi:
    timeframe = st.radio("Reporting Period:", ["Weekly", "Monthly", "Yearly"], horizontal=True)
    df_idx = df.set_index("timestamp").sort_index()
    rule_map = {"Weekly": "W-MON", "Monthly": "ME", "Yearly": "YE"}
    fmt_map = {"Weekly": "%d %b %Y", "Monthly": "%b %Y", "Yearly": "%Y"}

    period_df = (
        df_idx.resample(rule_map[timeframe])
        .agg(Grand_Total=("grand_total", "sum"), Net_Profit=("net_profit", "sum"))
        .reset_index()
    )
    period_df["Period"] = period_df["timestamp"].dt.strftime(fmt_map[timeframe])

    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader(f"{timeframe} Billed Grand Total vs. Net Profit")
        st.plotly_chart(
            px.bar(
                period_df,
                x="Period",
                y=["Grand_Total", "Net_Profit"],
                barmode="group",
                color_discrete_sequence=["#94a3b8", "#0f766e"],
            ),
            use_container_width=True,
        )
    with c2:
        st.subheader("Branch Profit Breakdown")
        branch_df = (
            df.groupby("branch", as_index=False)
            .agg(Grand_Total=("grand_total", "sum"), Net_Profit=("net_profit", "sum"))
        )
        st.plotly_chart(
            px.pie(
                branch_df,
                names="branch",
                values="Net_Profit",
                hole=0.45,
                color_discrete_sequence=["#0f766e", "#0284c7", "#f59e0b", "#7c3aed"],
            ),
            use_container_width=True,
        )

with tab_strategy:
    st.subheader(f"Growth Strategies for {workspace['business_name']} ({workspace['industry']})")
    prod_df = df.groupby("item_name", as_index=False).agg(Revenue=("gross_revenue", "sum"), Profit=("net_profit", "sum"))
    prod_df["Margin_%"] = (prod_df["Profit"] / prod_df["Revenue"] * 100).round(1)
    top_item = prod_df.sort_values("Profit", ascending=False).iloc[0]
    low_item = prod_df.sort_values("Margin_%", ascending=True).iloc[0]
    slow_day = df.groupby(df["timestamp"].dt.day_name())["net_profit"].sum().idxmin()

    for s in [
        f"**1. Scale Profit Champion ({top_item['item_name']}):** Generating **{top_item['Margin_%']}%** net margin—feature this item prominently and bundle it with everyday staples.",
        f"**2. Optimize Low-Margin Item ({low_item['item_name']}):** Currently at **{low_item['Margin_%']}%** margin—review supplier purchase pricing or pair with higher-margin add-ons.",
        f"**3. {slow_day} Sales Booster:** **{slow_day}** currently records the lowest profit. Offer targeted customer discounts or loyalty points exclusively on {slow_day}s.",
    ]:
        st.markdown(f"<div class='strategy-box'>{s}</div>", unsafe_allow_html=True)

with tab_report:
    st.subheader("Automated Weekly Executive Report")
    this_wk = df[df["timestamp"] >= (now - timedelta(days=7))]
    report_txt = (
        f"PULSEBI WEEKLY REPORT | {workspace['business_name']} ({workspace['industry']})\n"
        f"Database ID: {workspace['workspace_id']} | Tracking Since: {created_dt.strftime('%d %b %Y')}\n"
        f"Bills Synced (7 Days): {len(this_wk)} | Grand Total Billed: INR {this_wk['grand_total'].sum():,.2f} | "
        f"Net Profit: INR {this_wk['net_profit'].sum():,.2f}\n"
    )
    st.code(report_txt, language="text")
    st.download_button("⬇️ Download Weekly Report (.txt)", report_txt, file_name=f"PulseBI_Report_{workspace['workspace_id']}.txt")

with tab_ledger:
    st.subheader("Live Auto-Synced POS Transactions (Latest 50)")
    display_cols = [
        "invoice_id", "timestamp", "branch", "item_name",
        "quantity", "gross_revenue", "gst_amount", "grand_total", "net_profit",
    ]
    st.dataframe(
        df[display_cols].head(50).style.format({
            "gross_revenue": "₹{:,.2f}",
            "gst_amount": "₹{:,.2f}",
            "grand_total": "₹{:,.2f}",
            "net_profit": "₹{:,.2f}",
        }),
        use_container_width=True,
        hide_index=True,
    )