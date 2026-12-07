import os
import uuid
from datetime import datetime, timedelta
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from database import init_db, get_business_profile, update_business_profile, insert_pos_transaction, load_all_transactions

init_db()
st.set_page_config(page_title="PulseBI | Automated Business Growth & Profit Tracker", page_icon="📈", layout="wide")
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000")

st.markdown("""
    <style>
    .strategy-box {
        background-color: #f0fdf4; border: 1px solid #bbf7d0;
        padding: 16px; border-radius: 8px; margin-bottom: 12px; color: #14532d;
    }
    </style>
""", unsafe_allow_html=True)

profile = get_business_profile()
df = load_all_transactions()

with st.sidebar:
    st.header("🏢 Business Profile")
    with st.form("business_settings_form"):
        b_name = st.text_input("Business Name", value=profile["business_name"])
        industries = ["Retail & Supermarket", "Cafe & Restaurant", "Pharmacy & Healthcare", "Electronics & Gadgets", "Fashion & Apparel", "Wholesale & Distribution"]
        current_idx = industries.index(profile["industry"]) if profile["industry"] in industries else 0
        b_industry = st.selectbox("Business Type / Industry", industries, index=current_idx)
        b_target = st.number_input("Monthly Net Profit Target (₹)", min_value=10000.0, value=float(profile["monthly_profit_target"]), step=25000.0)
        if st.form_submit_button("Save Business Settings", use_container_width=True):
            update_business_profile(b_name, b_industry, b_target)
            st.success("Business profile updated!")
            st.rerun()

    st.divider()
    st.header("⚡ Live POS Billing Feed")
    st.caption(f"Live Webhook: `{API_PUBLIC_URL}/webhook/pos`")
    with st.form("pos_simulator_form"):
        sim_branch = st.selectbox("Branch", ["Bengaluru - Indiranagar", "Mumbai - Bandra West", "Hyderabad - Jubilee Hills"])
        sim_item = st.text_input("Product / Service Sold", value="A2 Gir Cow Ghee (500ml)")
        sim_category = st.selectbox("Category", ["Groceries", "Beverages", "Dairy", "Snacks", "Health Foods"])
        col_q, col_g = st.columns(2)
        sim_qty = col_q.number_input("Qty", min_value=1, max_value=100, value=2)
        sim_gst = col_g.selectbox("GST %", [0.0, 5.0, 12.0, 18.0], index=2)
        col_p, col_c = st.columns(2)
        sim_price = col_p.number_input("Selling Price (₹)", min_value=1.0, value=720.0)
        sim_cost = col_c.number_input("Purchase Cost (₹)", min_value=0.0, value=540.0)
        if st.form_submit_button("Push Bill from POS to DB", type="primary", use_container_width=True):
            inv_id = f"POS-{datetime.now().strftime('%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
            res = insert_pos_transaction(inv_id, sim_branch, sim_item, sim_category, int(sim_qty), float(sim_price), float(sim_cost), float(sim_gst))
            st.success(f"Synced {res['invoice_id']} | Profit: +₹{res['net_profit']:,.2f}")
            st.rerun()

st.title(f"📊 {profile['business_name']} — Automated Growth Command Center")
st.caption(f"Industry: **{profile['industry']}** | Live POS Sync: **Active** | Updated: **{datetime.now().strftime('%d %b %Y, %I:%M %p')}**")

now = datetime.now()
today_date = now.date()
yesterday_date = (now - timedelta(days=1)).date()
current_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

df["date"] = df["timestamp"].dt.date
today_df = df[df["date"] == today_date]
yesterday_df = df[df["date"] == yesterday_date]
month_df = df[df["timestamp"] >= current_month_start]

today_profit = today_df["net_profit"].sum()
profit_delta = today_profit - yesterday_df["net_profit"].sum()
today_revenue = today_df["gross_revenue"].sum()
today_margin = (today_profit / today_revenue * 100) if today_revenue > 0 else 0.0
month_profit = month_df["net_profit"].sum()
target_completion = (month_profit / profile["monthly_profit_target"] * 100) if profile["monthly_profit_target"] > 0 else 0.0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Today's Net Profit", f"₹{today_profit:,.0f}", f"₹{profit_delta:,.0f} vs Yesterday")
k2.metric("Today's Gross Sales", f"₹{today_revenue:,.0f}", f"{len(today_df)} Bills Synced")
k3.metric("Today's Net Margin", f"{today_margin:.1f}%", "Healthy (>25%)" if today_margin >= 25 else "Needs Boost")
k4.metric("Monthly Profit Target", f"₹{month_profit:,.0f}", f"{target_completion:.1f}% Achieved")

