"""Build the shareable outputs for the stakeholder (Day 4).

Run from the repository root AFTER notebooks 01, 02 and 03 (they create the database and the CSV tables used here):

    python src/build_reports.py

Creates in reports/:
    stakeholder_summary.xlsx   filterable Excel workbook for a non-technical reader
    visual_report.pdf          one-page visual report (static dashboard)
    looker_data.csv            tidy data file to upload to Looker Studio for the live dashboard
"""
import os
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

DB = os.path.join("data", "processed", "duka.db")
OUT = "reports"
NAVY, TEAL, SAND, RED, GREY = "#264653", "#2a9d8f", "#e9c46a", "#e76f51", "#6b7280"


def load_detail():
    """Completed order lines at month x branch x channel x category grain (revenue, cost, units, lines)."""
    q = """
    SELECT substr(o.order_date, 1, 7) || '-01' AS month, o.branch, o.channel, p.category,
           SUM(i.line_revenue) AS revenue_kes, SUM(i.line_cost) AS cost_kes,
           SUM(i.quantity) AS units, COUNT(*) AS order_lines
    FROM order_items i
    JOIN orders o   ON o.order_id = i.order_id
    JOIN products p ON p.product_id = i.product_id
    WHERE o.status = 'Completed'
    GROUP BY month, o.branch, o.channel, p.category
    ORDER BY month, o.branch, o.channel, p.category"""
    with sqlite3.connect(DB) as con:
        d = pd.read_sql(q, con)
    d["gross_margin_kes"] = d.revenue_kes - d.cost_kes
    return d


def period_table(d, by):
    """H1 2025 versus H1 2026 revenue and margin for the chosen grouping columns."""
    h = d[d.month.str[5:7] <= "06"].copy()
    h["period"] = np.where(h.month.str[:4] == "2025", "r25", "r26")
    t = h.groupby(by + ["period"])[["revenue_kes", "gross_margin_kes"]].sum().unstack("period").fillna(0)
    out = pd.DataFrame({"rev_2025": t[("revenue_kes", "r25")], "rev_2026": t[("revenue_kes", "r26")],
                        "gm_2026": t[("gross_margin_kes", "r26")]}).reset_index()
    return out


