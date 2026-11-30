"""
02_clean_and_analyze.py
1) Cleans the raw transactions  2) Performs EDA + customer behavior analysis (RFM)
3) Evaluates branch performance  4) Saves clean CSVs, charts, and a SQLite database for the SQL part.
"""
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RAW, CLEAN, CHARTS = ROOT / "data" / "raw", ROOT / "data" / "clean", ROOT / "charts"
CLEAN.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(exist_ok=True)
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False})
COLOR = "#1F4E79"

# =====================================================================
# 1) LOAD
# =====================================================================
customers = pd.read_csv(RAW / "customers.csv", parse_dates=["join_date"])
branches = pd.read_csv(RAW / "branches.csv")
tx = pd.read_csv(RAW / "transactions_raw.csv")
print(f"Raw transactions: {len(tx):,}")

# =====================================================================
# 2) CLEANING  (each step is logged so it can go in the README)
# =====================================================================
log = []

# 2.1 duplicates (same transaction_id)
before = len(tx)
tx = tx.drop_duplicates(subset="transaction_id", keep="first")
log.append(("Removed duplicate transactions", before - len(tx)))

# 2.2 standardize text columns
tx["transaction_type"] = tx["transaction_type"].str.strip().str.title()
tx["status"] = tx["status"].str.strip().str.title()
log.append(("Standardized text casing/spaces (type, status)", "all rows"))

# 2.3 parse dates
tx["transaction_date"] = pd.to_datetime(tx["transaction_date"], errors="coerce")
bad_dates = tx["transaction_date"].isna().sum()
tx = tx.dropna(subset=["transaction_date"])
log.append(("Dropped rows with invalid dates", int(bad_dates)))

# 2.4 missing values
missing_amount = tx["amount"].isna().sum()
tx = tx.dropna(subset=["amount"])                       # amount is essential -> drop
log.append(("Dropped rows with missing amount", int(missing_amount)))

missing_channel = tx["channel"].isna().sum()
tx["channel"] = tx["channel"].fillna("Unknown")          # keep row, flag as Unknown
log.append(("Filled missing channel with 'Unknown'", int(missing_channel)))

missing_branch = tx["branch_id"].isna().sum()
home = customers.set_index("customer_id")["home_branch_id"]
tx["branch_id"] = tx["branch_id"].fillna(tx["customer_id"].map(home))   # impute from home branch
log.append(("Imputed missing branch from customer's home branch", int(missing_branch)))

# 2.5 negative amounts -> sign error, take absolute value
neg = (tx["amount"] < 0).sum()
tx["amount"] = tx["amount"].abs()
log.append(("Fixed negative amounts (abs)", int(neg)))

# 2.6 outliers: cap extreme values per transaction type at the 99.9th percentile
tx["is_outlier"] = False
for t, g in tx.groupby("transaction_type"):
    cap = g["amount"].quantile(0.999)
    mask = (tx["transaction_type"] == t) & (tx["amount"] > cap * 3)
    tx.loc[mask, "is_outlier"] = True
n_out = int(tx["is_outlier"].sum())
tx = tx[~tx["is_outlier"]].drop(columns="is_outlier")
log.append(("Removed extreme outliers (>3x the 99.9th percentile per type)", n_out))

# 2.7 feature engineering
tx["date"] = tx["transaction_date"].dt.date
tx["year"] = tx["transaction_date"].dt.year
tx["month"] = tx["transaction_date"].dt.month
tx["year_month"] = tx["transaction_date"].dt.to_period("M").astype(str)
tx["weekday"] = tx["transaction_date"].dt.day_name()
tx["hour"] = tx["transaction_date"].dt.hour
tx["is_inflow"] = tx["transaction_type"].eq("Deposit")
tx = tx.sort_values("transaction_date").reset_index(drop=True)

print("\n--- Cleaning log ---")
for k, v in log:
    print(f"{k}: {v}")
print(f"Clean transactions: {len(tx):,}\n")
pd.DataFrame(log, columns=["step", "rows_affected"]).to_csv(CLEAN / "cleaning_log.csv", index=False)

# =====================================================================
# 3) EDA
# =====================================================================
completed = tx[tx["status"] == "Completed"]

