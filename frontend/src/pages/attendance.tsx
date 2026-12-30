import { type ReactNode, useId, useState } from "react";
import { parseDate } from "@internationalized/date";
import { ChevronDown, Clock, Edit01, SearchMd } from "@untitledui/icons";
import { useSearchParams } from "react-router";
import { DatePicker } from "@/components/application/date-picker/date-picker";
import { TimePicker, type TimePickerValue, from24HourTime, to24HourTime } from "@/components/application/date-picker/time-picker";
import { Badge } from "@/components/base/badges/badges";
import { AttendanceReport } from "@/components/attendance/attendance-report";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { ErrorBanner, InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { PageHeader } from "@/components/layout/page-header";
import { type AttendancePunch, type AttendancePunchKind, type AttendanceRosterMember, api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";
import { cx } from "@/utils/cx";

const punchLabels: Record<AttendancePunchKind, string> = { check_in: "Check in", check_out: "Check out" };
const summaryColumns = "grid grid-cols-[minmax(0,1fr)_auto_1rem] items-center gap-x-2 gap-y-1 sm:grid-cols-[minmax(0,1fr)_9rem_5rem_1rem] sm:gap-4";

type PunchDialog = { member: AttendanceRosterMember; punch?: AttendancePunch };

const AttendanceLog = ({ restaurantId, isAdmin, restaurantPicker }: { restaurantId?: number; isAdmin: boolean; restaurantPicker: ReactNode }) => {
    const historyId = useId();
    const [day, setDay] = useState<string>();
    const [nameSearch, setNameSearch] = useState("");
    const [expandedMember, setExpandedMember] = useState<number>();
    const { data, error, isLoading, reload } = useAsync(() => api.getAttendanceDay(restaurantId, day), [restaurantId, day]);
    const [dialog, setDialog] = useState<PunchDialog>();
    const [kind, setKind] = useState<AttendancePunchKind>("check_in");
    const [localTime, setLocalTime] = useState<TimePickerValue>({ time: "", period: "" });
    const [reason, setReason] = useState("");
    const [savingMember, setSavingMember] = useState<number>();
    const [saveError, setSaveError] = useState<string>();

    const log = !day || data?.day === day ? data : undefined;
    const selectedDate = day ?? data?.day;
    const nameQuery = nameSearch.trim().toLocaleLowerCase();
    const entries = log?.entries.filter(({ member }) => member.name.toLocaleLowerCase().includes(nameQuery)) ?? [];
    const dateTimeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: data?.time_zone });
    const timeFormat = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: data?.time_zone });
    const formatTime = (value: string) => timeFormat.format(new Date(value));
    const formatEntryTime = (value: string) => dateTimeFormat.format(new Date(value));
    const punchTime = to24HourTime(localTime);
    const canSubmit = !!punchTime && (!dialog?.punch || (!!reason.trim() && punchTime !== formatTime(dialog.punch.attendance_at)));

    const openDialog = (member: AttendanceRosterMember, next: AttendancePunchKind, punch?: AttendancePunch) => {
        setKind(next);
        setLocalTime(punch ? from24HourTime(formatTime(punch.attendance_at)) : { time: "", period: "" });
        setReason("");
        setSaveError(undefined);
        setDialog({ member, punch });
    };

    const closeDialog = () => {
        setDialog(undefined);
        setSaveError(undefined);
    };

    const selectDay = (nextDay?: string) => {
        closeDialog();
        setExpandedMember(undefined);
        setDay(nextDay);
    };

    const save = async (memberId: number, punchKind: AttendancePunchKind, local?: string, correction?: AttendancePunch) => {
        if (!log || savingMember !== undefined) return;
        const entry = log.entries.find(({ member }) => member.id === memberId);
        if (!entry || (!correction && (!log.can_record || entry.can_record === false))) return;
        const memberRestaurantId = entry.member.restaurant_id;
        setSavingMember(memberId);
        setSaveError(undefined);
        try {
            if (correction && local) {
                await api.correctAttendancePunch(memberRestaurantId, memberId, correction.id, { local_time: local, reason: reason.trim() });
            } else {
                await api.addAttendancePunch(memberRestaurantId, memberId, { day: log.day, kind: punchKind, ...(local && { local_time: local }) });
            }
            closeDialog();
        } catch (err) {
            setSaveError((err as Error).message);
        } finally {
            await reload();
            setSavingMember(undefined);
        }
    };

    return (
        <div className="flex flex-col gap-4" aria-busy={isLoading}>
            <div className="grid grid-cols-1 gap-3 rounded-xl bg-primary p-4 shadow-xs ring-1 ring-secondary sm:grid-cols-2 sm:items-end xl:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
                {restaurantPicker}
                <div className="flex flex-wrap items-end gap-2">
                    <div className="flex flex-col gap-1.5">
                        <span className="text-sm font-medium text-secondary">Attendance date</span>
                        <DatePicker
                            aria-label="Attendance date"
                            size="md"
                            value={selectedDate ? parseDate(selectedDate) : null}
                            currentDate={data ? parseDate(data.today) : undefined}
                            isDisabled={!data || savingMember !== undefined}
                            shouldCloseOnSelect
                            onChange={(value) => {
                                if (value) selectDay(value.toString());
                            }}
                        />
                    </div>
                    {day && day !== data?.today && (
                        <Button color="secondary" size="md" isDisabled={savingMember !== undefined} onClick={() => selectDay()}>
                            Today
                        </Button>
                    )}
                </div>
                <Input
                    className="min-w-0 sm:col-span-2 xl:col-span-1"
                    label="Search by name"
                    type="search"
                    icon={SearchMd}
                    value={nameSearch}
                    onChange={(query) => {
                        setNameSearch(query);
                        setExpandedMember(undefined);
                    }}
                />
            </div>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {!dialog && <InlineError message={saveError} />}
            {isLoading && !log && <p className="text-sm text-tertiary">Loading attendance…</p>}
            {log && !entries.length && (
                <p className="rounded-xl bg-primary px-4 py-8 text-center text-sm text-tertiary ring-1 ring-secondary">
                    {log.entries.length ? "No staff match this name." : "No staff were on the roster for this date."}
                </p>
            )}
            {log && entries.length > 0 && (
                <div className="overflow-hidden rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                    <div
                        aria-hidden="true"
                        className={cx(
                            summaryColumns,
                            "bg-secondary_subtle hidden border-b border-secondary px-3 py-2 text-xs font-medium text-tertiary sm:grid sm:px-5",
                        )}
                    >
                        <span>Employee</span>
                        <span>Status</span>
                        <span className="text-right">Latest</span>
                    </div>
                    <ul className="divide-y divide-secondary">
                        {entries.map(({ member, punches, can_record }) => {
                            const branch = log.restaurants?.find((restaurant) => restaurant.id === member.restaurant_id);
                            const latest = punches.at(-1);
                            const needsCheckout = latest?.kind === "check_in";
                            const next = needsCheckout ? "check_out" : "check_in";
                            const isToday = log.day === log.today;
                            const hasMissingCheckout = needsCheckout && !isToday;
                            const status = !latest ? "No punches" : hasMissingCheckout ? "Checkout missing" : needsCheckout ? "Checked in" : "Checked out";
                            const statusColor = !latest ? "gray" : hasMissingCheckout ? "warning" : needsCheckout ? "success" : "blue";
                            const isExpanded = expandedMember === member.id;
                            const panelId = `${historyId}-${member.id}`;
                            return (
                                <li key={member.id}>
                                    <button
                                        type="button"
                                        aria-expanded={isExpanded}
                                        aria-controls={panelId}
                                        className={cx(
                                            summaryColumns,
                                            "aria-expanded:bg-secondary_subtle min-h-12 w-full cursor-pointer px-3 py-2 text-left outline-focus-ring hover:bg-primary_hover focus-visible:outline-2 focus-visible:-outline-offset-2 sm:px-5",
                                        )}
                                        onClick={() => setExpandedMember(isExpanded ? undefined : member.id)}
                                    >
                                        <span className="col-span-2 min-w-0 text-sm font-semibold break-words text-primary sm:col-span-1">
                                            {member.name}
                                            {restaurantId === undefined && (
                                                <span className="mt-1 block text-xs font-normal break-words text-tertiary">
                                                    {branch ? `${branch.name} · ${branch.location}` : `Restaurant #${member.restaurant_id}`}
                                                </span>
                                            )}
                                        </span>
                                        <span className="col-start-1 row-start-2 min-w-0 sm:col-start-auto sm:row-start-auto">
                                            <Badge color={statusColor} size="sm">
                                                {status}
                                            </Badge>
                                        </span>
                                        {latest ? (
                                            <time
                                                className="col-start-2 row-start-2 text-right text-sm text-secondary tabular-nums sm:col-start-auto sm:row-start-auto"
                                                dateTime={latest.attendance_at}
                                            >
                                                {formatTime(latest.attendance_at)}
                                            </time>
                                        ) : (
                                            <span
                                                aria-hidden="true"
                                                className="col-start-2 row-start-2 text-right text-tertiary sm:col-start-auto sm:row-start-auto"
                                            >
                                                —
                                            </span>
                                        )}
                                        <ChevronDown
                                            aria-hidden="true"
                                            className={cx(
                                                "col-start-3 row-span-2 row-start-1 size-4 text-fg-quaternary transition-transform sm:col-start-auto sm:row-span-1 sm:row-start-auto",
                                                isExpanded && "rotate-180",
                                            )}
                                        />
                                    </button>
                                    <div id={panelId} hidden={!isExpanded} className="px-3 pt-2 pb-4 sm:px-5">
                                        {isExpanded && (
                                            <>
                                                {log.can_record && can_record !== false && (
                                                    <div className="flex flex-wrap gap-2">
                                                        {isToday && (
                                                            <Button
                                                                size="sm"
                                                                isLoading={savingMember === member.id && !dialog}
                                                                isDisabled={isLoading || savingMember !== undefined}
                                                                onClick={() => void save(member.id, next)}
                                                            >
                                                                {punchLabels[next]}
                                                            </Button>
                                                        )}
                                                        <Button
                                                            size="sm"
                                                            color="secondary"
                                                            isDisabled={isLoading || savingMember !== undefined}
                                                            onClick={() => openDialog(member, next)}
                                                        >
                                                            Add missed punch
                                                        </Button>
                                                    </div>
                                                )}
                                                {punches.length ? (
                                                    <ul className="bg-secondary_subtle mt-3 divide-y divide-secondary rounded-lg px-3">
                                                        {punches.map((punch) => (
                                                            <li key={punch.id} className="flex items-start justify-between gap-2 py-2.5 text-sm">
                                                                <div className="min-w-0">
                                                                    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 font-medium text-primary">
                                                                        <time className="tabular-nums" dateTime={punch.attendance_at}>
                                                                            {formatTime(punch.attendance_at)}
                                                                        </time>
                                                                        <span>{punchLabels[punch.kind]}</span>
                                                                        {punch.missed && (
                                                                            <Badge color="blue" size="sm">
                                                                                Missed punch
                                                                            </Badge>
                                                                        )}
                                                                    </p>
                                                                    <p className="text-xs break-words text-tertiary">
                                                                        Entered {formatEntryTime(punch.entered_at)} by {punch.entered_by}
                                                                    </p>
                                                                    {!!punch.corrections.length && (
                                                                        <details className="mt-2 text-xs text-tertiary">
                                                                            <summary className="cursor-pointer font-medium text-secondary">
                                                                                Correction history
                                                                            </summary>
                                                                            <ul className="mt-1 space-y-1">
                                                                                {punch.corrections.map((change, index) => (
                                                                                    <li key={index} className="break-words">
                                                                                        {formatTime(change.previous_at)} → {formatTime(change.corrected_at)} ·{" "}
                                                                                        {change.reason} · {change.changed_by} ·{" "}
                                                                                        {formatEntryTime(change.changed_at)}
                                                                                    </li>
                                                                                ))}
                                                                            </ul>
                                                                        </details>
                                                                    )}
                                                                </div>
                                                                {isAdmin && (
                                                                    <ButtonUtility
                                                                        aria-label={`Correct ${punchLabels[punch.kind].toLowerCase()} for ${member.name} at ${formatTime(punch.attendance_at)}`}
                                                                        tooltip="Correct time"
                                                                        icon={Edit01}
                                                                        color="tertiary"
                                                                        size="sm"
                                                                        isDisabled={isLoading || savingMember !== undefined}
                                                                        onClick={() => openDialog(member, punch.kind, punch)}
                                                                    />
                                                                )}
                                                            </li>
                                                        ))}
                                                    </ul>
                                                ) : (
                                                    <p className="mt-3 text-sm text-tertiary">No punches on this date.</p>
                                                )}
                                            </>
                                        )}
                                    </div>
                                </li>
                            );
                        })}
                    </ul>
                </div>
            )}
            {dialog && log && (
                <FormModal
                    isOpen
                    onOpenChange={(open) => {
                        if (!open && savingMember === undefined) closeDialog();
                    }}
                    icon={dialog.punch ? Edit01 : Clock}
                    title={dialog.punch ? "Correct punch time" : "Add missed punch"}
                    description={`${dialog.member.name} · ${log.day}`}
                    submitLabel={dialog.punch ? "Save correction" : "Add punch"}
                    isSubmitDisabled={!canSubmit}
                    error={saveError}
                    isSubmitting={savingMember !== undefined}
                    onSubmit={() => {
                        if (canSubmit && punchTime) void save(dialog.member.id, kind, punchTime, dialog.punch);
                    }}
                >
                    {!dialog.punch && (
                        <NativeSelect
                            label="Punch type"
                            value={kind}
                            options={Object.entries(punchLabels).map(([value, label]) => ({ value, label }))}
                            onChange={(event) => setKind(event.currentTarget.value as AttendancePunchKind)}
                        />
                    )}
                    <TimePicker label="Attendance time" value={localTime} onChange={setLocalTime} isDisabled={savingMember !== undefined} />
                    {dialog.punch && <Input isRequired label="Reason" value={reason} maxLength={500} onChange={setReason} />}
                </FormModal>
            )}
        </div>
    );
};

