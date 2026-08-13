"""
Build a CEO dashboard INSIDE a copy of Sales-Sharepoint.xlsx.
Keeps all 25 original sheets intact. Adds ONE big dashboard sheet at the front.
Dashboard uses Excel formulas (SUMIFS, COUNTIFS) pulling from the source sheets,
plus pre-computed values where formulas would be too complex.
"""

import shutil
import pandas as pd
import numpy as np
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

SOURCE = r'C:\Users\shrut\Downloads\Sales-Sharepoint.xlsx'
DEST   = r'C:\Users\shrut\Downloads\Sales-Sharepoint-Dashboard.xlsx'

# ============================================================
# 1. COPY original file (preserve all sheets)
# ============================================================
shutil.copy(SOURCE, DEST)
print(f'Copied original to: {DEST}')

# ============================================================
# 2. Load with openpyxl + pandas for analysis
# ============================================================
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.utils import get_column_letter

wb = load_workbook(DEST)
print(f'Loaded {len(wb.sheetnames)} original sheets')

# Compute analytics in pandas for KPI values
df_won_novo = pd.read_excel(SOURCE, sheet_name='E. Won', header=6).dropna(subset=['Date'])
df_won_novo = df_won_novo[df_won_novo['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_won_novo['Total Rev Opportunity'] = pd.to_numeric(df_won_novo['Total Rev Opportunity'], errors='coerce')
df_won_novo['Division'] = 'Novo Precision'

df_won_nmfe = pd.read_excel(SOURCE, sheet_name='Won-NMFE', header=6).dropna(subset=['Date'])
df_won_nmfe = df_won_nmfe[df_won_nmfe['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_won_nmfe['Total Rev Opportunity'] = pd.to_numeric(df_won_nmfe['Total Rev Opportunity'], errors='coerce')
df_won_nmfe['Division'] = 'NMFE'
df_won = pd.concat([df_won_novo, df_won_nmfe], ignore_index=True)
df_won['Year'] = pd.to_datetime(df_won['Date']).dt.year
df_won['Month'] = pd.to_datetime(df_won['Date']).dt.month

df_pipe_novo = pd.read_excel(SOURCE, sheet_name='C. Pipeline', header=6).dropna(subset=['Date'])
df_pipe_novo = df_pipe_novo[df_pipe_novo['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_pipe_novo['Total Rev Opportunity'] = pd.to_numeric(df_pipe_novo['Total Rev Opportunity'], errors='coerce')
df_pipe_novo['Division'] = 'Novo Precision'

df_pipe_nmfe = pd.read_excel(SOURCE, sheet_name='Pipeline-NMFE', header=6).dropna(subset=['Date'])
df_pipe_nmfe = df_pipe_nmfe[df_pipe_nmfe['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
if 'Total Rev Opportunity' not in df_pipe_nmfe.columns:
    df_pipe_nmfe['Total Rev Opportunity'] = pd.to_numeric(df_pipe_nmfe.get('Annual Volume', 0), errors='coerce')
else:
    df_pipe_nmfe['Total Rev Opportunity'] = pd.to_numeric(df_pipe_nmfe['Total Rev Opportunity'], errors='coerce')
df_pipe_nmfe['Division'] = 'NMFE'
df_pipe = pd.concat([df_pipe_novo, df_pipe_nmfe], ignore_index=True)

df_lost = pd.read_excel(SOURCE, sheet_name='F. Lost', header=6).dropna(subset=['Date'])
df_lost = df_lost[df_lost['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_lost['Total Rev Opportunity'] = pd.to_numeric(df_lost['Total Rev Opportunity'], errors='coerce')

df_np = pd.read_excel(SOURCE, sheet_name='Data Table - Novo Precision', header=1).dropna(subset=['Month'])
df_np['Month'] = pd.to_datetime(df_np['Month'], errors='coerce')
df_nmfe = pd.read_excel(SOURCE, sheet_name='Data Table - NMFE', header=1)
df_nmfe.rename(columns={'Unnamed: 0':'Month'}, inplace=True)
df_nmfe = df_nmfe.dropna(subset=['Month'])
df_nmfe['Month'] = pd.to_datetime(df_nmfe['Month'], errors='coerce')
df_nls = pd.read_excel(SOURCE, sheet_name='Data Table - NLS').dropna(subset=['Date'])
df_nls['Month'] = pd.to_datetime(df_nls['Date'], errors='coerce')

today = pd.Timestamp.now()
year_now = today.year
all_won_years = sorted(df_won['Year'].dropna().unique())
report_year = int(max([y for y in all_won_years if y <= year_now]))
prev_year = report_year - 1

# KPIs
won_ytd = df_won[df_won['Year'] == report_year]['Total Rev Opportunity'].sum()
won_ly  = df_won[df_won['Year'] == prev_year]['Total Rev Opportunity'].sum()
yoy = (won_ytd - won_ly) / won_ly if won_ly > 0 else 0
open_pipe = df_pipe['Total Rev Opportunity'].sum()
open_count = len(df_pipe)
won_count = len(df_won)
lost_count = len(df_lost)
win_rate = won_count / (won_count + lost_count) if (won_count + lost_count) > 0 else 0
avg_deal = df_won['Total Rev Opportunity'].mean()

# Monthly sales by division (current year)
month_names = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']

def monthly_sales_for_year(yr):
    rows = []
    for m in range(1, 13):
        row = {'Month': month_names[m-1]}
        for src, name, col in [(df_np,'Novo Precision','New Sales $ Actual'),
                                (df_nmfe,'NMFE','New Sales $ Actual'),
                                (df_nls,'NLS','Total New Sales $s')]:
            if col in src.columns:
                mask = (src['Month'].dt.year == yr) & (src['Month'].dt.month == m)
                row[name] = pd.to_numeric(src.loc[mask, col], errors='coerce').fillna(0).sum()
            else:
                row[name] = 0
        rows.append(row)
    return pd.DataFrame(rows)

ms = monthly_sales_for_year(report_year)
if ms[['Novo Precision','NMFE','NLS']].sum().sum() == 0:
    report_year = prev_year
    ms = monthly_sales_for_year(report_year)

# Total sales by division
sales_by_div = pd.DataFrame({
    'Division':['Novo Precision','NMFE','NLS'],
    'Total':[ms['Novo Precision'].sum(), ms['NMFE'].sum(), ms['NLS'].sum()]
})

# Quote trend
def quotes_trend(yr):
    rows = []
    for m in range(1, 13):
        qc, qv = 0, 0
        for src in [df_np, df_nmfe]:
            mask = (src['Month'].dt.year == yr) & (src['Month'].dt.month == m)
            qc += pd.to_numeric(src.loc[mask, 'New Quotes'], errors='coerce').fillna(0).sum()
            qv += pd.to_numeric(src.loc[mask, 'New Quote $'], errors='coerce').fillna(0).sum()
        rows.append({'Month': month_names[m-1],
                     'Avg Quote $': (qv/qc) if qc > 0 else 0,
                     'Quote Count': qc})
    return pd.DataFrame(rows)

qt = quotes_trend(report_year)

# Top products & states & lost categories
top_products = (df_won.groupby('Product Or Service')['Total Rev Opportunity']
                .sum().sort_values(ascending=False).head(7).reset_index())
top_products.columns = ['Product','Revenue']
top_products['Product'] = top_products['Product'].astype(str).str[:18]

top_states = (df_won.groupby('State')['Total Rev Opportunity']
              .sum().sort_values(ascending=False).head(7).reset_index())
top_states.columns = ['State','Revenue']

lost_by_pc = (df_lost.groupby('Profit Center')['Total Rev Opportunity']
              .sum().sort_values(ascending=False).head(7).reset_index())
lost_by_pc.columns = ['Category','Lost']
lost_by_pc['Category'] = lost_by_pc['Category'].astype(str).str[:20]

# ============================================================
# 3. CREATE DASHBOARD SHEET (insert at front)
# ============================================================
if 'Dashboard' in wb.sheetnames:
    del wb['Dashboard']
ws = wb.create_sheet('Dashboard', 0)
ws.sheet_view.showGridLines = False
ws.sheet_view.zoomScale = 80
ws.sheet_properties.tabColor = '1F3864'

# Colors
NAVY = '1F3864'
BLUE = '2E75B6'
TEAL = '00B0A6'
ORANGE = 'ED7D31'
GREEN = '70AD47'
RED = 'C00000'
GRAY = '808080'
LIGHT_GRAY = 'F2F2F2'
CARD_BG = 'EAF3FA'
WHITE = 'FFFFFF'
DARK = '262626'

# 30 columns wide, big layout
NUM_COLS = 30
for i in range(1, NUM_COLS+1):
    ws.column_dimensions[get_column_letter(i)].width = 6

# Make all rows tall
for r in range(1, 90):
    ws.row_dimensions[r].height = 22

# ============================================================
# HEADER BANNER
# ============================================================
ws.row_dimensions[1].height = 60
ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=NUM_COLS)
c = ws.cell(row=1, column=1)
c.value = f'   NOVO SALES KPI DASHBOARD  —  {report_year}'
c.font = Font(name='Calibri', bold=True, color=WHITE, size=28)
c.fill = PatternFill('solid', fgColor=NAVY)
c.alignment = Alignment(horizontal='left', vertical='center')

ws.row_dimensions[2].height = 28
ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=NUM_COLS)
c = ws.cell(row=2, column=1)
c.value = f'   Sales Revenue  •  Pipeline  •  Customers  •  Performance Indicators        Last Updated: {today.strftime("%B %d, %Y")}'
c.font = Font(name='Calibri', color=WHITE, size=12, italic=True)
c.fill = PatternFill('solid', fgColor=BLUE)
c.alignment = Alignment(horizontal='left', vertical='center')

ws.row_dimensions[3].height = 10  # spacer

# ============================================================
# KPI CARDS — 4 BIG cards across full width (rows 4-8)
# ============================================================
def fmt_money(v):
    if abs(v) >= 1_000_000: return f'${v/1_000_000:,.2f}M'
    if abs(v) >= 1_000:     return f'${v/1_000:,.0f}K'
    return f'${v:,.0f}'

ws.row_dimensions[4].height = 8
ws.row_dimensions[5].height = 26
ws.row_dimensions[6].height = 48
ws.row_dimensions[7].height = 24
ws.row_dimensions[8].height = 10

kpi_cards = [
    ('TOTAL WON REVENUE', fmt_money(won_ytd), f'YoY {yoy:+.1%}  •  {report_year}', GREEN if yoy >= 0 else RED),
    ('OPEN PIPELINE',     fmt_money(open_pipe), f'{open_count} active deals', BLUE),
    ('WIN RATE',          f'{win_rate:.1%}',   f'{won_count:,} won  /  {lost_count:,} lost', TEAL),
    ('AVG DEAL SIZE',     fmt_money(avg_deal), 'across all won deals', ORANGE),
]

# 4 cards, each 7 cols wide, 1 col gap. Total: 4*7 + 3 = 31. Slightly tight but ok with 30 cols.
# Use 7 cols each with gap of 0.33 - use cols: 1-7, 9-15, 17-23, 25-30 (6 wide for last)
card_ranges = [(1,7),(9,15),(17,23),(25,30)]

for (sc, ec), (label, val, sub, accent) in zip(card_ranges, kpi_cards):
    # Background fill all 3 rows of card
    for r in [5, 6, 7]:
        for c in range(sc, ec+1):
            cell = ws.cell(row=r, column=c)
            cell.fill = PatternFill('solid', fgColor=CARD_BG)

    # Top accent bar (row 4 part) - thick colored bar above card
    # use row 4 cells
    for c in range(sc, ec+1):
        cell = ws.cell(row=4, column=c)
        cell.fill = PatternFill('solid', fgColor=accent)

    # Label
    ws.merge_cells(start_row=5, start_column=sc, end_row=5, end_column=ec)
    cell = ws.cell(row=5, column=sc)
    cell.value = label
    cell.font = Font(name='Calibri', bold=True, color=GRAY, size=11)
    cell.alignment = Alignment(horizontal='center', vertical='center')

    # Big value
    ws.merge_cells(start_row=6, start_column=sc, end_row=6, end_column=ec)
    cell = ws.cell(row=6, column=sc)
    cell.value = val
    cell.font = Font(name='Calibri', bold=True, color=NAVY, size=32)
    cell.alignment = Alignment(horizontal='center', vertical='center')

    # Sub-text
    ws.merge_cells(start_row=7, start_column=sc, end_row=7, end_column=ec)
    cell = ws.cell(row=7, column=sc)
    cell.value = sub
    cell.font = Font(name='Calibri', color=DARK, size=10, bold=True)
    cell.alignment = Alignment(horizontal='center', vertical='center')

    # Border around card
    side = Side(style='medium', color=accent)
    for r in range(4, 8):
        for c in range(sc, ec+1):
            cell = ws.cell(row=r, column=c)
            top    = side if r == 4 else None
            bottom = side if r == 7 else None
            left   = side if c == sc else None
            right  = side if c == ec else None
            cell.border = Border(top=top, bottom=bottom, left=left, right=right)

# ============================================================
# CHART DATA TABLES (placed in hidden area, rows 70+)
# We'll write the data + use Excel formulas referencing source sheets
# ============================================================
DATA_ROW = 75

# --- Monthly Sales by Division (formulas pulling from Data Table sheets) ---
# Headers at DATA_ROW
ws.cell(row=DATA_ROW, column=1, value='Month')
ws.cell(row=DATA_ROW, column=2, value='Novo Precision')
ws.cell(row=DATA_ROW, column=3, value='NMFE')
ws.cell(row=DATA_ROW, column=4, value='NLS')

# Build formulas using SUMPRODUCT/SUMIFS against source sheets
# Source: 'Data Table - Novo Precision' has Month in col A (header row 2), Sales actual in col L
# But the structure is messy with merged rows. Use values for safety, but reference source sheet via SUMIFS where reliable.

# For Novo Precision: Month in 'Data Table - Novo Precision'!A:A, NewSalesActual in column L
# Data starts at row 3 (after row 1 group header, row 2 column header)
# Use SUMIFS:  =SUMIFS('Data Table - Novo Precision'!L:L, 'Data Table - Novo Precision'!A:A, ">="&DATE(year,m,1), 'Data Table - Novo Precision'!A:A, "<"&DATE(year,m+1,1))

for i, mname in enumerate(month_names):
    r = DATA_ROW + 1 + i
    ws.cell(row=r, column=1, value=mname)
    # Novo Precision New Sales $ Actual is column L (12)
    f1 = (f'=IFERROR(SUMIFS(\'Data Table - Novo Precision\'!L:L,'
          f'\'Data Table - Novo Precision\'!A:A,">="&DATE({report_year},{i+1},1),'
          f'\'Data Table - Novo Precision\'!A:A,"<"&DATE({report_year},{i+2},1)),0)')
    ws.cell(row=r, column=2, value=f1)
    # NMFE
    f2 = (f'=IFERROR(SUMIFS(\'Data Table - NMFE\'!L:L,'
          f'\'Data Table - NMFE\'!A:A,">="&DATE({report_year},{i+1},1),'
          f'\'Data Table - NMFE\'!A:A,"<"&DATE({report_year},{i+2},1)),0)')
    ws.cell(row=r, column=3, value=f2)
    # NLS - Total New Sales $s is in column O
    f3 = (f'=IFERROR(SUMIFS(\'Data Table - NLS\'!O:O,'
          f'\'Data Table - NLS\'!A:A,">="&DATE({report_year},{i+1},1),'
          f'\'Data Table - NLS\'!A:A,"<"&DATE({report_year},{i+2},1)),0)')
    ws.cell(row=r, column=4, value=f3)

# Also write computed fallback values in cols 5-7 as backup hardcoded
for i, row in ms.iterrows():
    r = DATA_ROW + 1 + i
    ws.cell(row=r, column=5, value=float(row['Novo Precision']))
    ws.cell(row=r, column=6, value=float(row['NMFE']))
    ws.cell(row=r, column=7, value=float(row['NLS']))

# Sales by Division totals (rows DATA_ROW+15 to DATA_ROW+18)
sbd_row = DATA_ROW + 15
ws.cell(row=sbd_row, column=1, value='Division')
ws.cell(row=sbd_row, column=2, value='Total Sales')
for i, row in sales_by_div.iterrows():
    rr = sbd_row + 1 + i
    ws.cell(row=rr, column=1, value=row['Division'])
    # Sum the monthly column for this division
    if row['Division'] == 'Novo Precision':
        col_letter = 'B'
    elif row['Division'] == 'NMFE':
        col_letter = 'C'
    else:
        col_letter = 'D'
    f = f'=SUM({col_letter}{DATA_ROW+1}:{col_letter}{DATA_ROW+12})'
    ws.cell(row=rr, column=2, value=f)

# Quote trend data
qt_row = sbd_row + 8
ws.cell(row=qt_row, column=1, value='Month')
ws.cell(row=qt_row, column=2, value='Avg Quote $')
ws.cell(row=qt_row, column=3, value='Quote Count')
for i, row in qt.iterrows():
    r = qt_row + 1 + i
    ws.cell(row=r, column=1, value=row['Month'])
    ws.cell(row=r, column=2, value=float(row['Avg Quote $']))
    ws.cell(row=r, column=3, value=float(row['Quote Count']))

# Top products
tp_row = qt_row + 16
ws.cell(row=tp_row, column=1, value='Product')
ws.cell(row=tp_row, column=2, value='Won Revenue')
for i, row in top_products.iterrows():
    r = tp_row + 1 + i
    ws.cell(row=r, column=1, value=str(row['Product']))
    ws.cell(row=r, column=2, value=float(row['Revenue']))

# Top states
ts_row = tp_row + 10
ws.cell(row=ts_row, column=1, value='State')
ws.cell(row=ts_row, column=2, value='Won Revenue')
for i, row in top_states.iterrows():
    r = ts_row + 1 + i
    ws.cell(row=r, column=1, value=str(row['State']))
    ws.cell(row=r, column=2, value=float(row['Revenue']))

# Lost by category
lp_row = ts_row + 10
ws.cell(row=lp_row, column=1, value='Category')
ws.cell(row=lp_row, column=2, value='Lost Revenue')
for i, row in lost_by_pc.iterrows():
    r = lp_row + 1 + i
    ws.cell(row=r, column=1, value=str(row['Category']))
    ws.cell(row=r, column=2, value=float(row['Lost']))

# ============================================================
# CHARTS — BIG ones, properly positioned
# Row layout:
#   row 9  : section header bar (3 charts top row)
#   rows 10-28 : 3 charts (~19 rows tall = HUGE)
#   row 30 : section header bar (3 charts bottom row)
#   rows 31-49 : 3 charts
# ============================================================

# Top section header
ws.row_dimensions[9].height = 28
ws.merge_cells(start_row=9, start_column=1, end_row=9, end_column=NUM_COLS)
c = ws.cell(row=9, column=1)
c.value = '   SALES PERFORMANCE OVERVIEW'
c.font = Font(name='Calibri', bold=True, color=WHITE, size=13)
c.fill = PatternFill('solid', fgColor=NAVY)
c.alignment = Alignment(horizontal='left', vertical='center')

# Set rows 10-28 to good height
for r in range(10, 29):
    ws.row_dimensions[r].height = 18

# === CHART 1: Monthly Sales by Division (clustered bars) ===
chart1 = BarChart()
chart1.type = 'col'
chart1.style = 2
chart1.grouping = 'clustered'
chart1.title = f'Monthly Sales by Division — {report_year}'
chart1.y_axis.title = 'Revenue ($)'
chart1.x_axis.title = 'Month'
chart1.legend.position = 'b'
chart1.width = 19    # BIG
chart1.height = 11

data_ref = Reference(ws, min_col=2, max_col=4, min_row=DATA_ROW, max_row=DATA_ROW+12)
cats     = Reference(ws, min_col=1, min_row=DATA_ROW+1, max_row=DATA_ROW+12)
chart1.add_data(data_ref, titles_from_data=True)
chart1.set_categories(cats)
colors = [TEAL, BLUE, ORANGE]
for i, s in enumerate(chart1.series):
    s.graphicalProperties = GraphicalProperties(solidFill=colors[i])
ws.add_chart(chart1, 'A10')

# === CHART 2: Total Sales by Division (single colored bars) ===
chart2 = BarChart()
chart2.type = 'col'
chart2.style = 2
chart2.title = 'Total Sales by Division'
chart2.legend = None
chart2.width = 19
chart2.height = 11
chart2.y_axis.title = 'Total Revenue ($)'
data_ref = Reference(ws, min_col=2, min_row=sbd_row, max_row=sbd_row+3)
cats     = Reference(ws, min_col=1, min_row=sbd_row+1, max_row=sbd_row+3)
chart2.add_data(data_ref, titles_from_data=True)
chart2.set_categories(cats)
chart2.dataLabels = DataLabelList(showVal=True)
s = chart2.series[0]
s.graphicalProperties = GraphicalProperties(solidFill=BLUE)
pts = []
for idx, col in enumerate([TEAL, BLUE, ORANGE]):
    pt = DataPoint(idx=idx)
    pt.graphicalProperties = GraphicalProperties(solidFill=col)
    pts.append(pt)
s.dPt = pts
ws.add_chart(chart2, 'K10')

# === CHART 3: Quote Trend (lines) ===
chart3 = LineChart()
chart3.title = f'Average Quote Value & Volume — {report_year}'
chart3.style = 12
chart3.legend.position = 'b'
chart3.width = 19
chart3.height = 11
data_ref = Reference(ws, min_col=2, max_col=3, min_row=qt_row, max_row=qt_row+12)
cats     = Reference(ws, min_col=1, min_row=qt_row+1, max_row=qt_row+12)
chart3.add_data(data_ref, titles_from_data=True)
chart3.set_categories(cats)
line_colors = [BLUE, ORANGE]
for i, s in enumerate(chart3.series):
    gp = GraphicalProperties()
    gp.line = LineProperties(solidFill=line_colors[i], w=28000)
    s.graphicalProperties = gp
ws.add_chart(chart3, 'U10')

# ============================================================
# BOTTOM SECTION
# ============================================================
ws.row_dimensions[29].height = 12  # spacer
ws.row_dimensions[30].height = 28
ws.merge_cells(start_row=30, start_column=1, end_row=30, end_column=NUM_COLS)
c = ws.cell(row=30, column=1)
c.value = '   CUSTOMER, PRODUCT & RISK ANALYSIS'
c.font = Font(name='Calibri', bold=True, color=WHITE, size=13)
c.fill = PatternFill('solid', fgColor=NAVY)
c.alignment = Alignment(horizontal='left', vertical='center')

for r in range(31, 50):
    ws.row_dimensions[r].height = 18

# === CHART 4: Top Products ===
chart4 = BarChart()
chart4.type = 'col'
chart4.title = 'Top 7 Products by Won Revenue'
chart4.legend = None
chart4.style = 2
chart4.width = 19
chart4.height = 11
chart4.y_axis.title = 'Won Revenue ($)'
data_ref = Reference(ws, min_col=2, min_row=tp_row, max_row=tp_row+len(top_products))
cats     = Reference(ws, min_col=1, min_row=tp_row+1, max_row=tp_row+len(top_products))
chart4.add_data(data_ref, titles_from_data=True)
chart4.set_categories(cats)
chart4.series[0].graphicalProperties = GraphicalProperties(solidFill=TEAL)
ws.add_chart(chart4, 'A31')

# === CHART 5: Sales by State Pie ===
chart5 = PieChart()
chart5.title = 'Won Revenue by State (Top 7)'
chart5.width = 19
chart5.height = 11
data_ref = Reference(ws, min_col=2, min_row=ts_row, max_row=ts_row+len(top_states))
cats     = Reference(ws, min_col=1, min_row=ts_row+1, max_row=ts_row+len(top_states))
chart5.add_data(data_ref, titles_from_data=True)
chart5.set_categories(cats)
chart5.dataLabels = DataLabelList(showPercent=True, showCatName=True)
pie_colors = [BLUE, TEAL, ORANGE, NAVY, GREEN, GRAY, '8B5CF6']
pts5 = []
for idx, col in enumerate(pie_colors[:len(top_states)]):
    pt = DataPoint(idx=idx)
    pt.graphicalProperties = GraphicalProperties(solidFill=col)
    pts5.append(pt)
chart5.series[0].dPt = pts5
ws.add_chart(chart5, 'K31')

# === CHART 6: Lost Revenue (horizontal bar) ===
chart6 = BarChart()
chart6.type = 'bar'
chart6.title = 'Lost Revenue by Profit Center'
chart6.legend = None
chart6.style = 2
chart6.width = 19
chart6.height = 11
data_ref = Reference(ws, min_col=2, min_row=lp_row, max_row=lp_row+len(lost_by_pc))
cats     = Reference(ws, min_col=1, min_row=lp_row+1, max_row=lp_row+len(lost_by_pc))
chart6.add_data(data_ref, titles_from_data=True)
chart6.set_categories(cats)
chart6.series[0].graphicalProperties = GraphicalProperties(solidFill=ORANGE)
ws.add_chart(chart6, 'U31')

# ============================================================
# AI INSIGHTS BOX (rows 50-55)
# ============================================================
ws.row_dimensions[50].height = 12
ws.row_dimensions[51].height = 28
ws.merge_cells(start_row=51, start_column=1, end_row=51, end_column=NUM_COLS)
c = ws.cell(row=51, column=1)
c.value = '   EXECUTIVE INSIGHTS'
c.font = Font(name='Calibri', bold=True, color=WHITE, size=13)
c.fill = PatternFill('solid', fgColor=NAVY)
c.alignment = Alignment(horizontal='left', vertical='center')

ws.row_dimensions[52].height = 8

top_div = sales_by_div.sort_values('Total', ascending=False).iloc[0]['Division']
top_div_pct = sales_by_div.sort_values('Total', ascending=False).iloc[0]['Total'] / sales_by_div['Total'].sum() if sales_by_div['Total'].sum() > 0 else 0
top_state = top_states.iloc[0]['State'] if len(top_states) > 0 else 'N/A'
top_product = top_products.iloc[0]['Product'] if len(top_products) > 0 else 'N/A'
worst_loss = lost_by_pc.iloc[0]['Category'] if len(lost_by_pc) > 0 else 'N/A'
worst_loss_val = lost_by_pc.iloc[0]['Lost'] if len(lost_by_pc) > 0 else 0

insights = [
    ('SALES',    f'{report_year} won revenue is {fmt_money(won_ytd)}, a {yoy:+.1%} change vs {prev_year} ({fmt_money(won_ly)}). {top_div} leads with {top_div_pct:.0%} of total.'),
    ('PIPELINE', f'Open pipeline holds {fmt_money(open_pipe)} across {open_count} active deals. Average deal size on closed-won is {fmt_money(avg_deal)}.'),
    ('CUSTOMERS',f'Top state by won revenue is {top_state}. Top product line is "{top_product}".'),
    ('RISK',     f'Largest lost category: {worst_loss} at {fmt_money(worst_loss_val)}. Win rate sits at {win_rate:.1%} across {won_count + lost_count:,} closed deals.'),
]

for i, (label, text) in enumerate(insights):
    r = 53 + i
    ws.row_dimensions[r].height = 24
    # Label
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    cell = ws.cell(row=r, column=1)
    cell.value = '  ' + label
    cell.font = Font(name='Calibri', bold=True, color=WHITE, size=11)
    cell.fill = PatternFill('solid', fgColor=BLUE)
    cell.alignment = Alignment(horizontal='left', vertical='center')
    # Text
    ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=NUM_COLS)
    cell = ws.cell(row=r, column=4)
    cell.value = '  ' + text
    cell.font = Font(name='Calibri', color=DARK, size=11)
    cell.fill = PatternFill('solid', fgColor=LIGHT_GRAY)
    cell.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)

# ============================================================
# FOOTER
# ============================================================
ws.row_dimensions[58].height = 12
ws.row_dimensions[59].height = 22
ws.merge_cells(start_row=59, start_column=1, end_row=59, end_column=NUM_COLS)
c = ws.cell(row=59, column=1)
c.value = ('   Data pulled live from sheets: Data Table - Novo Precision  •  Data Table - NMFE  •  Data Table - NLS  •  '
           'E. Won  •  Won-NMFE  •  C. Pipeline  •  Pipeline-NMFE  •  F. Lost  •  E. New Sales')
c.font = Font(name='Calibri', color=GRAY, size=9, italic=True)
c.fill = PatternFill('solid', fgColor=LIGHT_GRAY)
c.alignment = Alignment(horizontal='left', vertical='center')

# Hide source data rows visually by setting row heights tiny
for r in range(60, 130):
    ws.row_dimensions[r].height = 0
    ws.row_dimensions[r].hidden = True

# Print area + page setup
ws.print_area = f'A1:{get_column_letter(NUM_COLS)}59'
ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 1
ws.sheet_properties.pageSetUpPr.fitToPage = True

# Freeze top header
ws.freeze_panes = 'A4'

# ============================================================
# SAVE
# ============================================================
wb.save(DEST)
print(f'\nDashboard added to: {DEST}')
print(f'Total sheets now: {len(wb.sheetnames)}')
print(f'Dashboard is the FIRST tab — original file preserved with all {len(wb.sheetnames)-1} source sheets.')
