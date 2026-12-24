import { useState } from "react";
import { Clock, Edit01 } from "@untitledui/icons";
import { useSearchParams } from "react-router";
import { Badge } from "@/components/base/badges/badges";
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

const punchLabels: Record<AttendancePunchKind, string> = { check_in: "Check in", check_out: "Check out" };

type PunchDialog = { member: AttendanceRosterMember; punch?: AttendancePunch };

const AttendanceLog = ({ restaurantId, isAdmin }: { restaurantId: number; isAdmin: boolean }) => {
    const [day, setDay] = useState<string>();
    const { data, error, isLoading, reload } = useAsync(() => api.getAttendanceDay(restaurantId, day), [restaurantId, day]);
    const [dialog, setDialog] = useState<PunchDialog>();
    const [kind, setKind] = useState<AttendancePunchKind>("check_in");
    const [localTime, setLocalTime] = useState("");
    const [reason, setReason] = useState("");
    const [savingMember, setSavingMember] = useState<number>();
    const [saveError, setSaveError] = useState<string>();

    const log = !day || data?.day === day ? data : undefined;
    const dateTimeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone: data?.time_zone });
    const timeFormat = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: data?.time_zone });
    const formatTime = (value: string) => timeFormat.format(new Date(value));
    const formatEntryTime = (value: string) => dateTimeFormat.format(new Date(value));

    const openDialog = (member: AttendanceRosterMember, next: AttendancePunchKind, punch?: AttendancePunch) => {
        setKind(next);
        setLocalTime(punch ? formatTime(punch.attendance_at) : "");
        setReason("");
        setSaveError(undefined);
        setDialog({ member, punch });
    };

    const closeDialog = () => {
        setDialog(undefined);
        setSaveError(undefined);
    };

    const save = async (memberId: number, punchKind: AttendancePunchKind, local?: string, correction?: AttendancePunch) => {
        if (!log || savingMember !== undefined) return;
        setSavingMember(memberId);
        setSaveError(undefined);
        try {
            if (correction && local) {
                await api.correctAttendancePunch(restaurantId, memberId, correction.id, { local_time: local, reason: reason.trim() });
            } else {
                await api.addAttendancePunch(restaurantId, memberId, { day: log.day, kind: punchKind, ...(local && { local_time: local }) });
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
            <div className="flex items-end gap-3">
                <Input
                    className="max-w-52"
                    label="Attendance date"
                    type="date"
                    value={day ?? data?.day ?? ""}
                    isDisabled={!data || savingMember !== undefined}
                    onChange={(value) => {
                        if (!value) return;
                        closeDialog();
                        setDay(value);
                    }}
                />
                {day && day !== data?.today && (
                    <Button
                        color="secondary"
                        size="md"
                        isDisabled={savingMember !== undefined}
                        onClick={() => {
                            closeDialog();
                            setDay(undefined);
                        }}
                    >
                        Today
                    </Button>
                )}
            </div>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {!dialog && <InlineError message={saveError} />}
            {isLoading && !log && <p className="text-sm text-tertiary">Loading attendance…</p>}
            {log?.entries.length === 0 && (
                <p className="rounded-xl bg-primary px-4 py-8 text-center text-sm text-tertiary ring-1 ring-secondary">
                    No staff were on the roster for this date.
                </p>
            )}
            {log && log.entries.length > 0 && (
                <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                    {log.entries.map(({ member, punches }) => {
                        const needsCheckout = punches.at(-1)?.kind === "check_in";
                        const next = needsCheckout ? "check_out" : "check_in";
                        return (
                            <li key={member.id} className="px-4 py-4 sm:px-5">
                                <div className="flex flex-wrap items-center justify-between gap-3">
                                    <div className="flex flex-wrap items-center gap-2">
                                        <h2 className="text-sm font-semibold break-words text-primary">{member.name}</h2>
                                        {!punches.length && (
                                            <Badge color="gray" size="sm">
                                                No punches
                                            </Badge>
                                        )}
                                        {needsCheckout && (
                                            <Badge color="warning" size="sm">
                                                Checkout missing
                                            </Badge>
                                        )}
                                    </div>
                                    {log.can_record && (
                                        <div className="flex flex-wrap gap-2">
                                            <Button
                                                size="sm"
                                                color="secondary"
                                                isDisabled={isLoading || savingMember !== undefined}
                                                onClick={() => openDialog(member, next)}
                                            >
                                                Add missed punch
                                            </Button>
                                            {log.day === log.today && (
                                                <Button
                                                    size="sm"
                                                    isLoading={savingMember === member.id && !dialog}
                                                    isDisabled={isLoading || savingMember !== undefined}
                                                    onClick={() => void save(member.id, next)}
                                                >
                                                    {punchLabels[next]}
                                                </Button>
                                            )}
                                        </div>
                                    )}
                                </div>
                                {!!punches.length && (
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
                                                            <summary className="cursor-pointer font-medium text-secondary">Correction history</summary>
                                                            <ul className="mt-1 space-y-1">
                                                                {punch.corrections.map((change, index) => (
                                                                    <li key={index} className="break-words">
                                                                        {formatTime(change.previous_at)} → {formatTime(change.corrected_at)} · {change.reason} ·{" "}
                                                                        {change.changed_by} · {formatEntryTime(change.changed_at)}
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
                                )}
                            </li>
                        );
                    })}
                </ul>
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
                    isSubmitDisabled={!localTime || (!!dialog.punch && (!reason.trim() || localTime === formatTime(dialog.punch.attendance_at)))}
                    error={saveError}
                    isSubmitting={savingMember !== undefined}
                    onSubmit={() => void save(dialog.member.id, kind, localTime, dialog.punch)}
                >
                    {!dialog.punch && (
                        <NativeSelect
                            label="Punch type"
                            value={kind}
                            options={Object.entries(punchLabels).map(([value, label]) => ({ value, label }))}
                            onChange={(event) => setKind(event.currentTarget.value as AttendancePunchKind)}
                        />
                    )}
                    <Input isRequired type="time" label="Attendance time" value={localTime} onChange={setLocalTime} />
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
    const restaurant = selected === null ? restaurants?.[0] : restaurants?.find((branch) => String(branch.id) === selected);

    return (
        <>
            <PageHeader title="Attendance" />
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {isLoading && !restaurants && <p className="text-sm text-tertiary">Loading restaurants…</p>}
            {restaurants?.length === 0 && <p className="text-sm text-tertiary">No restaurants are available.</p>}
            {!!restaurants?.length && (
                <>
                    <NativeSelect
                        className="mb-4 max-w-sm"
                        label="Restaurant"
                        value={restaurant ? String(restaurant.id) : ""}
                        options={[
                            ...(!restaurant ? [{ value: "", label: "Select a restaurant", disabled: true }] : []),
                            ...restaurants.map((branch) => ({ value: String(branch.id), label: `${branch.name} · ${branch.location}` })),
                        ]}
                        onChange={(event) => setSearch({ restaurant: event.currentTarget.value })}
                    />
                    {restaurant ? (
                        <AttendanceLog key={restaurant.id} restaurantId={restaurant.id} isAdmin={user?.role === "admin"} />
                    ) : (
                        <InlineError message="This restaurant is unavailable." />
                    )}
                </>
            )}
        </>
    );
};
