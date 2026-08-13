import pandas as pd
import numpy as np
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, LineChart, PieChart, Reference, BarChart3D
from openpyxl.chart.label import DataLabelList
from openpyxl.utils import get_column_letter
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.fill import ColorChoice

file = r'C:\Users\shrut\Downloads\Sales-Sharepoint.xlsx'

# ============================================================
# LOAD DATA
# ============================================================
df_np = pd.read_excel(file, sheet_name='Data Table - Novo Precision', header=1)
df_np = df_np[['Month','New RFQ','New Quotes','New Quote $','Avg Quote $','New Order $ Actual',
               'New Sales $ Actual','New Sales $ Goal','Total Sales$','Marketing $ Spend']].copy()
df_np = df_np.dropna(subset=['Month'])
df_np['Division'] = 'Novo Precision'
df_np['Month'] = pd.to_datetime(df_np['Month'], errors='coerce')

df_nmfe = pd.read_excel(file, sheet_name='Data Table - NMFE', header=1)
df_nmfe.rename(columns={'Unnamed: 0':'Month'}, inplace=True)
df_nmfe = df_nmfe[['Month','New RFQ','New Quotes','New Quote $','Avg Quote $','New Order $ Actual',
                    'New Sales $ Actual','New Sales $ Goal','Total Sales$','Marketing $ Spend']].copy()
df_nmfe = df_nmfe.dropna(subset=['Month'])
df_nmfe['Division'] = 'NMFE'
df_nmfe['Month'] = pd.to_datetime(df_nmfe['Month'], errors='coerce')

df_nls = pd.read_excel(file, sheet_name='Data Table - NLS')
df_nls = df_nls.dropna(subset=['Date'])
df_nls['Date'] = pd.to_datetime(df_nls['Date'], errors='coerce')
df_nls = df_nls.rename(columns={'Date':'Month','Website Visits':'WebsiteVisits','RFQs':'New RFQ',
                                  '#Quotes':'New Quotes','$Quotes':'New Quote $',
                                  'Total New Sales $s':'New Sales $ Actual',
                                  'Total Sales $':'Total Sales$',
                                  'Total Marketing Spend':'Marketing $ Spend'})
df_nls['Division'] = 'NLS'