export const Attendance = () => {
    const { user } = useAuth();
    const [search, setSearch] = useSearchParams();
    const { data: restaurants, error, isLoading, reload } = useAsync(() => api.listRestaurants(true));
    const selected = search.get("restaurant");
    const isReport = search.get("view") === "report";
    const allRestaurants = selected === "all";
    const restaurant = selected === null ? restaurants?.[0] : restaurants?.find((branch) => String(branch.id) === selected);
    const restaurantPicker = !!restaurants?.length && (
        <NativeSelect
            label="Restaurant"
            value={allRestaurants ? "all" : restaurant ? String(restaurant.id) : ""}
            options={[
                ...(!restaurant && !allRestaurants ? [{ value: "", label: "Select a restaurant", disabled: true }] : []),
                { value: "all", label: "All restaurants" },
                ...restaurants.map((branch) => ({ value: String(branch.id), label: `${branch.name} · ${branch.location}` })),
            ]}
            onChange={(event) => {
                const next = new URLSearchParams(search);
                next.set("restaurant", event.currentTarget.value);
                next.delete("member");
                setSearch(next);
            }}
        />
    );

    return (
        <>
            <PageHeader title="Attendance" />
            <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Attendance view">
                {[{ value: "log", label: "Daily log" }, { value: "report", label: "Report" }].map((view) => (
                    <Button key={view.value} color={isReport === (view.value === "report") ? "primary" : "secondary"}
                        aria-pressed={isReport === (view.value === "report")} onClick={() => {
                            const next = new URLSearchParams(search);
                            next.set("view", view.value);
                            setSearch(next);
                        }}>
                        {view.label}
                    </Button>
                ))}
            </div>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {isLoading && !restaurants && <p className="text-sm text-tertiary">Loading restaurants…</p>}
            {restaurants?.length === 0 && <p className="text-sm text-tertiary">No restaurants are available.</p>}
            {!!restaurants?.length &&
                (restaurant || allRestaurants ? (
                    isReport ? (
                        <AttendanceReport key={allRestaurants ? "all" : restaurant!.id} restaurantId={allRestaurants ? undefined : restaurant!.id} restaurantPicker={restaurantPicker} />
                    ) : (
                        <AttendanceLog key={allRestaurants ? "all" : restaurant!.id} restaurantId={allRestaurants ? undefined : restaurant!.id} restaurantPicker={restaurantPicker} isAdmin={user?.role === "admin"} />
                    )
                ) : (
                    <div className="max-w-sm space-y-3">
                        {restaurantPicker}
                        <InlineError message="This restaurant is unavailable." />
                    </div>
                ))}
        </>
    );
};
