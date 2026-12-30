import { type ReactNode, useState } from "react";
import { Download01 } from "@untitledui/icons";
import { useSearchParams } from "react-router";
import { Input } from "@/components/base/input/input";
import { Button } from "@/components/base/buttons/button";
import { NativeSelect } from "@/components/base/select/select-native";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { type AttendanceReport as Report, type AttendanceReportPeriod, api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";
import { downloadAttendancePdf } from "@/lib/attendance-pdf";

export const formatWorkDuration = (seconds: number) => {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const remainder = seconds % 60;
    return `${hours}h ${minutes}m${remainder ? ` ${remainder}s` : ""}`;
};

const restaurantLabel = (report: Report, restaurantId: number) => {
    const restaurant = report.restaurants?.find((branch) => branch.id === restaurantId);
    return restaurant ? `${restaurant.name} · ${restaurant.location}` : `Restaurant #${restaurantId}`;
};

export const AttendanceReportResults = ({ report }: { report: Report }) => (
    <section aria-label="Attendance report results" className="flex min-w-0 flex-col gap-4">
        <div className="space-y-1">
            <h2 className="text-lg font-semibold text-primary">Attendance report</h2>
            {report.restaurant_id === null && <p className="text-sm font-medium text-secondary">All restaurants</p>}
            <p className="text-sm text-tertiary">{report.date_from} – {report.date_to} · {report.time_zone}</p>
            <p className="text-sm text-tertiary">OT counts all extra time when a day's completed work exceeds normal hours by more than 1 hour.</p>
        </div>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
                ["Staff-days worked", String(report.totals.days_worked)],
                ["Hours worked", formatWorkDuration(report.totals.worked_seconds)],
                ["OT", formatWorkDuration(report.totals.overtime_seconds)],
                ["Incomplete days", String(report.totals.incomplete_days)],
            ].map(([label, value]) => (
                <div key={label} className="min-w-0 rounded-xl bg-primary p-4 ring-1 ring-secondary">
                    <dt className="text-sm text-tertiary">{label}</dt>
                    <dd className="mt-1 text-lg font-semibold break-words text-primary tabular-nums">{value}</dd>
                </div>
            ))}
        </dl>
        {report.totals.incomplete_days > 0 && (
            <p role="status" className="text-sm text-warning-primary">Some checkouts are missing. Totals include completed visits only; no time is estimated for open check-ins.</p>
        )}
        {!report.entries.length && <p className="text-sm text-tertiary">{report.restaurant_id === null
            ? "No staff were on the selected restaurants' rosters during this period."
            : "No staff were on this restaurant's roster during the selected period."}</p>}
        <ul className="min-w-0 divide-y divide-secondary rounded-xl bg-primary ring-1 ring-secondary">
            {report.entries.map((entry) => (
                <li key={entry.member.id} className="min-w-0 p-4">
                    <details>
                        <summary className="cursor-pointer rounded outline-focus-ring focus-visible:outline-2">
                            <span className="font-semibold break-words text-primary">{entry.member.name}</span>
                            {report.restaurant_id === null && (
                                <span className="mt-1 block text-xs break-words text-tertiary">{restaurantLabel(report, entry.member.restaurant_id)}</span>
                            )}
                            <span className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2 text-sm text-secondary sm:grid-cols-4">
                                <span>Days worked: <strong className="tabular-nums">{entry.days_worked}</strong></span>
                                <span>Hours worked: <strong className="tabular-nums">{formatWorkDuration(entry.worked_seconds)}</strong></span>
                                <span>OT: <strong className="tabular-nums">{formatWorkDuration(entry.overtime_seconds)}</strong></span>
                                <span>Incomplete days: <strong className="tabular-nums">{entry.incomplete_days}</strong></span>
                            </span>
                            <span className="mt-2 block text-xs text-tertiary">Daily breakdown</span>
                        </summary>
                        <ul className="mt-3 divide-y divide-secondary rounded-lg bg-secondary_subtle px-3">
                            {entry.days.map((day) => (
                                <li key={day.day} className="grid grid-cols-1 gap-2 py-3 text-sm sm:grid-cols-2 xl:grid-cols-4">
                                    <span className="font-medium text-primary"><time dateTime={day.day}>{day.day}</time></span>
                                    <span className="text-secondary">Assigned: {formatWorkDuration(day.normal_work_minutes * 60)}</span>
                                    <span className="text-secondary">Worked: {formatWorkDuration(day.worked_seconds)} · OT: {formatWorkDuration(day.overtime_seconds)}</span>
                                    <span className={day.incomplete ? "text-warning-primary" : "text-tertiary"}>
                                        {day.incomplete ? "Checkout missing" : day.has_punches ? "Complete" : "No punches"}
                                    </span>
                                </li>
                            ))}
                            {!entry.days.length && <li className="py-3 text-sm text-tertiary">No elapsed attendance dates in this period.</li>}
                        </ul>
                    </details>
                </li>
            ))}
        </ul>
    </section>
);

