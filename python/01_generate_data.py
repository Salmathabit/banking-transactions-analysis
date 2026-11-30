"""
01_generate_data.py
Generates a realistic synthetic banking dataset (raw / "dirty") so the cleaning step is meaningful.
Outputs: data/raw/customers.csv, branches.csv, transactions_raw.csv
"""
import numpy as np
import pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
OUT = Path(__file__).resolve().parent.parent / "data" / "raw"
OUT.mkdir(parents=True, exist_ok=True)

# ---------------- Branches ----------------
branches = pd.DataFrame({
    "branch_id": [f"BR{str(i).zfill(2)}" for i in range(1, 13)],
    "branch_name": ["Cairo - Downtown", "Cairo - Nasr City", "Cairo - Maadi", "Giza - Dokki",
                    "Giza - 6th October", "Alexandria - Smouha", "Alexandria - Mansheya",
                    "Tanta", "Mansoura", "Kafr El-Sheikh", "Aswan", "Hurghada"],
    "city": ["Cairo", "Cairo", "Cairo", "Giza", "Giza", "Alexandria", "Alexandria",
             "Tanta", "Mansoura", "Kafr El-Sheikh", "Aswan", "Hurghada"],
    "region": ["Greater Cairo"] * 5 + ["Alexandria"] * 2 + ["Delta"] * 3 + ["Upper Egypt/Red Sea"] * 2,
    "open_year": rng.integers(2005, 2022, 12),
})
# branch size weight (bigger branches get more customers)
branch_w = np.array([0.16, 0.13, 0.10, 0.09, 0.09, 0.09, 0.06, 0.07, 0.07, 0.05, 0.04, 0.05])
branch_w /= branch_w.sum()

# ---------------- Customers ----------------
N_CUST = 5000
seg = rng.choice(["Standard", "Premium", "VIP"], N_CUST, p=[0.70, 0.24, 0.06])
customers = pd.DataFrame({
    "customer_id": [f"C{str(i).zfill(5)}" for i in range(1, N_CUST + 1)],
    "gender": rng.choice(["Male", "Female"], N_CUST, p=[0.52, 0.48]),
    "age": np.clip(rng.normal(37, 11, N_CUST).round(), 18, 80).astype(int),
    "segment": seg,
    "home_branch_id": rng.choice(branches["branch_id"], N_CUST, p=branch_w),
    "join_date": pd.to_datetime("2015-01-01") + pd.to_timedelta(rng.integers(0, 3600, N_CUST), unit="D"),
})
customers["join_date"] = customers["join_date"].dt.strftime("%Y-%m-%d")

# ---------------- Transactions ----------------
N_TX = 150_000
start, end = pd.Timestamp("2024-01-01"), pd.Timestamp("2025-12-31")
days = (end - start).days + 1

# activity weight per customer (VIP & Premium transact more; some customers are very active)
base = rng.gamma(2.0, 1.0, N_CUST)
base *= customers["segment"].map({"Standard": 1.0, "Premium": 1.8, "VIP": 3.0}).values
cust_p = base / base.sum()
cust_idx = rng.choice(N_CUST, N_TX, p=cust_p)

# seasonality: higher activity in Dec, Ramadan-ish months (Mar), summer; salary days (1st & 25th-30th)
month_w = np.array([1.0, 0.95, 1.15, 1.05, 1.0, 1.05, 1.15, 1.15, 1.0, 1.0, 1.05, 1.3])
dates = []
day_range = pd.date_range(start, end)
dw = np.array([month_w[d.month - 1] * (1.4 if (d.day <= 2 or d.day >= 25) else 1.0) *
               (0.8 if d.weekday() == 4 else 1.0) for d in day_range])
dw /= dw.sum()
tx_dates = rng.choice(day_range, N_TX, p=dw)
tx_dates = pd.to_datetime(tx_dates) + pd.to_timedelta(rng.integers(8 * 3600, 22 * 3600, N_TX), unit="s")

tx_types = ["Deposit", "Withdrawal", "Transfer", "Bill Payment", "POS Purchase", "Loan Payment"]
tx_type = rng.choice(tx_types, N_TX, p=[0.15, 0.22, 0.20, 0.13, 0.25, 0.05])

