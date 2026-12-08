# Duka Electronics growth review (Capstone Track A: Retail and E-commerce)

**Where is Duka's growth coming from, and where should the H2 2026 promotion and stock budget go to keep it?**

An end-to-end analytics project for the Head of Commercial at Duka Electronics Retail Group (five branches plus online and phone sales). It covers the full lifecycle: Ask, Prepare, Process, Analyse (SQL and Python), Share and Act. All data is synthetic and every customer is fictional.

## Business problem

The business grew in H1 2026, but nobody has checked what is driving the growth, whether it is profitable, or whether online sales are replacing store sales. The Head of Commercial must decide how to split the H2 2026 budget across categories, branches, channels and customer segments, and whether to expand the loyalty programme. The full brief is in [`reports/project_brief.md`](reports/project_brief.md).

## Key findings (H1 2026 versus H1 2025, Completed orders)

- **Growth is real and profitable:** revenue KES 111.0m versus 96.0m (+15.6%); gross margin 19.3% (+0.9 points).
- **It comes from more orders, not bigger baskets:** orders +20.6%, active customers +44%, average order value -4.1%.
- **Smart Home (+55%) and Audio (+37%) grow fastest and earn 28% to 33% margins.** Phones add a lot in KES at 18% margin. Laptops are flat (+0.6%) at 9.9% margin, and 15% laptop discounts sell below cost.
- **Online added KES 13.3m at the same margin as stores** (about 19%); stores are flat overall. **Nakuru is the only branch that shrank** (-6.5%).
- **478 "Champions" (24% of customers) generate 54% of revenue.** 338 "At risk" customers hold 16% of revenue.
- **Loyalty members spend 12.6% more per order** (KES 3,610; p < 0.001 in Welch's t-test and Mann-Whitney), a small effect (d about 0.1) that is observational, not proven causal.
- **Recommendations:** promote Audio, Smart Home and Accessories; stop 15% laptop discounts; win back the At risk segment; review Nakuru; pilot loyalty expansion. Estimated gain about KES 1.2m gross margin per half-year (a scenario, not a forecast). See [`reports/executive_summary.pdf`](reports/executive_summary.pdf).

## Dashboard and reports

| Output | Where |
|---|---|
| One-page visual report (static dashboard) | [`reports/visual_report.pdf`](reports/visual_report.pdf) |
| Live Looker Studio dashboard | [Open the dashboard](https://datastudio.google.com/reporting/07dbbfbc-6a32-4d43-a19d-4f6272bcf73b) (data file: [`reports/looker_data.csv`](reports/looker_data.csv)) |
| Executive summary (2 pages) | [`reports/executive_summary.pdf`](reports/executive_summary.pdf) and `.md` |
| Slides (10 slides) | [`reports/slides.pdf`](reports/slides.pdf) |
| Filterable Excel summary for stakeholders | [`reports/stakeholder_summary.xlsx`](reports/stakeholder_summary.xlsx) |

## Tools

Python 3 (pandas, NumPy, SciPy, Matplotlib, seaborn, openpyxl), SQLite and SQL (JOIN, GROUP BY with HAVING, CTEs, window functions), Jupyter notebooks, Looker Studio, Excel, Git and GitHub.

## Repository structure

```
plp-capstone-a-stanley-ngugi/
├── README.md                     this file
├── requirements.txt              every library used
├── data/
│   └── README.md                 source, licence, grain of each table, Ethics and Privacy Statement
├── src/
│   ├── generate_data.py          seeded generator for the synthetic raw data
│   ├── cleaning.py               clean_data() returns clean tables and a cleaning log; audit_raw(); load_to_sqlite()
│   ├── analysis.py               loads the named queries from sql/queries.sql
│   └── build_reports.py          builds the Excel summary, visual report and Looker data file
├── notebooks/
│   ├── 01_cleaning.ipynb         six-dimension quality audit, cleaning log, load to SQLite
│   ├── 02_eda.ipynb              univariate, bivariate and segmentation EDA, KPI scorecard
│   └── 03_analysis.ipynb         SQL results (pd.read_sql), RFM, loyalty significance test, promotion targets
├── sql/
│   └── queries.sql               nine commented queries (JOIN, GROUP BY + HAVING, window functions)
└── reports/
    ├── project_brief.md, cleaning_log.csv, kpi_scorecard.csv, rfm_segments.csv, promotion_candidates.csv
    ├── executive_summary.pdf / .md, visual_report.pdf, slides.pdf (+ slides.pptx)
    ├── stakeholder_summary.xlsx, looker_data.csv
    └── figures/                  charts saved by the notebooks
```

## How to run

Run from a terminal (Python 3.10 or newer). The raw data and database are not committed; the notebooks rebuild them.

```bash
git clone https://github.com/SWNgugi/plp-capstone-a-stanley-ngugi.git
cd plp-capstone-a-stanley-ngugi
python -m venv .venv
source .venv/bin/activate            # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt

cd notebooks
jupyter nbconvert --to notebook --execute --inplace 01_cleaning.ipynb
jupyter nbconvert --to notebook --execute --inplace 02_eda.ipynb
jupyter nbconvert --to notebook --execute --inplace 03_analysis.ipynb
cd ..
python src/build_reports.py          # optional: rebuilds the Excel file, visual report and Looker data
```

Or open each notebook in Jupyter and choose Kernel, then Restart and Run All, in the order 01, 02, 03. Every number in the reports can be traced to these notebooks.

## Definitions

Revenue = quantity x unit price on lines of Completed orders (Returned and Cancelled excluded). Gross margin = revenue minus quantity x unit cost. H1 2026 = 1 Jan to 30 Jun 2026; H1 2025 = the same months of 2025.

## Author

Stanley Ngugi, data analytics capstone, Power Learn Project. GitHub: [SWNgugi](https://github.com/SWNgugi). LinkedIn: [stanleywanyoikengugi](https://www.linkedin.com/in/stanleywanyoikengugi).