export const AttendanceReport = ({ restaurantId, restaurantPicker }: { restaurantId?: number; restaurantPicker: ReactNode }) => {
    const [search, setSearch] = useSearchParams();
    const periodParam = search.get("period");
    const period: AttendanceReportPeriod = periodParam === "week" || periodParam === "month" ? periodParam : "day";
    const day = search.get("day") || undefined;
    const member = search.get("member") || "";
    const selection = JSON.stringify([restaurantId, period, day, member]);
    const { data, error, isLoading, reload } = useAsync(async () => ({
        selection,
        report: await api.getAttendanceReport(restaurantId, { period, day, ...(member && { memberId: Number(member) }) }),
    }), [restaurantId, period, day, member]);
    const report = data?.selection === selection ? data.report : undefined;
    const [isDownloading, setIsDownloading] = useState(false);
    const [downloadError, setDownloadError] = useState<string>();
    const setFilter = (key: string, value: string) => {
        setDownloadError(undefined);
        setSearch((current) => {
            const next = new URLSearchParams(current);
            if (value) next.set(key, value);
            else next.delete(key);
            return next;
        });
    };
    const download = async () => {
        if (!report || isLoading || error || isDownloading) return;
        setIsDownloading(true);
        setDownloadError(undefined);
        try {
            await downloadAttendancePdf(report, member ? Number(member) : undefined);
        } catch (err) {
            setDownloadError((err as Error).message);
        } finally {
            setIsDownloading(false);
        }
    };

    return (
        <div className="flex min-w-0 flex-col gap-4" aria-busy={isLoading}>
            <div className="grid min-w-0 grid-cols-1 gap-3 rounded-xl bg-primary p-4 ring-1 ring-secondary sm:grid-cols-2 xl:grid-cols-4">
                {restaurantPicker}
                <NativeSelect label="Person" value={member} options={[
                    { value: "", label: "All staff" },
                    ...(data?.report.members ?? []).map((person) => ({ value: String(person.id),
                        label: restaurantId === undefined ? `${person.name} · ${restaurantLabel(data!.report, person.restaurant_id)}` : person.name })),
                ]} onChange={(event) => setFilter("member", event.currentTarget.value)} />
                <NativeSelect label="Period" value={period} options={[
                    { value: "day", label: "Date" }, { value: "week", label: "Week" }, { value: "month", label: "Month" },
                ]} onChange={(event) => setFilter("period", event.currentTarget.value)} />
                <Input label="Reference date" type="date" value={day ?? data?.report.day ?? ""} onChange={(value) => setFilter("day", value)} />
            </div>
            <div className="flex flex-col items-start gap-2 sm:items-end">
                <Button color="secondary" iconLeading={Download01} isLoading={isDownloading} showTextWhileLoading
                    isDisabled={!report || isLoading || !!error || isDownloading} onClick={() => void download()}>
                    Download PDF
                </Button>
                <InlineError message={downloadError} />
            </div>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {isLoading && !report && <p className="text-sm text-tertiary">Loading attendance report…</p>}
            {report && <AttendanceReportResults report={report} />}
        </div>
    );
};
