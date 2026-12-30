"""Paginated attendance report exports, using the same calculated report as the UI."""

from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, LongTable, Paragraph, SimpleDocTemplate, TableStyle

from attendance import AttendanceReport
from restaurants import Restaurant


_FONTS = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("AttendanceRegular", str(_FONTS / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("AttendanceBold", str(_FONTS / "VeraBd.ttf")))
_INK = colors.HexColor("#162B43")
_MUTED = colors.HexColor("#526171")
_BLUE = colors.HexColor("#244D79")
_BORDER = colors.HexColor("#D7DFE8")
_HEADER = colors.HexColor("#EAF0F7")
_WIDTH = A4[0] - 84


def _duration(seconds: int) -> str:
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}h {minutes}m" + (f" {seconds}s" if seconds else "")


def attendance_pdf_filename(report: AttendanceReport, member_id: int | None = None) -> str:
    scope = f"member-{member_id}" if member_id is not None else "all-staff"
    restaurant_scope = report.restaurant_id if report.restaurant_id is not None else "all-restaurants"
    return f"attendance-{restaurant_scope}-{report.period}-{report.date_from}-to-{report.date_to}-{scope}.pdf"


def build_attendance_pdf(
    report: AttendanceReport, restaurant: Restaurant | None, *, member_id: int | None = None,
) -> bytes:
    output = BytesIO()
    styles = {
        "body": ParagraphStyle("Body", fontName="AttendanceRegular", fontSize=9, leading=13, textColor=_INK, spaceAfter=7),
        "muted": ParagraphStyle("Muted", fontName="AttendanceRegular", fontSize=8.5, leading=12, textColor=_MUTED, spaceAfter=6),
        "title": ParagraphStyle("Title", fontName="AttendanceBold", fontSize=21, leading=27, textColor=_INK, spaceAfter=8),
        "heading": ParagraphStyle("Heading", fontName="AttendanceBold", fontSize=13, leading=18, textColor=_BLUE, spaceBefore=10, spaceAfter=8),
        "cell": ParagraphStyle("Cell", fontName="AttendanceRegular", fontSize=8.5, leading=12, textColor=_INK),
        "number": ParagraphStyle("Number", fontName="AttendanceRegular", fontSize=8.5, leading=12, textColor=_INK, alignment=TA_CENTER),
        "header": ParagraphStyle("Header", fontName="AttendanceBold", fontSize=8.5, leading=12, textColor=_INK),
        "caption": ParagraphStyle("Caption", fontName="AttendanceBold", fontSize=10, leading=14, textColor=_BLUE),
        "warning": ParagraphStyle("Warning", fontName="AttendanceRegular", fontSize=8.5, leading=12, textColor=colors.HexColor("#8B4F00")),
    }

    def text(value: object, style: str = "body") -> Paragraph:
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style])

    def table(headers: list[str], rows: list[list[object]], widths: list[float], *, caption: str | None = None) -> LongTable:
        data = [[text(header, "header") for header in headers]]
        if caption is not None:
            data.insert(0, [text(caption, "caption")] + [""] * (len(headers) - 1))
        for row in rows:
            data.append([
                value if isinstance(value, Paragraph) else text(value, "cell" if index == 0 else "number")
                for index, value in enumerate(row)
            ])
        header_count = 2 if caption is not None else 1
        result = LongTable(data, colWidths=[_WIDTH * width for width in widths], repeatRows=header_count,
                           hAlign=TA_LEFT, spaceBefore=3, spaceAfter=12)
        commands = [
            ("BACKGROUND", (0, 0), (-1, header_count - 1), _HEADER),
            ("LINEBELOW", (0, header_count - 1), (-1, header_count - 1), 0.7, _BORDER),
            ("LINEBELOW", (0, header_count), (-1, -1), 0.35, _BORDER),
            ("ROWBACKGROUNDS", (0, header_count), (-1, -1), [colors.white, colors.HexColor("#F7F9FC")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if caption is not None:
            commands.append(("SPAN", (0, 0), (-1, 0)))
        result.setStyle(TableStyle(commands))
        return result

    period_label = {"day": "Date", "week": "Week", "month": "Month"}[report.period]
    all_restaurants = report.restaurant_id is None
    restaurant_names = {branch.id: f"{branch.name} | {branch.location}" for branch in report.restaurants}
    restaurant_title = "All restaurants" if all_restaurants else f"{restaurant.name} | {restaurant.location}"

    def staff_label(entry):
        if all_restaurants:
            return f"{entry.member.name}\n{restaurant_names.get(entry.member.restaurant_id, f'Restaurant #{entry.member.restaurant_id}')}"
        return entry.member.name

    scope = report.entries[0].member.name if member_id is not None and report.entries else "All staff"
    generated = datetime.now(UTC).astimezone(ZoneInfo(report.time_zone))
    story = [
        text("Attendance report", "title"),
        text(restaurant_title),
        text(f"{period_label}: {report.date_from} to {report.date_to} | Staff: {scope}"),
        text(f"Time zone: {report.time_zone} | Generated: {generated:%Y-%m-%d %H:%M:%S}", "muted"),
        text("OT is calculated per day. When completed work exceeds the assigned hours by more than 1 hour, all extra time counts as OT. Exactly 1 extra hour does not qualify.", "muted"),
        text("Completed visits only. Breaks and open check-ins are excluded. Missing checkouts are flagged; their hours are not estimated.", "muted"),
        CondPageBreak(160), text("Staff summary", "heading"),
    ]
    rows = [
        [staff_label(entry), entry.days_worked, _duration(entry.worked_seconds), _duration(entry.overtime_seconds), entry.incomplete_days]
        for entry in report.entries
    ]
    totals = report.totals
    rows.append([text("Filtered total", "header"), totals.days_worked, _duration(totals.worked_seconds), _duration(totals.overtime_seconds), totals.incomplete_days])
    story.append(table(["Employee", "Days\nworked", "Hours\nworked", "OT", "Incomplete\ndays"], rows, [0.32, 0.12, 0.20, 0.18, 0.18]))
    story.append(text("The total days worked is the sum of worked days per employee (staff-days).", "muted"))
    if totals.incomplete_days:
        story.append(text(f"Missing checkouts: {totals.incomplete_days} incomplete staff-days. Totals include completed visits only.", "warning"))
    if not report.entries:
        story.append(text("No staff were on the selected restaurants' rosters during this period." if all_restaurants
                          else "No staff were on this restaurant's roster during the selected period."))
    else:
        story.extend([CondPageBreak(160), text("Daily breakdown", "heading")])
        for index, entry in enumerate(report.entries):
            if index:
                story.append(CondPageBreak(100))
            daily_rows = []
            for day in entry.days:
                status = "Checkout missing" if day.incomplete else "Complete" if day.has_punches else "No punches"
                daily_rows.append([
                    str(day.day), _duration(day.normal_work_minutes * 60), _duration(day.worked_seconds),
                    _duration(day.overtime_seconds), text(status, "warning" if day.incomplete else "cell"),
                ])
            if daily_rows:
                story.append(table(["Date", "Assigned", "Worked", "OT", "Status"], daily_rows,
                                   [0.20, 0.18, 0.20, 0.18, 0.24], caption=staff_label(entry)))
            else:
                story.extend([text(staff_label(entry), "heading"), text("No elapsed attendance dates in this period.")])

    def page_furniture(canvas, document):
        canvas.saveState()
        canvas.setFont("AttendanceRegular", 7)
        canvas.setFillColor(_MUTED)
        canvas.drawString(42, A4[1] - 25, f"Attendance | {report.date_from} to {report.date_to} | {report.time_zone}")
        canvas.drawString(42, 22, "Attendance report")
        canvas.drawRightString(A4[0] - 42, 22, f"Page {document.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(output, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=42, bottomMargin=36,
                                 title=f"Attendance report - {'All restaurants' if all_restaurants else restaurant.name}", author="Restaurant Management System")
    document.build(story, onFirstPage=page_furniture, onLaterPages=page_furniture)
    return output.getvalue()