st.divider()
tab_daily, tab_multi, tab_strategy, tab_report, tab_ledger = st.tabs([
    "📅 Daily Profit Tracker", "📈 Weekly / Monthly / Yearly & Branches",
    "🚀 AI Growth Strategy Playbook", "📑 Automated Weekly Report", "🧾 Live Billing Database",
])

with tab_daily:
    st.subheader("Daily Net Profit & 7-Day Trend (Last 30 Days)")
    daily_df = (
        df[df["date"] >= (today_date - timedelta(days=30))]
        .groupby("date", as_index=False)
        .agg(Gross_Revenue=("gross_revenue", "sum"), Net_Profit=("net_profit", "sum"))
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
    period_df = df_idx.resample(rule_map[timeframe]).agg(Revenue=("gross_revenue", "sum"), Net_Profit=("net_profit", "sum")).reset_index()
    period_df["Period"] = period_df["timestamp"].dt.strftime(fmt_map[timeframe])

    c1, c2 = st.columns([3, 2])
    with c1:
        st.subheader(f"{timeframe} Revenue vs. Net Profit")
        st.plotly_chart(px.bar(period_df, x="Period", y=["Revenue", "Net_Profit"], barmode="group", color_discrete_sequence=["#94a3b8", "#0f766e"]), use_container_width=True)
    with c2:
        st.subheader("Branch Profit Distribution")
        branch_df = df.groupby("branch", as_index=False).agg(Revenue=("gross_revenue", "sum"), Net_Profit=("net_profit", "sum"))
        st.plotly_chart(px.pie(branch_df, names="branch", values="Net_Profit", hole=0.45, color_discrete_sequence=["#0f766e", "#0284c7", "#f59e0b"]), use_container_width=True)

with tab_strategy:
    st.subheader(f"Growth Strategies for {profile['business_name']} ({profile['industry']})")
    prod_df = df.groupby("item_name", as_index=False).agg(Revenue=("gross_revenue", "sum"), Profit=("net_profit", "sum"))
    prod_df["Margin_%"] = (prod_df["Profit"] / prod_df["Revenue"] * 100).round(1)
    top_item = prod_df.sort_values("Profit", ascending=False).iloc[0]
    low_item = prod_df.sort_values("Margin_%", ascending=True).iloc[0]
    slow_day = df.groupby(df["timestamp"].dt.day_name())["net_profit"].sum().idxmin()
    for s in [
        f"**1. Scale Profit Champion ({top_item['item_name']}):** Generating **{top_item['Margin_%']}%** margin—place at checkout counters and bundle with staples.",
        f"**2. Fix Low-Margin SKU ({low_item['item_name']}):** Yielding only **{low_item['Margin_%']}%** margin—negotiate bulk vendor discounts or pair with high-margin add-ons.",
        f"**3. {slow_day} Demand Booster:** **{slow_day}** is your slowest day of the week. Run automated WhatsApp loyalty offers valid exclusively on {slow_day}s.",
    ]:
        st.markdown(f"<div class='strategy-box'>{s}</div>", unsafe_allow_html=True)

with tab_report:
    st.subheader("Automated Weekly Executive Report")
    this_wk = df[df["timestamp"] >= (now - timedelta(days=7))]
    report_txt = (
        f"PULSEBI WEEKLY REPORT | {profile['business_name']} ({profile['industry']})\n"
        f"Bills Synced: {len(this_wk)} | Revenue: INR {this_wk['gross_revenue'].sum():,.2f} | "
        f"Net Profit: INR {this_wk['net_profit'].sum():,.2f}\n"
    )
    st.code(report_txt, language="text")
    st.download_button("⬇️ Download Weekly Report (.txt)", report_txt, file_name="PulseBI_Weekly_Report.txt")

with tab_ledger:
    st.subheader("Live Auto-Synced POS Transactions (Latest 50)")
    st.dataframe(df[["invoice_id", "timestamp", "branch", "item_name", "quantity", "gross_revenue", "net_profit"]].head(50), use_container_width=True, hide_index=True)
