# 🏦 Banking Transactions & Customer Behavior Analysis (Python & SQL)

An end-to-end banking analytics project that analyzes customer transaction patterns, financial activity, and branch performance using **Python** and **SQL**, with a dashboard design (HTML mockup and Power BI build guide).

> **Note:** The dataset is **synthetic**, generated with Python to mimic real banking data, including realistic data-quality issues. No real customer data is used.

## 🎯 Business Questions
1. How do transaction volume and value change month by month?
2. Which branches perform best, and which need attention?
3. Which customers generate most of the value, and which are at risk of leaving?
4. How do customers use different channels (ATM, branch, mobile, online, POS)?
5. Where do failed transactions concentrate?

## 🛠️ Tools
| Stage | Tools |
|---|---|
| Data generation & cleaning | Python (pandas, numpy) |
| Analysis & visualization | Python (matplotlib), RFM segmentation |
| Querying | SQL (CTEs, window functions: RANK, LAG, NTILE, running totals) |
 

## 📁 Project Structure
```
├── python/
│   ├── 01_generate_data.py        # builds raw (dirty) dataset
│   └── 02_clean_and_analyze.py    # cleaning, EDA, RFM, branch performance, SQLite DB
├── sql/banking_analysis.sql       # 14 analysis queries
├── charts/                        # exported analysis charts
├── docs/
│   ├── PowerBI_Guide.md           # data model, DAX measures, 
```

## ▶️ How to Run
```bash
pip install pandas numpy matplotlib
python python/01_generate_data.py
python python/02_clean_and_analyze.py
```
This creates `data/raw/`, the full `data/clean/` files, the charts, and `data/banking.db`. Then run the queries in `sql/banking_analysis.sql` on `data/banking.db` (for example with DB Browser for SQLite).

## 🧹 Data Cleaning (150,900 → 148,169 rows)
| Issue | Action | Rows |
|---|---|---|
| Duplicate transactions | Removed | 900 |
| Missing amount | Dropped | 1,800 |
| Missing channel | Filled with "Unknown" | 2,233 |
| Missing branch | Imputed from customer's home branch | 591 |
| Negative amounts (sign errors) | Converted to absolute value | 446 |
| Extreme outliers (data-entry errors) | Removed | 31 |
| Inconsistent text (casing/spaces) | Standardized | all rows |

## 🔍 Key Findings
- Total completed value is about **EGP 485M** across 148K transactions and about 4,970 active customers; the failure rate is **3.5%**.
- **Seasonality:** the peak month was December 2024 (about EGP 24.8M) and the lowest was February 2025 (about EGP 16.0M).
- **Deposits** make up about 42% of total value, followed by transfers (about 29%).
- **Cairo – Downtown** is the top branch (about EGP 82M, around 17% of total value); **Kafr El-Sheikh** has the lowest value per customer.
- **Customer concentration:** the top 25% of customers generate about **69%** of total value; VIP customers average about EGP 514K each.
- **RFM segmentation** separates Champions, Loyal, Regular, New/Promising, At Risk, and Lost/Inactive customers.

## 💡 Recommendations
- Run retention campaigns for high-value customers whose recency is dropping.
- Investigate branches with high failure rates or low value per customer.
- Push digital channels for bill payments and transfers to reduce branch load.
- Plan liquidity and staffing for peak months and for the 1st and 25th–30th of each month.

## 📊 Dashboard Design
`docs/dashboard_mockup.html` is an interactive HTML mockup of the planned dashboard (Overview, Branches, Channels, Customers) with filters for year, region, segment, and transaction type. `docs/PowerBI_Guide.md` documents the data model and DAX measures for building it in Power BI. The Power BI report itself is a planned next step.

## 👩‍💻 Author
**Salma Mohsen Thabit**, Computer Science Master's student, Data Analysis
[LinkedIn](https://linkedin.com/in/salma-thabit-45aa88239)
