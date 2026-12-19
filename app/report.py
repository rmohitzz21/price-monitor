from datetime import datetime
from io import BytesIO
from zoneinfo import ZoneInfo
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def ist(value):
    return datetime.fromisoformat(value).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y %H:%M:%S")


def rupees(price):
    return None if price is None else price / 100


def workbook(run):
    book = Workbook()
    summary = book.active
    summary.title = "Changes to review"
    detail = book.create_sheet("All listings")
    for sheet, headers, widths in [
        (summary, ["Black VXE model", "Review reason", "Neo Macro", "Own stock", "Best store", "Best offer", "Gap (₹)", "Gap (%)", "Source"],
         [22, 38, 16, 16, 29, 16, 16, 14, 21]),
        (detail, ["Model", "Store", "Price", "Stock", "Checked (IST)", "Previous price", "Previous check (IST)", "Previous stock", "Change", "Error", "Source"],
         [19, 18, 16, 16, 25, 18, 25, 19, 27, 42, 21])]:
        sheet.append(["Neo Macro   /   " + sheet.title + "   /   " + run["mode"] + "   /   Run " + str(run["id"])])
        sheet.append([f"{run['status']}    {run['verified']}/15 verified    |    {ist(run['rows'][0]['offers'][0]['checked'])} IST    |    Gaps use in-stock offers only. Sold-out prices are references."])
        sheet.append(headers)
        sheet.freeze_panes = "B4"
        sheet.sheet_view.showGridLines = False
        for i, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(i)].width = width
        for n in (1, 2):
            sheet.merge_cells(start_row=n, start_column=1, end_row=n, end_column=len(headers))
            sheet.row_dimensions[n].height = 27
        sheet["A1"].font = Font(size=15, bold=True, color="123449")
        for c in sheet[3]:
            c.fill = PatternFill("solid", fgColor="153648")
            c.font = Font(color="FFFFFF", bold=True)
    for row in run["rows"]:
        own = row["offers"][0]
        if row["flags"]:
            summary.append([row["model"], ", ".join(row["flags"]), rupees(own["price"]), own["stock"],
                            ", ".join(row["winners"]) or "No offer", rupees(row["best"]), rupees(row["gap"]),
                            float(row["pct"])/100 if row["pct"] else None, "Check listing"])
            winner = next((o for o in row["offers"] if o["store"] in row["winners"]), own)
            summary.cell(summary.max_row, 9).hyperlink = winner["url"]
        for o in row["offers"]:
            prev = o["previous"] or {}
            detail.append([row["model"], o["store"], rupees(o["price"]), o["stock"], ist(o["checked"]),
                           rupees(prev.get("price")), ist(prev["checked"]) if prev else None,
                           prev.get("stock"), o["change"], o["error"], "Check listing"])
            detail.cell(detail.max_row, 11).hyperlink = o["url"]
    if summary.max_row == 3:
        summary.append(["No review flags"])
    for sheet in book:
        sheet.auto_filter.ref = f"A3:{get_column_letter(sheet.max_column)}{sheet.max_row}"
        for cells in sheet.iter_rows(min_row=4):
            sheet.row_dimensions[cells[0].row].height = 32
            for c in cells:
                c.alignment = Alignment(vertical="center", wrap_text=True)
                if c.row % 2 == 0:
                    c.fill = PatternFill("solid", fgColor="EAF4F4")
                if c.column in ((3, 6, 7) if sheet == summary else (3, 6)):
                    c.number_format = '"₹"#,##0.00;-"₹"#,##0.00'
                if c.hyperlink:
                    c.style = "Hyperlink"
            if sheet == summary:
                cells[7].number_format = "0.00%"
    out = BytesIO()
    book.save(out)
    return out.getvalue()