# ----------------------------------------------------------------------------- Excel
def build_excel(d, path):
    kpi = pd.read_csv(os.path.join(OUT, "kpi_scorecard.csv"), index_col=0)
    seg = pd.read_csv(os.path.join(OUT, "rfm_segments.csv"))
    promo = pd.read_csv(os.path.join(OUT, "promotion_candidates.csv"))
    bc = period_table(d, ["branch", "category"])
    ch = period_table(d, ["channel"])

    wb = Workbook()
    F = "Arial"
    head_fill = PatternFill("solid", start_color="264653")
    head_font = Font(name=F, bold=True, color="FFFFFF", size=10)
    body = Font(name=F, size=10)

    def write(ws, header, rows, widths, fmts=None, filt=True):
        ws.append(header)
        for c in ws[1]:
            c.font, c.fill = head_font, head_fill
            c.alignment = Alignment(wrap_text=True, vertical="center")
        for r in rows:
            ws.append(r)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.font = body
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        for col, fmt in (fmts or {}).items():
            for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
                for c in row:
                    c.number_format = fmt
        ws.freeze_panes = "A2"
        if filt:
            ws.auto_filter.ref = ws.dimensions
        ws.row_dimensions[1].height = 32

    # 1 Read me
    ws = wb.active; ws.title = "Read me"
    lines = [
        ("Duka Electronics: growth review (H1 2026 vs H1 2025)", True),
        ("Stakeholder summary workbook. All figures are KES. The data is synthetic (see data/README.md).", False),
        ("", False),
        ("How to use: every table has filter arrows on its header row. Click one to filter or sort.", False),
        ("", False),
        ("Definitions", True),
        ("Revenue = quantity x unit price on lines of orders with status Completed (Returned and Cancelled excluded).", False),
        ("Gross margin = revenue minus quantity x unit cost. Margin % = gross margin / revenue.", False),
        ("H1 2025 = 1 Jan to 30 Jun 2025. H1 2026 = 1 Jan to 30 Jun 2026. Growth % = H1 2026 / H1 2025 - 1.", False),
        ("RFM segments use the whole period (Jan 2025 to Jun 2026): Recency, Frequency and Monetary scores of 1 to 5.", False),
        ("", False),
        ("Sheets", True),
        ("KPI scorecard: headline numbers.  Category x Branch: growth and margin for every combination.", False),
        ("Channel: Online, In-store and Phone order.  Customer segments: RFM segments.", False),
        ("Promotion candidates: combinations with margin of at least 25%.  Monthly detail: the data behind everything.", False),
        ("Growth %, margin % and totals are Excel formulas, so they recalculate if you change a number.", False),
    ]
    for i, (t, bold) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=t)
        c.font = Font(name=F, size=12 if i == 1 else 10, bold=bold)
    ws.column_dimensions["A"].width = 120

    # 2 KPI scorecard (values from the notebook; change columns are formulas)
    ws = wb.create_sheet("KPI scorecard")
    rows = []
    for k, r in kpi.iterrows():
        rows.append([k, r["H1 2025"], r["H1 2026"], None, None])
    write(ws, ["KPI", "H1 2025", "H1 2026", "Change", "Change %"], rows, [46, 14, 14, 14, 12], {2: "#,##0.00", 3: "#,##0.00", 4: "#,##0.00;[Red]-#,##0.00", 5: "0.0%"}, filt=False)
    for i, k in enumerate(kpi.index, 2):
        ws.cell(row=i, column=4, value=f"=C{i}-B{i}")
        if "%" in k:   # rates and shares: show the change in percentage points, not a percentage change
            ws.cell(row=i, column=5, value="n/a (points)")
        else:
            ws.cell(row=i, column=5, value=f"=C{i}/B{i}-1")
        for col in (4, 5): ws.cell(row=i, column=col).font = body
    ws.cell(row=len(kpi) + 3, column=1, value="Rows with % in the name are rates or shares: the Change column is a change in percentage points.").font = Font(name=F, italic=True, size=9)

    # 3 Category x Branch
    ws = wb.create_sheet("Category x Branch")
    rows = [[r.branch, r.category, r.rev_2025, r.rev_2026, r.gm_2026, None, None, None] for r in bc.itertuples()]
    write(ws, ["Branch", "Category", "H1 2025 revenue (KES)", "H1 2026 revenue (KES)", "H1 2026 gross margin (KES)",
               "Revenue change (KES)", "Growth %", "Margin % (H1 2026)"], rows, [14, 14, 18, 18, 20, 18, 12, 16],
          {3: "#,##0", 4: "#,##0", 5: "#,##0", 6: "#,##0;[Red]-#,##0", 7: "0.0%;[Red]-0.0%", 8: "0.0%"})
    n = len(bc)
    for i in range(2, n + 2):
        ws.cell(row=i, column=6, value=f"=D{i}-C{i}"); ws.cell(row=i, column=7, value=f"=IF(C{i}=0,\"\",D{i}/C{i}-1)")
        ws.cell(row=i, column=8, value=f"=IF(D{i}=0,\"\",E{i}/D{i})")
        for col in (6, 7, 8): ws.cell(row=i, column=col).font = body
    t = n + 2
    ws.cell(row=t, column=1, value="Total (visible rows)").font = Font(name=F, bold=True, size=10)
    for col, L in ((3, "C"), (4, "D"), (5, "E"), (6, "F")):
        c = ws.cell(row=t, column=col, value=f"=SUBTOTAL(109,{L}2:{L}{n + 1})"); c.font = Font(name=F, bold=True, size=10); c.number_format = "#,##0"
    c = ws.cell(row=t, column=7, value=f"=D{t}/C{t}-1"); c.number_format = "0.0%"; c.font = Font(name=F, bold=True, size=10)
    c = ws.cell(row=t, column=8, value=f"=E{t}/D{t}"); c.number_format = "0.0%"; c.font = Font(name=F, bold=True, size=10)

    # 4 Channel
    ws = wb.create_sheet("Channel")
    rows = [[r.channel, r.rev_2025, r.rev_2026, r.gm_2026, None, None, None] for r in ch.itertuples()]
    write(ws, ["Channel", "H1 2025 revenue (KES)", "H1 2026 revenue (KES)", "H1 2026 gross margin (KES)", "Revenue change (KES)", "Growth %", "Margin % (H1 2026)"],
          rows, [16, 20, 20, 22, 20, 12, 16], {2: "#,##0", 3: "#,##0", 4: "#,##0", 5: "#,##0;[Red]-#,##0", 6: "0.0%;[Red]-0.0%", 7: "0.0%"}, filt=False)
    for i in range(2, len(ch) + 2):
        ws.cell(row=i, column=5, value=f"=C{i}-B{i}"); ws.cell(row=i, column=6, value=f"=C{i}/B{i}-1"); ws.cell(row=i, column=7, value=f"=D{i}/C{i}")
        for col in (5, 6, 7): ws.cell(row=i, column=col).font = body

    # 5 Customer segments
    ws = wb.create_sheet("Customer segments")
    rows = [[r.segment, int(r.customers), r.revenue_kes, round(r.avg_recency_days), round(r.avg_orders, 1), None, None] for r in seg.itertuples()]
    write(ws, ["RFM segment", "Customers", "Revenue (KES, Jan 2025 to Jun 2026)", "Avg days since last order", "Avg orders", "Share of customers", "Share of revenue"],
          rows, [18, 12, 26, 18, 12, 18, 16], {2: "#,##0", 3: "#,##0", 4: "0", 5: "0.0", 6: "0.0%", 7: "0.0%"}, filt=False)
    m = len(seg) + 1
    for i in range(2, m + 1):
        ws.cell(row=i, column=6, value=f"=B{i}/SUM($B$2:$B${m})"); ws.cell(row=i, column=7, value=f"=C{i}/SUM($C$2:$C${m})")
        for col in (6, 7): ws.cell(row=i, column=col).font = body
    ws.cell(row=m + 1, column=1, value="Total").font = Font(name=F, bold=True, size=10)
    for col, L in ((2, "B"), (3, "C")):
        c = ws.cell(row=m + 1, column=col, value=f"=SUM({L}2:{L}{m})"); c.font = Font(name=F, bold=True, size=10); c.number_format = "#,##0"

    # 6 Promotion candidates
    ws = wb.create_sheet("Promotion candidates")
    rows = [[r.branch, r.category, r.rev_2026_m, r.growth_pct / 100, r.margin_pct / 100, r.gross_margin_m] for r in promo.itertuples()]
    write(ws, ["Branch", "Category", "H1 2026 revenue (KES m)", "Growth %", "Margin %", "H1 2026 gross margin (KES m)"], rows,
          [14, 14, 20, 12, 12, 24], {3: "0.00", 4: "0.0%;[Red]-0.0%", 5: "0.0%", 6: "0.00"})

    # 7 Monthly detail
    ws = wb.create_sheet("Monthly detail")
    rows = [[r.month, r.branch, r.channel, r.category, r.revenue_kes, r.cost_kes, None, r.units, r.order_lines] for r in d.itertuples()]
    write(ws, ["Month", "Branch", "Channel", "Category", "Revenue (KES)", "Cost (KES)", "Gross margin (KES)", "Units", "Order lines"],
          rows, [12, 12, 14, 14, 16, 14, 18, 10, 12], {5: "#,##0", 6: "#,##0", 7: "#,##0", 8: "#,##0", 9: "#,##0"})
    for i in range(2, len(d) + 2):
        ws.cell(row=i, column=7, value=f"=E{i}-F{i}").font = body
    wb.save(path)


