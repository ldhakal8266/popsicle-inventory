import streamlit as st
import pandas as pd
from datetime import date
import psycopg2
import psycopg2.extras
import os

# ──────────────────────────────────────────────
# CONFIG
# ──────────────────────────────────────────────
st.set_page_config(
    page_title="🍭 Pop Inventory",
    page_icon="🍭",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ──────────────────────────────────────────────
# CUSTOM CSS
# ──────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=DM+Mono:wght@400;500&display=swap');
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp { background-color: #0f0f13; color: #e8e4df; }
#MainMenu, footer, header { visibility: hidden; }
.stTabs [data-baseweb="tab-list"] {
    gap: 0; background: #1a1a22; border-radius: 10px;
    padding: 4px; border: 1px solid #2a2a35;
}
.stTabs [data-baseweb="tab"] {
    background: transparent; border-radius: 8px; color: #888;
    font-weight: 500; font-size: 0.88rem; padding: 8px 20px; letter-spacing: 0.02em;
}
.stTabs [aria-selected="true"] { background: #ff6b6b !important; color: #fff !important; }
[data-testid="stMetric"] {
    background: #1a1a22; border: 1px solid #2a2a35;
    border-radius: 12px; padding: 18px 22px;
}
[data-testid="stMetricLabel"] {
    font-size: 0.78rem !important; color: #888 !important;
    text-transform: uppercase; letter-spacing: 0.08em;
}
[data-testid="stMetricValue"] {
    font-family: 'DM Mono', monospace !important; font-size: 2rem !important;
    color: #ff6b6b !important; font-weight: 500 !important;
}
.grand-total {
    background: linear-gradient(135deg, #ff6b6b 0%, #ff8e53 100%);
    border-radius: 16px; padding: 28px 36px; margin-bottom: 24px;
    display: flex; align-items: center; justify-content: space-between;
}
.grand-total .label {
    font-size: 0.85rem; font-weight: 600; text-transform: uppercase;
    letter-spacing: 0.1em; color: rgba(255,255,255,0.75); margin-bottom: 4px;
}
.grand-total .number {
    font-family: 'DM Mono', monospace; font-size: 3.2rem;
    font-weight: 500; color: #fff; line-height: 1;
}
.grand-total .sub { font-size: 0.82rem; color: rgba(255,255,255,0.6); margin-top: 6px; }
[data-testid="stForm"] {
    background: #1a1a22; border: 1px solid #2a2a35;
    border-radius: 14px; padding: 24px;
}
.stFormSubmitButton > button, .stButton > button {
    background: #ff6b6b !important; color: #fff !important; border: none !important;
    border-radius: 8px !important; font-weight: 600 !important;
    font-size: 0.88rem !important; letter-spacing: 0.03em !important;
    padding: 10px 28px !important;
}
[data-testid="stDataFrame"] {
    border-radius: 12px; overflow: hidden; border: 1px solid #2a2a35;
}
.section-header {
    font-size: 0.72rem; font-weight: 700; text-transform: uppercase;
    letter-spacing: 0.12em; color: #ff6b6b; margin: 24px 0 12px 0;
    padding-bottom: 8px; border-bottom: 1px solid #2a2a35;
}
.info-box {
    background: #1a1a22; border-left: 3px solid #ff8e53;
    border-radius: 0 8px 8px 0; padding: 12px 16px;
    font-size: 0.85rem; color: #aaa; margin: 12px 0;
}
.error-box {
    background: #2a1a1a; border-left: 3px solid #ff4444;
    border-radius: 0 8px 8px 0; padding: 12px 16px;
    font-size: 0.85rem; color: #ff8888; margin: 12px 0;
}
.success-box {
    background: #1a2a1a; border-left: 3px solid #44cc88;
    border-radius: 0 8px 8px 0; padding: 12px 16px;
    font-size: 0.85rem; color: #88eebb; margin: 12px 0;
}
</style>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# DATABASE LAYER  (PostgreSQL via Supabase)
# ──────────────────────────────────────────────

@st.cache_resource
def get_conn():
    db_url = st.secrets["DATABASE_URL"]
    conn = psycopg2.connect(db_url, cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = False
    return conn


def run_query(sql: str, params=None, fetch=True):
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute(sql, params or ())
        if fetch:
            return cur.fetchall()
        conn.commit()
        return None


def run_df(sql: str, params=None) -> pd.DataFrame:
    rows = run_query(sql, params, fetch=True)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame([dict(r) for r in rows])


def init_db():
    conn = get_conn()
    with conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS SKUs (
                id         SERIAL PRIMARY KEY,
                name       TEXT    NOT NULL UNIQUE,
                multiplier INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS Factory_Production (
                id           SERIAL PRIMARY KEY,
                date         DATE    NOT NULL,
                flavor       TEXT    NOT NULL,
                qty_produced INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS Warehouse_Inventory (
                id        SERIAL PRIMARY KEY,
                date      DATE    NOT NULL,
                sku_name  TEXT    NOT NULL,
                flavor    TEXT    NOT NULL,
                qty_added INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS Dispatches (
                id                 SERIAL PRIMARY KEY,
                date               DATE    NOT NULL,
                sku_name           TEXT    NOT NULL,
                flavor             TEXT    NOT NULL,
                vendor_destination TEXT    NOT NULL,
                qty_dispatched     INTEGER NOT NULL
            );
        """)
        # Seed SKUs if empty
        cur.execute("SELECT COUNT(*) AS cnt FROM SKUs")
        if cur.fetchone()["cnt"] == 0:
            skus = [
                ("Individual Pcs",      1),
                ("Pack of 6",           6),
                ("Box of 14",          14),
                ("Box of 32 - General", 32),
                ("BBSM Pack",          32),
                ("Salesberry Pack",    32),
            ]
            cur.executemany(
                "INSERT INTO SKUs (name, multiplier) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                skus
            )
    conn.commit()


# ── Reads ─────────────────────────────────────

def fetch_skus() -> pd.DataFrame:
    return run_df("SELECT name, multiplier FROM SKUs ORDER BY multiplier")


def get_sku_multiplier(sku_name: str) -> int:
    rows = run_query("SELECT multiplier FROM SKUs WHERE name = %s", (sku_name,))
    return rows[0]["multiplier"] if rows else 1


def get_flavors() -> list:
    rows = run_query("""
        SELECT DISTINCT flavor FROM Factory_Production
        UNION
        SELECT DISTINCT flavor FROM Warehouse_Inventory
        ORDER BY flavor
    """)
    return [r["flavor"] for r in rows] if rows else []


def factory_raw_by_flavor() -> pd.DataFrame:
    return run_df("""
        SELECT
            fp.flavor,
            COALESCE(SUM(fp.qty_produced), 0)                            AS total_produced,
            COALESCE((
                SELECT SUM(wi.qty_added * s.multiplier)
                FROM Warehouse_Inventory wi
                JOIN SKUs s ON wi.sku_name = s.name
                WHERE wi.flavor = fp.flavor
            ), 0)                                                         AS transferred_pops,
            COALESCE(SUM(fp.qty_produced), 0) - COALESCE((
                SELECT SUM(wi.qty_added * s.multiplier)
                FROM Warehouse_Inventory wi
                JOIN SKUs s ON wi.sku_name = s.name
                WHERE wi.flavor = fp.flavor
            ), 0)                                                         AS raw_pops_remaining
        FROM Factory_Production fp
        GROUP BY fp.flavor
    """)


def factory_raw_for_flavor(flavor: str) -> int:
    rows = run_query(
        "SELECT COALESCE(SUM(qty_produced),0) AS total FROM Factory_Production WHERE flavor=%s",
        (flavor,)
    )
    produced = rows[0]["total"] if rows else 0
    rows2 = run_query("""
        SELECT COALESCE(SUM(wi.qty_added * s.multiplier), 0) AS total
        FROM Warehouse_Inventory wi
        JOIN SKUs s ON wi.sku_name = s.name
        WHERE wi.flavor = %s
    """, (flavor,))
    transferred = rows2[0]["total"] if rows2 else 0
    return int(produced) - int(transferred)


def warehouse_by_flavor_sku() -> pd.DataFrame:
    return run_df("""
        SELECT
            wi.flavor,
            wi.sku_name,
            COALESCE(SUM(wi.qty_added), 0) - COALESCE((
                SELECT SUM(d.qty_dispatched)
                FROM Dispatches d
                WHERE d.flavor = wi.flavor AND d.sku_name = wi.sku_name
            ), 0) AS units_on_hand
        FROM Warehouse_Inventory wi
        GROUP BY wi.flavor, wi.sku_name
    """)


def warehouse_units_for(flavor: str, sku_name: str) -> int:
    rows = run_query(
        "SELECT COALESCE(SUM(qty_added),0) AS total FROM Warehouse_Inventory WHERE flavor=%s AND sku_name=%s",
        (flavor, sku_name)
    )
    added = rows[0]["total"] if rows else 0
    rows2 = run_query(
        "SELECT COALESCE(SUM(qty_dispatched),0) AS total FROM Dispatches WHERE flavor=%s AND sku_name=%s",
        (flavor, sku_name)
    )
    dispatched = rows2[0]["total"] if rows2 else 0
    return int(added) - int(dispatched)


def grand_total_pops() -> dict:
    rows = run_query("SELECT COALESCE(SUM(qty_produced),0) AS total FROM Factory_Production")
    factory_total = int(rows[0]["total"]) if rows else 0

    rows2 = run_query("""
        SELECT COALESCE(SUM(wi.qty_added * s.multiplier), 0) AS total
        FROM Warehouse_Inventory wi JOIN SKUs s ON wi.sku_name = s.name
    """)
    transferred_total = int(rows2[0]["total"]) if rows2 else 0
    raw_in_factory = factory_total - transferred_total

    rows3 = run_query("""
        SELECT COALESCE(SUM(net.units_on_hand * s.multiplier), 0) AS total
        FROM (
            SELECT wi.flavor, wi.sku_name,
                COALESCE(SUM(wi.qty_added), 0) - COALESCE((
                    SELECT SUM(d.qty_dispatched) FROM Dispatches d
                    WHERE d.flavor = wi.flavor AND d.sku_name = wi.sku_name
                ), 0) AS units_on_hand
            FROM Warehouse_Inventory wi
            GROUP BY wi.flavor, wi.sku_name
        ) net
        JOIN SKUs s ON net.sku_name = s.name
    """)
    wh_equiv = int(rows3[0]["total"]) if rows3 else 0

    return {
        "factory_raw":         raw_in_factory,
        "warehouse_pop_equiv": wh_equiv,
        "grand_total":         raw_in_factory + wh_equiv,
    }


# ── Writes ────────────────────────────────────

def log_production(log_date, flavor: str, qty: int):
    run_query(
        "INSERT INTO Factory_Production (date, flavor, qty_produced) VALUES (%s, %s, %s)",
        (log_date, flavor, qty), fetch=False
    )


def log_transfer(log_date, sku_name: str, flavor: str, qty_skus: int):
    run_query(
        "INSERT INTO Warehouse_Inventory (date, sku_name, flavor, qty_added) VALUES (%s, %s, %s, %s)",
        (log_date, sku_name, flavor, qty_skus), fetch=False
    )


def log_dispatch(log_date, sku_name: str, flavor: str, vendor: str, qty: int):
    run_query(
        "INSERT INTO Dispatches (date, sku_name, flavor, vendor_destination, qty_dispatched) VALUES (%s, %s, %s, %s, %s)",
        (log_date, sku_name, flavor, vendor, qty), fetch=False
    )


# ──────────────────────────────────────────────
# BOOTSTRAP
# ──────────────────────────────────────────────
init_db()

# ──────────────────────────────────────────────
# PAGE HEADER
# ──────────────────────────────────────────────
st.markdown("""
<div style="padding: 20px 0 8px 0; display:flex; align-items:center; gap:14px;">
  <span style="font-size:2.4rem; line-height:1;">🍭</span>
  <div>
    <div style="font-size:1.55rem; font-weight:700; color:#e8e4df; letter-spacing:-0.02em;">Pop Inventory</div>
    <div style="font-size:0.8rem; color:#666; letter-spacing:0.06em; text-transform:uppercase; margin-top:2px;">Factory · Warehouse · Dispatch</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ──────────────────────────────────────────────
# TABS
# ──────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs([
    "📊  Dashboard",
    "🏭  Factory Production",
    "📦  Package & Transfer",
    "🚚  Dispatch",
])

# ══════════════════════════════════════════════
# TAB 1 — DASHBOARD
# ══════════════════════════════════════════════
with tab1:
    totals    = grand_total_pops()
    factory_df = factory_raw_by_flavor()
    warehouse_df = warehouse_by_flavor_sku()

    st.markdown(f"""
    <div class="grand-total">
      <div>
        <div class="label">Grand Total Company Pop Count</div>
        <div class="number">{totals['grand_total']:,}</div>
        <div class="sub">Factory raw pops + warehouse pop equivalents combined</div>
      </div>
      <div style="text-align:right;">
        <div style="font-family:'DM Mono',monospace; font-size:1.1rem; color:rgba(255,255,255,0.85);">
          🏭 {totals['factory_raw']:,} raw
        </div>
        <div style="font-family:'DM Mono',monospace; font-size:1.1rem; color:rgba(255,255,255,0.85); margin-top:6px;">
          🏢 {totals['warehouse_pop_equiv']:,} packaged
        </div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown('<div class="section-header">Factory — Raw Pops by Flavor</div>', unsafe_allow_html=True)
    if factory_df.empty:
        st.markdown('<div class="info-box">No production logged yet. Head to Factory Production to add batches.</div>', unsafe_allow_html=True)
    else:
        cols = st.columns(min(len(factory_df), 4))
        for i, row in factory_df.iterrows():
            cols[i % 4].metric(
                label=row["flavor"],
                value=f"{int(row['raw_pops_remaining']):,}",
                delta=f"{int(row['total_produced']):,} produced total",
            )

    st.markdown('<div class="section-header">Warehouse — Packaged Units on Hand</div>', unsafe_allow_html=True)
    if warehouse_df.empty:
        st.markdown('<div class="info-box">No packages in warehouse yet.</div>', unsafe_allow_html=True)
    else:
        display = warehouse_df[warehouse_df["units_on_hand"] > 0].copy()
        if display.empty:
            st.markdown('<div class="info-box">All warehouse stock has been dispatched.</div>', unsafe_allow_html=True)
        else:
            pivot = display.pivot_table(
                index="flavor", columns="sku_name", values="units_on_hand",
                aggfunc="sum", fill_value=0
            ).reset_index()
            pivot.columns.name = None
            st.dataframe(pivot, use_container_width=True, hide_index=True)

    st.markdown('<div class="section-header">Full Flavor Summary</div>', unsafe_allow_html=True)
    if not factory_df.empty:
        summary = factory_df[["flavor", "total_produced", "transferred_pops", "raw_pops_remaining"]].copy()
        summary.columns = ["Flavor", "Total Produced", "Transferred to Warehouse (pops)", "Raw Pops in Factory"]
        if not warehouse_df.empty:
            skus_df = fetch_skus()
            wh_pops = (
                warehouse_df.merge(skus_df, left_on="sku_name", right_on="name", how="left")
                .assign(pop_equiv=lambda d: d["units_on_hand"] * d["multiplier"])
                .groupby("flavor", as_index=False)["pop_equiv"].sum()
                .rename(columns={"flavor": "Flavor", "pop_equiv": "Warehouse (pop equiv)"})
            )
            summary = summary.merge(wh_pops, on="Flavor", how="left").fillna(0)
        else:
            summary["Warehouse (pop equiv)"] = 0
        summary["Warehouse (pop equiv)"] = summary["Warehouse (pop equiv)"].astype(int)
        st.dataframe(summary, use_container_width=True, hide_index=True)

# ══════════════════════════════════════════════
# TAB 2 — FACTORY PRODUCTION
# ══════════════════════════════════════════════
with tab2:
    st.markdown('<div class="section-header">Log a Production Batch</div>', unsafe_allow_html=True)
    st.markdown('<div class="info-box">Record raw single pops produced at the factory. Each pop counts as 1 unit.</div>', unsafe_allow_html=True)

    with st.form("production_form", clear_on_submit=True):
        col1, col2, col3 = st.columns([1, 2, 1])
        with col1:
            prod_date = st.date_input("Date", value=date.today())
        with col2:
            existing_flavors = get_flavors()
            flavor_options   = existing_flavors + ["— New flavor —"]
            selected_flavor  = st.selectbox("Flavor", flavor_options)
        with col3:
            qty = st.number_input("Qty Produced (pops)", min_value=1, value=100, step=1)

        new_flavor_input = ""
        if selected_flavor == "— New flavor —":
            new_flavor_input = st.text_input("Enter new flavor name")

        submitted = st.form_submit_button("✚  Log Production Batch", use_container_width=True)
        if submitted:
            flavor = new_flavor_input.strip().title() if selected_flavor == "— New flavor —" else selected_flavor
            if not flavor:
                st.markdown('<div class="error-box">Flavor name cannot be empty.</div>', unsafe_allow_html=True)
            else:
                log_production(prod_date, flavor, qty)
                st.markdown(f'<div class="success-box">✓ Logged {qty:,} raw pops of <strong>{flavor}</strong> on {prod_date}.</div>', unsafe_allow_html=True)
                st.rerun()

    st.markdown('<div class="section-header">Recent Production Log</div>', unsafe_allow_html=True)
    log_df = run_df("SELECT date AS \"Date\", flavor AS \"Flavor\", qty_produced AS \"Qty (pops)\" FROM Factory_Production ORDER BY id DESC LIMIT 25")
    if log_df.empty:
        st.markdown('<div class="info-box">No production entries yet.</div>', unsafe_allow_html=True)
    else:
        st.dataframe(log_df, use_container_width=True, hide_index=True)

# ══════════════════════════════════════════════
# TAB 3 — PACKAGE & TRANSFER
# ══════════════════════════════════════════════
with tab3:
    st.markdown('<div class="section-header">Package Raw Pops → Warehouse SKU</div>', unsafe_allow_html=True)
    st.markdown('<div class="info-box">Selecting a SKU and quantity deducts <em>Qty × Multiplier</em> raw pops from the factory balance for the chosen flavor.</div>', unsafe_allow_html=True)

    skus_df  = fetch_skus()
    sku_list = skus_df["name"].tolist()
    flavors  = get_flavors()

    if not flavors:
        st.markdown('<div class="error-box">No flavors exist yet — log factory production first.</div>', unsafe_allow_html=True)
    else:
        with st.form("transfer_form", clear_on_submit=True):
            col1, col2, col3, col4 = st.columns([1, 2, 2, 1])
            with col1:
                tr_date   = st.date_input("Date", value=date.today())
            with col2:
                tr_flavor = st.selectbox("Flavor", flavors)
            with col3:
                tr_sku    = st.selectbox("Target SKU", sku_list)
            with col4:
                tr_qty    = st.number_input("# SKUs to Create", min_value=1, value=1, step=1)

            submitted_tr = st.form_submit_button("📦  Package & Transfer", use_container_width=True)
            if submitted_tr:
                multiplier      = get_sku_multiplier(tr_sku)
                pops_needed     = tr_qty * multiplier
                pops_available  = factory_raw_for_flavor(tr_flavor)
                if pops_needed > pops_available:
                    st.markdown(
                        f'<div class="error-box">⚠ Insufficient raw pops. '
                        f'Creating {tr_qty:,} × <strong>{tr_sku}</strong> (×{multiplier}) requires '
                        f'<strong>{pops_needed:,} pops</strong>, but only '
                        f'<strong>{pops_available:,} pops</strong> are available for <strong>{tr_flavor}</strong>.</div>',
                        unsafe_allow_html=True
                    )
                else:
                    log_transfer(tr_date, tr_sku, tr_flavor, tr_qty)
                    st.markdown(
                        f'<div class="success-box">✓ Packaged {tr_qty:,} × <strong>{tr_sku}</strong> '
                        f'({pops_needed:,} pops) of <strong>{tr_flavor}</strong>. '
                        f'Factory balance: {pops_available - pops_needed:,} pops remaining.</div>',
                        unsafe_allow_html=True
                    )
                    st.rerun()

    st.markdown('<div class="section-header">Current Factory Balances</div>', unsafe_allow_html=True)
    fb = factory_raw_by_flavor()
    if fb.empty:
        st.markdown('<div class="info-box">No data yet.</div>', unsafe_allow_html=True)
    else:
        st.dataframe(
            fb[["flavor", "raw_pops_remaining"]].rename(
                columns={"flavor": "Flavor", "raw_pops_remaining": "Raw Pops Available"}
            ),
            use_container_width=True, hide_index=True
        )

    st.markdown('<div class="section-header">Transfer Log</div>', unsafe_allow_html=True)
    tlog = run_df("""
        SELECT wi.date AS "Date", wi.flavor AS "Flavor", wi.sku_name AS "SKU",
               wi.qty_added AS "SKUs Created",
               wi.qty_added * s.multiplier AS "Pops Deducted"
        FROM Warehouse_Inventory wi
        JOIN SKUs s ON wi.sku_name = s.name
        ORDER BY wi.id DESC LIMIT 25
    """)
    if tlog.empty:
        st.markdown('<div class="info-box">No transfers logged yet.</div>', unsafe_allow_html=True)
    else:
        st.dataframe(tlog, use_container_width=True, hide_index=True)

# ══════════════════════════════════════════════
# TAB 4 — DISPATCH
# ══════════════════════════════════════════════
with tab4:
    st.markdown('<div class="section-header">Dispatch SKUs to Vendors</div>', unsafe_allow_html=True)
    st.markdown('<div class="info-box">Dispatching deducts packaged units from the warehouse. You cannot dispatch more than what is on hand.</div>', unsafe_allow_html=True)

    flavors_wh = get_flavors()
    skus_df2   = fetch_skus()
    sku_list2  = skus_df2["name"].tolist()
    VENDORS    = ["Vendor A", "Vendor B", "Vendor C", "Vendor D", "Other"]

    if not flavors_wh:
        st.markdown('<div class="error-box">No inventory in warehouse yet.</div>', unsafe_allow_html=True)
    else:
        with st.form("dispatch_form", clear_on_submit=True):
            col1, col2, col3 = st.columns([1, 2, 2])
            with col1:
                dp_date   = st.date_input("Date", value=date.today())
            with col2:
                dp_flavor = st.selectbox("Flavor", flavors_wh)
            with col3:
                dp_sku    = st.selectbox("SKU", sku_list2)
            col4, col5 = st.columns([2, 1])
            with col4:
                dp_vendor = st.selectbox("Vendor Destination", VENDORS)
            with col5:
                dp_qty    = st.number_input("Qty to Dispatch", min_value=1, value=1, step=1)

            submitted_dp = st.form_submit_button("🚚  Dispatch", use_container_width=True)
            if submitted_dp:
                on_hand = warehouse_units_for(dp_flavor, dp_sku)
                if dp_qty > on_hand:
                    st.markdown(
                        f'<div class="error-box">⚠ Cannot dispatch {dp_qty:,} × <strong>{dp_sku}</strong> '
                        f'of <strong>{dp_flavor}</strong>. Only <strong>{on_hand:,} units</strong> on hand.</div>',
                        unsafe_allow_html=True
                    )
                else:
                    log_dispatch(dp_date, dp_sku, dp_flavor, dp_vendor, dp_qty)
                    st.markdown(
                        f'<div class="success-box">✓ Dispatched {dp_qty:,} × <strong>{dp_sku}</strong> '
                        f'of <strong>{dp_flavor}</strong> to <strong>{dp_vendor}</strong>. '
                        f'Remaining: {on_hand - dp_qty:,} units.</div>',
                        unsafe_allow_html=True
                    )
                    st.rerun()

    st.markdown('<div class="section-header">Warehouse On-Hand</div>', unsafe_allow_html=True)
    wh = warehouse_by_flavor_sku()
    if wh.empty:
        st.markdown('<div class="info-box">No warehouse inventory yet.</div>', unsafe_allow_html=True)
    else:
        display_wh = wh[wh["units_on_hand"] > 0].rename(
            columns={"flavor": "Flavor", "sku_name": "SKU", "units_on_hand": "Units on Hand"}
        )
        st.dataframe(display_wh, use_container_width=True, hide_index=True)

    st.markdown('<div class="section-header">Dispatch Log</div>', unsafe_allow_html=True)
    dlog = run_df("""
        SELECT date AS "Date", flavor AS "Flavor", sku_name AS "SKU",
               vendor_destination AS "Vendor", qty_dispatched AS "Qty Dispatched"
        FROM Dispatches ORDER BY id DESC LIMIT 25
    """)
    if dlog.empty:
        st.markdown('<div class="info-box">No dispatches logged yet.</div>', unsafe_allow_html=True)
    else:
        st.dataframe(dlog, use_container_width=True, hide_index=True)