kpis = {
    "total_transactions": len(tx),
    "total_amount_completed": round(completed["amount"].sum(), 2),
    "avg_transaction_value": round(completed["amount"].mean(), 2),
    "failure_rate_pct": round((tx["status"] == "Failed").mean() * 100, 2),
    "active_customers": tx["customer_id"].nunique(),
}
print("--- KPIs ---")
for k, v in kpis.items():
    print(f"{k}: {v:,}")

# 3.1 monthly trend
monthly = completed.groupby("year_month").agg(transactions=("transaction_id", "count"),
                                              total_amount=("amount", "sum")).reset_index()
fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(monthly["year_month"], monthly["total_amount"] / 1e6, marker="o", color=COLOR)
ax.set_title("Monthly Transaction Value (EGP millions)")
ax.set_ylabel("EGP millions")
plt.xticks(rotation=60, fontsize=8)
plt.tight_layout(); plt.savefig(CHARTS / "01_monthly_trend.png"); plt.close()

# 3.2 transaction types
by_type = completed.groupby("transaction_type").agg(count=("amount", "count"), total=("amount", "sum")).sort_values("total")
fig, ax = plt.subplots(figsize=(7, 4))
ax.barh(by_type.index, by_type["total"] / 1e6, color=COLOR)
ax.set_title("Total Value by Transaction Type (EGP millions)")
plt.tight_layout(); plt.savefig(CHARTS / "02_by_type.png"); plt.close()

# 3.3 channel usage over time (digital adoption)
ch = completed.groupby(["year_month", "channel"]).size().unstack(fill_value=0)
ch_pct = ch.div(ch.sum(axis=1), axis=0) * 100
fig, ax = plt.subplots(figsize=(10, 4))
ch_pct.plot.area(ax=ax, alpha=0.85, colormap="Blues")
ax.set_title("Channel Mix Over Time (%)"); ax.set_ylabel("% of transactions")
ax.legend(fontsize=7, loc="upper left", ncol=3)
plt.xticks(rotation=60, fontsize=8)
plt.tight_layout(); plt.savefig(CHARTS / "03_channel_mix.png"); plt.close()

# 3.4 hour x weekday heatmap
order = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
heat = completed.pivot_table(index="weekday", columns="hour", values="transaction_id", aggfunc="count").reindex(order)
fig, ax = plt.subplots(figsize=(10, 3.6))
im = ax.imshow(heat.values, aspect="auto", cmap="Blues")
ax.set_yticks(range(7)); ax.set_yticklabels(order)
ax.set_xticks(range(len(heat.columns))); ax.set_xticklabels(heat.columns)
ax.set_title("Transactions by Weekday and Hour"); fig.colorbar(im, ax=ax)
plt.tight_layout(); plt.savefig(CHARTS / "04_weekday_hour_heatmap.png"); plt.close()

# =====================================================================
# 4) BRANCH PERFORMANCE
# =====================================================================
br = (tx.merge(branches, on="branch_id")
        .groupby(["branch_id", "branch_name", "region"])
        .apply(lambda g: pd.Series({
            "transactions": len(g),
            "total_amount": g.loc[g["status"] == "Completed", "amount"].sum(),
            "avg_amount": g.loc[g["status"] == "Completed", "amount"].mean(),
            "failure_rate_pct": (g["status"] == "Failed").mean() * 100,
            "unique_customers": g["customer_id"].nunique(),
        }), include_groups=False)
        .reset_index().sort_values("total_amount", ascending=False))
br["amount_per_customer"] = br["total_amount"] / br["unique_customers"]
br["rank"] = range(1, len(br) + 1)
br.round(2).to_csv(CLEAN / "branch_performance.csv", index=False)
print("\n--- Branch performance (top 5) ---")
print(br.head(5).round(1).to_string(index=False))

fig, ax = plt.subplots(figsize=(8, 5))
b = br.sort_values("total_amount")
ax.barh(b["branch_name"], b["total_amount"] / 1e6, color=COLOR)
ax.set_title("Branch Performance — Total Completed Value (EGP millions)")
plt.tight_layout(); plt.savefig(CHARTS / "05_branch_performance.png"); plt.close()

# =====================================================================
# 5) CUSTOMER BEHAVIOR — RFM SEGMENTATION
# =====================================================================
snapshot = completed["transaction_date"].max() + pd.Timedelta(days=1)
rfm = completed.groupby("customer_id").agg(
    recency=("transaction_date", lambda s: (snapshot - s.max()).days),
    frequency=("transaction_id", "count"),
    monetary=("amount", "sum"),
).reset_index()