# Won deals (Novo + NMFE)
df_won_novo = pd.read_excel(file, sheet_name='E. Won', header=6)
df_won_novo = df_won_novo.dropna(subset=['Date'])
df_won_novo = df_won_novo[df_won_novo['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_won_novo['Division'] = 'Novo Precision'

df_won_nmfe = pd.read_excel(file, sheet_name='Won-NMFE', header=6)
df_won_nmfe = df_won_nmfe.dropna(subset=['Date'])
df_won_nmfe = df_won_nmfe[df_won_nmfe['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_won_nmfe['Division'] = 'NMFE'

df_won = pd.concat([df_won_novo, df_won_nmfe], ignore_index=True)
df_won['Date'] = pd.to_datetime(df_won['Date'], errors='coerce')
df_won['Total Rev Opportunity'] = pd.to_numeric(df_won['Total Rev Opportunity'], errors='coerce')
df_won['Year'] = df_won['Date'].dt.year

# Pipeline (open)
df_pipe_novo = pd.read_excel(file, sheet_name='C. Pipeline', header=6)
df_pipe_novo = df_pipe_novo.dropna(subset=['Date'])
df_pipe_novo = df_pipe_novo[df_pipe_novo['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_pipe_novo['Division'] = 'Novo Precision'
df_pipe_nmfe = pd.read_excel(file, sheet_name='Pipeline-NMFE', header=6)
df_pipe_nmfe = df_pipe_nmfe.dropna(subset=['Date'])
df_pipe_nmfe = df_pipe_nmfe[df_pipe_nmfe['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_pipe_nmfe['Division'] = 'NMFE'
df_pipe = pd.concat([df_pipe_novo, df_pipe_nmfe], ignore_index=True)
df_pipe['Total Rev Opportunity'] = pd.to_numeric(df_pipe['Total Rev Opportunity'], errors='coerce')

# Lost
df_lost_novo = pd.read_excel(file, sheet_name='F. Lost', header=6)
df_lost_novo = df_lost_novo.dropna(subset=['Date'])
df_lost_novo = df_lost_novo[df_lost_novo['Date'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
df_lost = df_lost_novo
df_lost['Total Rev Opportunity'] = pd.to_numeric(df_lost['Total Rev Opportunity'], errors='coerce')

# Sales
df_sales = pd.read_excel(file, sheet_name='E.  New Sales').iloc[:, :9].copy()
df_sales.columns = ['SalesDate','CompanyName','SalesAmount','Paid','Organic','Direct','Referral','Repeat','Called']
df_sales = df_sales.dropna(subset=['SalesDate'])
df_sales = df_sales[df_sales['SalesDate'].apply(lambda x: isinstance(x, (datetime, pd.Timestamp)))]
for c in ['SalesAmount','Paid','Organic','Direct','Referral','Repeat','Called']:
    df_sales[c] = pd.to_numeric(df_sales[c], errors='coerce').fillna(0)
df_sales['SalesDate'] = pd.to_datetime(df_sales['SalesDate'])
df_sales['Year'] = df_sales['SalesDate'].dt.year
df_sales['MonthNum'] = df_sales['SalesDate'].dt.month

# ============================================================
# COMPUTE KPIs
# ============================================================
today = pd.Timestamp.now()
current_year = today.year

# Use most recent year that has data
all_years = sorted(df_won['Year'].dropna().unique())
report_year = int(max([y for y in all_years if y <= current_year]))
prev_year = report_year - 1

# Top KPIs
won_ytd = df_won[df_won['Year'] == report_year]['Total Rev Opportunity'].sum()
won_ly = df_won[df_won['Year'] == prev_year]['Total Rev Opportunity'].sum()
yoy_growth = (won_ytd - won_ly) / won_ly if won_ly > 0 else 0

open_pipeline = df_pipe['Total Rev Opportunity'].sum()
open_count = len(df_pipe)

won_count = len(df_won)
lost_count = len(df_lost)
win_rate = won_count / (won_count + lost_count) if (won_count + lost_count) > 0 else 0
avg_deal = df_won['Total Rev Opportunity'].mean()

total_marketing = (df_np['Marketing $ Spend'].sum() + df_nmfe['Marketing $ Spend'].sum() + df_nls['Marketing $ Spend'].fillna(0).sum())
roi = (won_ytd / total_marketing) if total_marketing > 0 else 0

# Monthly data for report year - combine divisions
month_names = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']

def monthly_by_div(year):
    rows = []
    for m in range(1, 13):
        row = {'Month': month_names[m-1]}
        for df_div, name in [(df_np,'Novo Precision'),(df_nmfe,'NMFE'),(df_nls,'NLS')]:
            mask = (df_div['Month'].dt.year == year) & (df_div['Month'].dt.month == m)
            sub = df_div[mask]
            row[name] = pd.to_numeric(sub['New Sales $ Actual'], errors='coerce').fillna(0).sum() if 'New Sales $ Actual' in sub.columns else 0
        rows.append(row)
    return pd.DataFrame(rows)

monthly_sales = monthly_by_div(report_year)
if monthly_sales[['Novo Precision','NMFE','NLS']].sum().sum() == 0:
    monthly_sales = monthly_by_div(prev_year)
    report_year = prev_year

# Sales by Division (totals)
sales_by_div = pd.DataFrame({
    'Division': ['Novo Precision','NMFE','NLS'],
    'Sales': [
        monthly_sales['Novo Precision'].sum(),
        monthly_sales['NMFE'].sum(),
        monthly_sales['NLS'].sum()
    ]
})

# Avg Quote $ and Quote Count by month (combined Novo+NMFE)
def quotes_by_month(year):
    rows = []
    for m in range(1, 13):
        row = {'Month': month_names[m-1]}
        qcount = 0
        qval = 0
        for df_div in [df_np, df_nmfe]:
            mask = (df_div['Month'].dt.year == year) & (df_div['Month'].dt.month == m)
            sub = df_div[mask]
            qcount += pd.to_numeric(sub['New Quotes'], errors='coerce').fillna(0).sum()
            qval += pd.to_numeric(sub['New Quote $'], errors='coerce').fillna(0).sum()
        row['Quote Count'] = qcount
        row['Avg Quote $'] = (qval / qcount) if qcount > 0 else 0
        rows.append(row)
    return pd.DataFrame(rows)

quote_monthly = quotes_by_month(report_year)

# Top 7 Products/Services by Won Revenue
top_products = df_won.groupby('Product Or Service')['Total Rev Opportunity'].sum().sort_values(ascending=False).head(7).reset_index()
top_products.columns = ['Product','Revenue']
top_products['Product'] = top_products['Product'].astype(str).str[:20]

# Sales by State (top 7) for pie chart
sales_by_state = df_won.groupby('State')['Total Rev Opportunity'].sum().sort_values(ascending=False).head(7).reset_index()
sales_by_state.columns = ['State','Revenue']
total_state_rev = sales_by_state['Revenue'].sum()
sales_by_state['Pct'] = sales_by_state['Revenue'] / total_state_rev

# Lost deals by reason / profit center
lost_by_pc = df_lost.groupby('Profit Center')['Total Rev Opportunity'].sum().sort_values(ascending=False).head(7).reset_index()
lost_by_pc.columns = ['Category','Lost Revenue']

print(f'Report Year: {report_year}')
print(f'Won YTD: ${won_ytd:,.0f}')
print(f'YoY: {yoy_growth:.1%}')
print(f'Open Pipeline: ${open_pipeline:,.0f}')
print(f'Win Rate: {win_rate:.1%}')
print(f'Avg Deal: ${avg_deal:,.0f}')

# ============================================================
# BUILD DASHBOARD
# ============================================================
wb = Workbook()
ws = wb.active
ws.title = 'Sales Dashboard'
ws.sheet_view.showGridLines = False
ws.sheet_view.zoomScale = 90

# Color palette - clean, professional
NAVY = '1F3864'
BLUE = '2E75B6'
TEAL = '00B0A6'
ORANGE = 'ED7D31'
GREEN = '70AD47'
GRAY = 'A6A6A6'
LIGHT_GRAY = 'F2F2F2'
DARK = '404040'
WHITE = 'FFFFFF'
KPI_BG = 'EAF3FA'
KPI_BORDER = '2E75B6'

# Fonts
title_font = Font(name='Arial', bold=True, color=WHITE, size=22)
subtitle_font = Font(name='Arial', color=WHITE, size=10, italic=True)
section_font = Font(name='Arial', bold=True, color=NAVY, size=12)
kpi_value_font = Font(name='Arial', bold=True, color=NAVY, size=24)
kpi_label_font = Font(name='Arial', color=DARK, size=10, bold=True)
kpi_sub_font = Font(name='Arial', color=GRAY, size=9)

# Column widths - 24 columns for layout grid
for col_letter, width in zip('ABCDEFGHIJKLMNOPQRSTUVWX',
                              [10]*24):
    ws.column_dimensions[col_letter].width = 10

# Row heights
for r in range(1, 80):
    ws.row_dimensions[r].height = 18

# ===== HEADER =====
ws.row_dimensions[1].height = 8
ws.row_dimensions[2].height = 50

ws.merge_cells('A2:X2')
c = ws['A2']
c.value = f'  NOVO SALES KPI DASHBOARD  —  {report_year}'
c.font = title_font
c.fill = PatternFill('solid', fgColor=NAVY)
c.alignment = Alignment(horizontal='left', vertical='center')

ws.row_dimensions[3].height = 22
ws.merge_cells('A3:X3')
c = ws['A3']
c.value = f'   Sales Revenue, Pipeline, Customers & Performance Indicators  |  Updated {today.strftime("%B %d, %Y")}'
c.font = Font(name='Arial', color=WHITE, size=10, italic=True)
c.fill = PatternFill('solid', fgColor=BLUE)
c.alignment = Alignment(horizontal='left', vertical='center')

ws.row_dimensions[4].height = 12

# ===== TOP ROW: 3 CHARTS (rows 5-22) =====
# Layout: chart1 cols A-H, chart2 cols I-P, chart3 cols Q-X
section_row = 5
ws.row_dimensions[section_row].height = 22

for start_col, end_col, title in [('A','H','Monthly Sales by Division'),
                                    ('I','P','Total Sales by Division'),
                                    ('Q','X','Average Quote Value & Volume')]:
    ws.merge_cells(f'{start_col}{section_row}:{end_col}{section_row}')
    c = ws[f'{start_col}{section_row}']
    c.value = '  ' + title
    c.font = Font(name='Arial', bold=True, color=NAVY, size=11)
    c.fill = PatternFill('solid', fgColor=LIGHT_GRAY)
    c.alignment = Alignment(horizontal='left', vertical='center')

# Chart 1 data (hidden in far columns AB onwards, but use real cells nearby)
# Place chart data in rows 65+ (below visible area), then anchor charts to top
data_start = 65

# Monthly sales data
ws.cell(row=data_start, column=1, value='Month')
ws.cell(row=data_start, column=2, value='Novo Precision')
ws.cell(row=data_start, column=3, value='NMFE')
ws.cell(row=data_start, column=4, value='NLS')
for i, row in monthly_sales.iterrows():
    ws.cell(row=data_start+1+i, column=1, value=row['Month'])
    ws.cell(row=data_start+1+i, column=2, value=float(row['Novo Precision']))
    ws.cell(row=data_start+1+i, column=3, value=float(row['NMFE']))
    ws.cell(row=data_start+1+i, column=4, value=float(row['NLS']))

chart1 = BarChart()
chart1.type = 'col'
chart1.style = 2
chart1.grouping = 'clustered'
chart1.title = None
chart1.y_axis.title = None
chart1.x_axis.title = None
chart1.legend.position = 'b'
chart1.width = 16
chart1.height = 9
data_ref = Reference(ws, min_col=2, max_col=4, min_row=data_start, max_row=data_start+12)
cats = Reference(ws, min_col=1, min_row=data_start+1, max_row=data_start+12)
chart1.add_data(data_ref, titles_from_data=True)
chart1.set_categories(cats)
# Color the series
colors1 = [TEAL, BLUE, ORANGE]
for i, s in enumerate(chart1.series):
    s.graphicalProperties = GraphicalProperties(solidFill=colors1[i])
ws.add_chart(chart1, 'A6')

# Chart 2: Sales by Division (single-series bar)
data_start2 = data_start + 16
ws.cell(row=data_start2, column=1, value='Division')
ws.cell(row=data_start2, column=2, value='Sales')
for i, row in sales_by_div.iterrows():
    ws.cell(row=data_start2+1+i, column=1, value=row['Division'])
    ws.cell(row=data_start2+1+i, column=2, value=float(row['Sales']))

chart2 = BarChart()
chart2.type = 'col'
chart2.style = 2
chart2.title = None
chart2.legend = None
chart2.width = 14
chart2.height = 9
chart2.y_axis.title = None
chart2.x_axis.title = None
data_ref = Reference(ws, min_col=2, min_row=data_start2, max_row=data_start2+3)
cats = Reference(ws, min_col=1, min_row=data_start2+1, max_row=data_start2+3)
chart2.add_data(data_ref, titles_from_data=True)
chart2.set_categories(cats)
chart2.dataLabels = DataLabelList(showVal=True)
# Color each bar differently
from openpyxl.chart.series import DataPoint
s = chart2.series[0]
s.graphicalProperties = GraphicalProperties(solidFill=BLUE)
pts = []
for idx, col in enumerate([TEAL, BLUE, ORANGE]):
    pt = DataPoint(idx=idx)
    pt.graphicalProperties = GraphicalProperties(solidFill=col)
    pts.append(pt)
s.dPt = pts
ws.add_chart(chart2, 'I6')

# Chart 3: Avg Quote $ line + Quote Count
data_start3 = data_start2 + 8
ws.cell(row=data_start3, column=1, value='Month')
ws.cell(row=data_start3, column=2, value='Avg Quote $')
ws.cell(row=data_start3, column=3, value='Quote Count')
for i, row in quote_monthly.iterrows():
    ws.cell(row=data_start3+1+i, column=1, value=row['Month'])
    ws.cell(row=data_start3+1+i, column=2, value=float(row['Avg Quote $']))
    ws.cell(row=data_start3+1+i, column=3, value=float(row['Quote Count']))

chart3 = LineChart()
chart3.title = None
chart3.style = 12
chart3.legend.position = 'b'
chart3.width = 14
chart3.height = 9
chart3.y_axis.title = None
chart3.x_axis.title = None
data_ref = Reference(ws, min_col=2, max_col=3, min_row=data_start3, max_row=data_start3+12)
cats = Reference(ws, min_col=1, min_row=data_start3+1, max_row=data_start3+12)
chart3.add_data(data_ref, titles_from_data=True)
chart3.set_categories(cats)
colors3 = [BLUE, ORANGE]
for i, s in enumerate(chart3.series):
    gp = GraphicalProperties()
    gp.line = LineProperties(solidFill=colors3[i], w=25000)
    s.graphicalProperties = gp
ws.add_chart(chart3, 'Q6')

# ===== MIDDLE: KPI CARDS (rows 24-30) =====
kpi_row = 24
ws.row_dimensions[kpi_row-1].height = 14

# Background box for KPI strip
ws.row_dimensions[kpi_row].height = 22
ws.row_dimensions[kpi_row+1].height = 38
ws.row_dimensions[kpi_row+2].height = 22

def fmt_money(v):
    if abs(v) >= 1_000_000:
        return f'${v/1_000_000:,.2f}M'
    elif abs(v) >= 1_000:
        return f'${v/1_000:,.0f}K'
    return f'${v:,.0f}'

kpis = [
    ('TOTAL WON REVENUE', fmt_money(won_ytd), f'YoY {yoy_growth:+.1%}'),
    ('OPEN PIPELINE', fmt_money(open_pipeline), f'{open_count} active deals'),
    ('WIN RATE', f'{win_rate:.1%}', f'{won_count:,} won / {lost_count:,} lost'),
    ('AVG DEAL SIZE', fmt_money(avg_deal), 'across won deals'),
]

# 4 cards, each spans 6 columns: A-F, G-L, M-R, S-X
card_cols = [('A','F'), ('G','L'), ('M','R'), ('S','X')]
kpi_box_fill = PatternFill('solid', fgColor=KPI_BG)
border_thin = Border(
    left=Side(style='medium', color=KPI_BORDER),
    right=Side(style='medium', color=KPI_BORDER),
    top=Side(style='medium', color=KPI_BORDER),
    bottom=Side(style='medium', color=KPI_BORDER)
)

for (sc, ec), (label, value, sub) in zip(card_cols, kpis):
    # Fill all three rows with KPI background
    for r in [kpi_row, kpi_row+1, kpi_row+2]:
        for col_letter in [chr(c) for c in range(ord(sc), ord(ec)+1)]:
            cell = ws[f'{col_letter}{r}']
            cell.fill = kpi_box_fill

    # Label
    ws.merge_cells(f'{sc}{kpi_row}:{ec}{kpi_row}')
    cell = ws[f'{sc}{kpi_row}']
    cell.value = label
    cell.font = kpi_label_font
    cell.alignment = Alignment(horizontal='center', vertical='center')

    # Value
    ws.merge_cells(f'{sc}{kpi_row+1}:{ec}{kpi_row+1}')
    cell = ws[f'{sc}{kpi_row+1}']
    cell.value = value
    cell.font = kpi_value_font
    cell.alignment = Alignment(horizontal='center', vertical='center')

    # Sub-text
    ws.merge_cells(f'{sc}{kpi_row+2}:{ec}{kpi_row+2}')
    cell = ws[f'{sc}{kpi_row+2}']
    cell.value = sub
    cell.font = kpi_sub_font
    cell.alignment = Alignment(horizontal='center', vertical='center')

# Apply border around each KPI card
for (sc, ec) in card_cols:
    for r in range(kpi_row, kpi_row+3):
        for col_letter in [chr(c) for c in range(ord(sc), ord(ec)+1)]:
            cell = ws[f'{col_letter}{r}']
            existing = cell.border
            top = Side(style='medium', color=KPI_BORDER) if r == kpi_row else None
            bottom = Side(style='medium', color=KPI_BORDER) if r == kpi_row+2 else None
            left = Side(style='medium', color=KPI_BORDER) if col_letter == sc else None
            right = Side(style='medium', color=KPI_BORDER) if col_letter == ec else None
            cell.border = Border(
                top=top, bottom=bottom, left=left, right=right
            )

# ===== BOTTOM ROW: 3 CHARTS (rows 29-46) =====
bot_section_row = 29
ws.row_dimensions[bot_section_row-1].height = 14
ws.row_dimensions[bot_section_row].height = 22

for start_col, end_col, title in [('A','H','Top 7 Products by Won Revenue'),
                                    ('I','P','Won Revenue by State (Top 7)'),
                                    ('Q','X','Lost Revenue by Profit Center')]:
    ws.merge_cells(f'{start_col}{bot_section_row}:{end_col}{bot_section_row}')
    c = ws[f'{start_col}{bot_section_row}']
    c.value = '  ' + title
    c.font = Font(name='Arial', bold=True, color=NAVY, size=11)
    c.fill = PatternFill('solid', fgColor=LIGHT_GRAY)
    c.alignment = Alignment(horizontal='left', vertical='center')

# Chart 4: Top Products bar chart
data_start4 = data_start3 + 16
ws.cell(row=data_start4, column=1, value='Product')
ws.cell(row=data_start4, column=2, value='Revenue')
for i, row in top_products.iterrows():
    ws.cell(row=data_start4+1+i, column=1, value=str(row['Product']))
    ws.cell(row=data_start4+1+i, column=2, value=float(row['Revenue']))

chart4 = BarChart()
chart4.type = 'col'
chart4.title = None
chart4.legend = None
chart4.style = 2
chart4.width = 16
chart4.height = 9
data_ref = Reference(ws, min_col=2, min_row=data_start4, max_row=data_start4+len(top_products))
cats = Reference(ws, min_col=1, min_row=data_start4+1, max_row=data_start4+len(top_products))
chart4.add_data(data_ref, titles_from_data=True)
chart4.set_categories(cats)
chart4.series[0].graphicalProperties = GraphicalProperties(solidFill=TEAL)
ws.add_chart(chart4, 'A30')

# Chart 5: Sales by State PIE
data_start5 = data_start4 + 10
ws.cell(row=data_start5, column=1, value='State')
ws.cell(row=data_start5, column=2, value='Revenue')
for i, row in sales_by_state.iterrows():
    ws.cell(row=data_start5+1+i, column=1, value=str(row['State']))
    ws.cell(row=data_start5+1+i, column=2, value=float(row['Revenue']))

chart5 = PieChart()
chart5.title = None
chart5.width = 14
chart5.height = 9
data_ref = Reference(ws, min_col=2, min_row=data_start5, max_row=data_start5+len(sales_by_state))
cats = Reference(ws, min_col=1, min_row=data_start5+1, max_row=data_start5+len(sales_by_state))
chart5.add_data(data_ref, titles_from_data=True)
chart5.set_categories(cats)
chart5.dataLabels = DataLabelList(showPercent=True)
pie_colors = [BLUE, TEAL, ORANGE, NAVY, GREEN, GRAY, DARK]
pts5 = []
for idx, col in enumerate(pie_colors[:len(sales_by_state)]):
    pt = DataPoint(idx=idx)
    pt.graphicalProperties = GraphicalProperties(solidFill=col)
    pts5.append(pt)
chart5.series[0].dPt = pts5
ws.add_chart(chart5, 'I30')

# Chart 6: Lost Revenue by PC
data_start6 = data_start5 + 10
ws.cell(row=data_start6, column=1, value='Category')
ws.cell(row=data_start6, column=2, value='Lost Revenue')
for i, row in lost_by_pc.iterrows():
    ws.cell(row=data_start6+1+i, column=1, value=str(row['Category']))
    ws.cell(row=data_start6+1+i, column=2, value=float(row['Lost Revenue']))

chart6 = BarChart()
chart6.type = 'bar'
chart6.title = None
chart6.legend = None
chart6.style = 2
chart6.width = 14
chart6.height = 9
data_ref = Reference(ws, min_col=2, min_row=data_start6, max_row=data_start6+len(lost_by_pc))
cats = Reference(ws, min_col=1, min_row=data_start6+1, max_row=data_start6+len(lost_by_pc))
chart6.add_data(data_ref, titles_from_data=True)
chart6.set_categories(cats)
chart6.series[0].graphicalProperties = GraphicalProperties(solidFill=ORANGE)
ws.add_chart(chart6, 'Q30')

# Footer
footer_row = 49
ws.row_dimensions[footer_row].height = 18
ws.merge_cells(f'A{footer_row}:X{footer_row}')
c = ws[f'A{footer_row}']
c.value = '  Source: Sales-Sharepoint.xlsx  |  Divisions: Novo Precision, NMFE (Novo Metal Finishing), NLS (Novo Lean Solutions)'
c.font = Font(name='Arial', color=GRAY, size=9, italic=True)
c.fill = PatternFill('solid', fgColor=LIGHT_GRAY)
c.alignment = Alignment(horizontal='left', vertical='center')

# Hide rows 50+ where chart data lives (still visible but off main view)
# Actually use a second sheet for source data so dashboard is clean
ws2 = wb.create_sheet('Data')
ws2.sheet_state = 'hidden'  # hide the data sheet

# Move data references? Actually keep data on main sheet but rows 65+ which user won't scroll to normally
# Set print area to A1:X49
ws.print_area = 'A1:X49'
ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 1
ws.sheet_properties.pageSetUpPr.fitToPage = True

# Hide rows containing source data from default view
# Actually they're at row 65+ and dashboard ends at row 49 - acceptable

# Freeze panes so header stays
ws.freeze_panes = 'A4'

output = r'C:\Users\shrut\Downloads\Novo_Sales_Dashboard.xlsx'
wb.save(output)
print(f'\nDashboard saved to: {output}')
print(f'Single sheet: {ws.title}')