# ----------------------------------------------------------------------------- one-page visual report
def build_visual_report(d, path):
    kpi = pd.read_csv(os.path.join(OUT, "kpi_scorecard.csv"), index_col=0)
    seg = pd.read_csv(os.path.join(OUT, "rfm_segments.csv")).sort_values("revenue_kes")
    cat = period_table(d, ["category"]).assign(g=lambda t: t.rev_2026 - t.rev_2025).sort_values("g")
    br = period_table(d, ["branch"]).assign(g=lambda t: t.rev_2026 - t.rev_2025).sort_values("g")
    chn = period_table(d, ["channel"]).assign(g=lambda t: t.rev_2026 - t.rev_2025)
    mon = d.groupby("month").revenue_kes.sum() / 1e6
    mon.index = pd.to_datetime(mon.index)

    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})
    fig = plt.figure(figsize=(16.5, 11.7))
    fig.patch.set_facecolor("white")
    fig.text(0.04, 0.955, "Duka Electronics: where is growth coming from?", fontsize=24, fontweight="bold", color=NAVY)
    fig.text(0.04, 0.925, "H1 2026 versus H1 2025, Completed orders, KES. Synthetic data. Stakeholder: Head of Commercial.", fontsize=12, color=GREY)

    tiles = [("Revenue", f"KES {kpi.loc['Revenue (KES m)', 'H1 2026']:.1f}m", f"{kpi.loc['Revenue (KES m)', 'Change %']:+.1f}% vs H1 2025"),
             ("Gross margin", f"{kpi.loc['Gross margin %', 'H1 2026']:.1f}%", f"{kpi.loc['Gross margin %', 'Change']:+.1f} points"),
             ("Completed orders", f"{kpi.loc['Completed orders', 'H1 2026']:,.0f}", f"{kpi.loc['Completed orders', 'Change %']:+.1f}%"),
             ("Average order value", f"KES {kpi.loc['Average order value (KES)', 'H1 2026']:,.0f}", f"{kpi.loc['Average order value (KES)', 'Change %']:+.1f}%"),
             ("Online share of revenue", f"{kpi.loc['Online share of revenue %', 'H1 2026']:.1f}%", f"{kpi.loc['Online share of revenue %', 'Change']:+.1f} points")]
    for i, (lab, val, delta) in enumerate(tiles):
        ax = fig.add_axes([0.04 + i * 0.1895, 0.80, 0.18, 0.105]); ax.axis("off")
        ax.add_patch(plt.Rectangle((0, 0), 1, 1, color="#f3f4f6", transform=ax.transAxes))
        ax.text(0.06, 0.74, lab, fontsize=12, color=GREY, transform=ax.transAxes)
        ax.text(0.06, 0.34, val, fontsize=22, fontweight="bold", color=NAVY, transform=ax.transAxes)
        neg = delta.startswith("-")
        ax.text(0.06, 0.08, delta, fontsize=12, color=RED if neg else TEAL, fontweight="bold", transform=ax.transAxes)

    ax = fig.add_axes([0.06, 0.50, 0.55, 0.24])
    ax.plot(mon.index, mon.values, color=NAVY, marker="o", lw=2)
    ax.fill_between(mon.index, mon.values, color=NAVY, alpha=0.08)
    ax.set_title("Monthly revenue (KES m): strong Nov-Dec peak, so compare H1 with H1", loc="left", fontsize=13, fontweight="bold", color=NAVY)
    ax.set_ylim(0, mon.max() * 1.15)
    ax.annotate("Nov-Dec 2025 peak", (pd.Timestamp("2025-12-01"), mon.loc["2025-12-01"]), xytext=(-10, 8), textcoords="offset points", ha="right", fontsize=10, color=GREY)

    ax = fig.add_axes([0.70, 0.50, 0.27, 0.24])
    colors = [TEAL if v >= 0 else RED for v in cat.g / 1e6]
    ax.barh(cat.category, cat.g / 1e6, color=colors)
    for y, (g, a, b) in enumerate(zip(cat.g / 1e6, cat.rev_2025, cat.rev_2026)):
        ax.text(g + 0.1, y, f"{g:+.1f}m ({100 * (b / a - 1):+.0f}%)", va="center", fontsize=10)
    ax.set_title("Revenue change by category (KES m)", loc="left", fontsize=13, fontweight="bold", color=NAVY); ax.set_xlim(0, 7)

    ax = fig.add_axes([0.06, 0.12, 0.25, 0.28])
    colors = [TEAL if v >= 0 else RED for v in br.g / 1e6]
    ax.barh(br.branch, br.g / 1e6, color=colors)
    for y, (g, a, b) in enumerate(zip(br.g / 1e6, br.rev_2025, br.rev_2026)):
        ax.text(max(g, 0) + 0.1, y, f"{g:+.1f}m ({100 * (b / a - 1):+.0f}%)", va="center", ha="left", fontsize=10)
    ax.axvline(0, color=GREY, lw=0.8); ax.set_xlim(-1.5, 7)
    ax.set_title("Revenue change by branch (KES m)", loc="left", fontsize=13, fontweight="bold", color=NAVY)

    ax = fig.add_axes([0.38, 0.12, 0.22, 0.28])
    chn = chn.sort_values("g")
    ax.bar(chn.channel, chn.g / 1e6, color=[TEAL if v >= 0 else RED for v in chn.g])
    for x, g in enumerate(chn.g / 1e6):
        ax.text(x, g + (0.4 if g >= 0 else -1.2), f"{g:+.1f}m", ha="center", fontsize=11, fontweight="bold")
    ax.axhline(0, color=GREY, lw=0.8); ax.set_ylim(-3, 16)
    ax.set_title("Revenue change by channel (KES m)", loc="left", fontsize=13, fontweight="bold", color=NAVY)

    ax = fig.add_axes([0.70, 0.12, 0.27, 0.28])
    tot = seg.revenue_kes.sum()
    ax.barh(seg.segment, 100 * seg.revenue_kes / tot, color=SAND)
    for y, (p, c) in enumerate(zip(100 * seg.revenue_kes / tot, seg.customers)):
        ax.text(p + 0.8, y, f"{p:.0f}% of revenue ({int(c)} customers)", va="center", fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_title("Customer segments (RFM): share of revenue", loc="left", fontsize=13, fontweight="bold", color=NAVY)

    fig.text(0.04, 0.055, "What it means:  Growth is broad and profitable (+15.6% revenue, margin up 0.9 points). Smart Home and Phones each supply about 31% of it. "
             "Online added KES 13m; stores are flat.", fontsize=12, color=NAVY)
    fig.text(0.04, 0.03, "Watch:  Nakuru is the only branch that shrank (-6.5%).  Act:  shift promotion budget to Audio, Smart Home and Accessories; do not discount laptops 15%; win back 'At risk' customers.",
             fontsize=12, color=NAVY)
    fig.text(0.04, 0.008, "Source: Duka Electronics synthetic data (src/generate_data.py), cleaned in notebook 01. Revenue = Completed orders only.", fontsize=9, color=GREY)
    fig.savefig(path, format="pdf"); plt.close(fig)


if __name__ == "__main__":
    for f in ("kpi_scorecard.csv", "rfm_segments.csv", "promotion_candidates.csv"):
        if not os.path.exists(os.path.join(OUT, f)):
            raise SystemExit(f"Missing reports/{f}: run notebooks 01, 02 and 03 first.")
    detail = load_detail()
    out = detail.rename(columns={"revenue_kes": "revenue", "cost_kes": "cost", "gross_margin_kes": "gross_margin"})
    out.to_csv(os.path.join(OUT, "looker_data.csv"), index=False)
    build_excel(detail, os.path.join(OUT, "stakeholder_summary.xlsx"))
    build_visual_report(detail, os.path.join(OUT, "visual_report.pdf"))
    print("Wrote looker_data.csv, stakeholder_summary.xlsx and visual_report.pdf in reports/")