rfm["R"] = pd.qcut(rfm["recency"], 5, labels=[5, 4, 3, 2, 1]).astype(int)
rfm["F"] = pd.qcut(rfm["frequency"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
rfm["M"] = pd.qcut(rfm["monetary"].rank(method="first"), 5, labels=[1, 2, 3, 4, 5]).astype(int)
rfm["RFM_score"] = rfm["R"] * 100 + rfm["F"] * 10 + rfm["M"]


def label(r):
    if r.R >= 4 and r.F >= 4 and r.M >= 4:
        return "Champions"
    if r.F >= 4 and r.M >= 3:
        return "Loyal Customers"
    if r.R >= 4 and r.F <= 2:
        return "New / Promising"
    if r.R <= 2 and r.F >= 4:
        return "At Risk"
    if r.R <= 2 and r.F <= 2:
        return "Lost / Inactive"
    return "Regular"


rfm["rfm_segment"] = rfm.apply(label, axis=1)
rfm = rfm.merge(customers[["customer_id", "segment", "gender", "age", "home_branch_id"]], on="customer_id")
rfm.to_csv(CLEAN / "customer_rfm.csv", index=False)

seg = rfm.groupby("rfm_segment").agg(customers=("customer_id", "count"),
                                     avg_frequency=("frequency", "mean"),
                                     avg_monetary=("monetary", "mean")).sort_values("customers", ascending=False)
print("\n--- RFM segments ---")
print(seg.round(1).to_string())

fig, ax = plt.subplots(figsize=(7, 4))
ax.bar(seg.index, seg["customers"], color=COLOR)
ax.set_title("Customers by RFM Segment"); plt.xticks(rotation=25, ha="right")
plt.tight_layout(); plt.savefig(CHARTS / "06_rfm_segments.png"); plt.close()

# age-group behavior
customers["age_group"] = pd.cut(customers["age"], [17, 25, 35, 45, 55, 100], labels=["18-25", "26-35", "36-45", "46-55", "56+"])
ag = completed.merge(customers[["customer_id", "age_group"]], on="customer_id")
age_ch = ag.groupby(["age_group", "channel"], observed=True).size().unstack(fill_value=0)
age_ch_pct = age_ch.div(age_ch.sum(axis=1), axis=0) * 100
fig, ax = plt.subplots(figsize=(8, 4))
age_ch_pct.plot.bar(stacked=True, ax=ax, colormap="Blues")
ax.set_title("Channel Preference by Age Group (%)"); ax.legend(fontsize=7, ncol=3); plt.xticks(rotation=0)
plt.tight_layout(); plt.savefig(CHARTS / "07_age_channel.png"); plt.close()

# =====================================================================
# 6) SAVE CLEAN DATA + SQLITE DB (for SQL queries and Power BI)
# =====================================================================
tx_out = tx.copy()
tx_out["transaction_date"] = tx_out["transaction_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
tx_out.drop(columns=["date"]).to_csv(CLEAN / "transactions_clean.csv", index=False)
customers.drop(columns=["age_group"]).assign(join_date=lambda d: d["join_date"].dt.strftime("%Y-%m-%d")).to_csv(CLEAN / "customers.csv", index=False)
branches.to_csv(CLEAN / "branches.csv", index=False)
pd.DataFrame([kpis]).to_csv(CLEAN / "kpis.csv", index=False)

db = ROOT / "data" / "banking.db"
if db.exists():
    db.unlink()
con = sqlite3.connect(db)
tx_out.drop(columns=["date"]).to_sql("transactions", con, index=False)
customers.drop(columns=["age_group"]).assign(join_date=lambda d: d["join_date"].dt.strftime("%Y-%m-%d")).to_sql("customers", con, index=False)
branches.to_sql("branches", con, index=False)
con.execute("CREATE INDEX idx_tx_customer ON transactions(customer_id)")
con.execute("CREATE INDEX idx_tx_branch ON transactions(branch_id)")
con.execute("CREATE INDEX idx_tx_month ON transactions(year_month)")
con.commit(); con.close()
print("\nDone. Clean data, charts and banking.db saved.")
