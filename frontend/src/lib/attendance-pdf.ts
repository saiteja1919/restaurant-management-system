import { type AttendanceReport, api } from "@/lib/api";

export const downloadAttendancePdf = async (report: AttendanceReport, memberId?: number) => {
    const blob = await api.getAttendanceReportPdf(report.restaurant_id, {
        period: report.period, day: report.day, ...(memberId !== undefined && { memberId }),
    });
    const scope = memberId === undefined ? "all-staff" : `member-${memberId}`;
    const filename = `attendance-${report.restaurant_id ?? "all-restaurants"}-${report.period}-${report.date_from}-to-${report.date_to}-${scope}.pdf`;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    try {
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
    } finally {
        link.remove();
        // Allow the browser to begin reading the file before releasing its URL.
        setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
};