mu = {"Deposit": 8.3, "Withdrawal": 7.0, "Transfer": 7.6, "Bill Payment": 6.2, "POS Purchase": 6.0, "Loan Payment": 7.8}
sg = {"Deposit": 0.9, "Withdrawal": 0.6, "Transfer": 0.9, "Bill Payment": 0.5, "POS Purchase": 0.8, "Loan Payment": 0.4}
mult = customers["segment"].map({"Standard": 1.0, "Premium": 1.8, "VIP": 3.5}).values[cust_idx]
amount = np.zeros(N_TX)
for t in tx_types:
    m = tx_type == t
    amount[m] = rng.lognormal(mu[t], sg[t], m.sum())
amount = amount * mult
amount = np.round(amount, 2)

channel_by_type = {
    "Deposit": (["Branch", "ATM", "Mobile App"], [0.5, 0.3, 0.2]),
    "Withdrawal": (["ATM", "Branch"], [0.8, 0.2]),
    "Transfer": (["Mobile App", "Online Banking", "Branch"], [0.55, 0.30, 0.15]),
    "Bill Payment": (["Mobile App", "Online Banking", "ATM"], [0.5, 0.3, 0.2]),
    "POS Purchase": (["POS"], [1.0]),
    "Loan Payment": (["Branch", "Online Banking", "Mobile App"], [0.3, 0.3, 0.4]),
}
channel = np.empty(N_TX, dtype=object)
for t, (opts, probs) in channel_by_type.items():
    m = tx_type == t
    channel[m] = rng.choice(opts, m.sum(), p=probs)

status = rng.choice(["Completed", "Failed", "Pending"], N_TX, p=[0.955, 0.035, 0.010])

# transaction branch: mostly home branch, branch/ATM tx can be elsewhere
home_branch = customers["home_branch_id"].values[cust_idx]
other_branch = rng.choice(branches["branch_id"], N_TX, p=branch_w)
branch = np.where(rng.random(N_TX) < 0.85, home_branch, other_branch)

tx = pd.DataFrame({
    "transaction_id": [f"T{str(i).zfill(7)}" for i in range(1, N_TX + 1)],
    "customer_id": customers["customer_id"].values[cust_idx],
    "branch_id": branch,
    "transaction_date": tx_dates,
    "transaction_type": tx_type,
    "channel": channel,
    "amount": amount,
    "status": status,
}).sort_values("transaction_date").reset_index(drop=True)
tx["transaction_id"] = [f"T{str(i).zfill(7)}" for i in range(1, N_TX + 1)]

# ---------------- Inject realistic dirt ----------------
n = len(tx)
tx["transaction_date"] = tx["transaction_date"].dt.strftime("%Y-%m-%d %H:%M:%S")
# 1) missing values
tx.loc[rng.choice(n, int(n * 0.012), replace=False), "amount"] = np.nan
tx.loc[rng.choice(n, int(n * 0.015), replace=False), "channel"] = np.nan
tx.loc[rng.choice(n, int(n * 0.004), replace=False), "branch_id"] = np.nan
# 2) inconsistent text casing / spaces
idx = rng.choice(n, int(n * 0.02), replace=False)
tx.loc[idx, "transaction_type"] = tx.loc[idx, "transaction_type"].str.upper()
idx = rng.choice(n, int(n * 0.02), replace=False)
tx.loc[idx, "status"] = tx.loc[idx, "status"].str.lower() + " "
# 3) negative amounts (sign errors)
tx.loc[rng.choice(n, int(n * 0.003), replace=False), "amount"] *= -1
# 4) extreme outliers (data entry errors, extra zeros)
tx.loc[rng.choice(n, 40, replace=False), "amount"] *= 100
# 5) duplicated rows
dups = tx.sample(int(n * 0.006), random_state=1)
tx = pd.concat([tx, dups]).sample(frac=1, random_state=3).reset_index(drop=True)

customers.to_csv(OUT / "customers.csv", index=False)
branches.to_csv(OUT / "branches.csv", index=False)
tx.to_csv(OUT / "transactions_raw.csv", index=False)
print(f"customers={len(customers):,}  branches={len(branches)}  transactions(raw)={len(tx):,}")
