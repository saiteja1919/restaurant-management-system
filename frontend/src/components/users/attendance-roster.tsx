import { useState } from "react";
import { Edit01, Plus, UserPlus01 } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Checkbox } from "@/components/base/checkbox/checkbox";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { formatWorkDuration } from "@/components/attendance/attendance-report";
import { NativeSelect } from "@/components/base/select/select-native";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { StaffSection } from "@/components/users/staff-section";
import { type AttendanceRosterMember, type Restaurant, api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";

export const AttendanceRoster = ({ restaurants }: { restaurants: Restaurant[] }) => {
    const { data, error, isLoading, reload } = useAsync(async () => {
        const [members, branches] = await Promise.all([api.listAttendanceRoster(), api.listRestaurants(true)]);
        return { members, branches };
    });
    const [selectedId, setSelectedId] = useState<number | "all">();
    const [editing, setEditing] = useState<AttendanceRosterMember>();
    const [isOpen, setIsOpen] = useState(false);
    const [name, setName] = useState("");
    const [deactivate, setDeactivate] = useState(false);
    const [normalHours, setNormalHours] = useState(11);
    const [effectiveFrom, setEffectiveFrom] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitError, setSubmitError] = useState<string>();
    const branches = data?.branches ?? restaurants;
    const activeIds = new Set(restaurants.map((restaurant) => restaurant.id));
    const isAll = selectedId === "all";
    const selected = isAll ? undefined : branches.find((restaurant) => restaurant.id === selectedId) ?? restaurants[0] ?? branches[0];
    const members = data?.members.filter((member) => isAll || member.restaurant_id === selected?.id);
    const modalRestaurant = editing ? branches.find((restaurant) => restaurant.id === editing.restaurant_id) : selected;
    const canAdd = !!selected && activeIds.has(selected.id);
    const normalMinutes = normalHours * 60;
    const validHours = Number.isInteger(normalMinutes) && normalMinutes > 0 && normalMinutes <= 1440;
    const assignedMinutes = editing?.work_schedules.filter((schedule) => schedule.effective_from <= effectiveFrom).at(-1)?.normal_work_minutes
        ?? editing?.normal_work_minutes;
    const hoursChanged = !!editing && normalMinutes !== assignedMinutes;
    const validEffectiveDate = !hoursChanged || (!!effectiveFrom && effectiveFrom >= editing!.schedule_change_from);

    const open = (member?: AttendanceRosterMember) => {
        setEditing(member);
        setName(member?.name ?? "");
        const upcoming = member?.work_schedules.find((schedule) => schedule.effective_from >= member.schedule_change_from);
        setNormalHours((upcoming?.normal_work_minutes ?? member?.normal_work_minutes ?? 660) / 60);
        setEffectiveFrom(upcoming?.effective_from ?? member?.schedule_change_from ?? "");
        setDeactivate(false);
        setSubmitError(undefined);
        setIsOpen(true);
    };

    const submit = async () => {
        if ((!editing && !canAdd) || !validHours || !validEffectiveDate || isSubmitting) return;
        setIsSubmitting(true);
        setSubmitError(undefined);
        try {
            if (editing) await api.updateAttendanceMember(editing.id, {
                name: name.trim(), ...(deactivate && { deactivate: true }),
                ...(hoursChanged && { normal_work_minutes: normalMinutes, effective_from: effectiveFrom }),
            });
            else if (selected) await api.addAttendanceMember({ name: name.trim(), restaurant_id: selected.id, normal_work_minutes: normalMinutes });
            setIsOpen(false);
            await reload();
        } catch (err) {
            setSubmitError((err as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <>
            <StaffSection title="Attendance roster">
                {(selected || isAll) && (
                    <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
                        <NativeSelect
                            className="sm:max-w-sm"
                            label="Restaurant"
                            value={isAll ? "all" : String(selected!.id)}
                            options={[{ value: "all", label: "All restaurants" }, ...branches.map((restaurant) => ({
                                value: String(restaurant.id),
                                label: `${restaurant.name} · ${restaurant.location}${activeIds.has(restaurant.id) ? "" : " (Archived)"}`,
                            }))]}
                            onChange={(event) => setSelectedId(event.currentTarget.value === "all" ? "all" : Number(event.currentTarget.value))}
                            disabled={isSubmitting}
                        />
                        {canAdd && (
                            <Button
                                size="sm"
                                color="secondary"
                                className="justify-self-start"
                                iconLeading={Plus}
                                isDisabled={isSubmitting}
                                onClick={() => open()}
                            >
                                Add roster member
                            </Button>
                        )}
                    </div>
                )}
                {error && <ErrorBanner error={error} onRetry={reload} />}
                {isLoading && !data && <p className="text-sm text-tertiary">Loading roster…</p>}
                {!selected && !isAll && !isLoading && <p className="text-sm text-tertiary">Add a restaurant before enrolling staff.</p>}
                {isAll && <p className="text-sm text-tertiary">Select one restaurant to add a roster member.</p>}
                {isAll && members?.length === 0 && <p className="text-sm text-tertiary">No roster members.</p>}
                {selected && members?.length === 0 && <p className="text-sm break-words text-tertiary">No roster members at {selected.name}.</p>}
                {!!members?.length && (
                    <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                        {members.map((member) => (
                            <li key={member.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                                <div className="min-w-0 flex-1">
                                    <p className="text-sm font-semibold break-words text-primary">{member.name}</p>
                                    {isAll && (
                                        <p className="text-xs break-words text-tertiary">
                                            {branches.find((branch) => branch.id === member.restaurant_id)?.name} · {branches.find((branch) => branch.id === member.restaurant_id)?.location}
                                        </p>
                                    )}
                                    <p className="text-xs text-tertiary">Normal: {formatWorkDuration(member.normal_work_minutes * 60)} per day</p>
                                    {member.work_schedules.filter((schedule) => schedule.effective_from >= member.schedule_change_from).map((schedule) => (
                                        <p key={schedule.effective_from} className="text-xs break-words text-tertiary">
                                            From {schedule.effective_from}: {formatWorkDuration(schedule.normal_work_minutes * 60)} per day
                                        </p>
                                    ))}
                                </div>
                                {member.ended_on && (
                                    <Badge color="gray" size="sm">
                                        Inactive
                                    </Badge>
                                )}
                                <ButtonUtility
                                    size="sm"
                                    color="tertiary"
                                    icon={Edit01}
                                    tooltip={`Edit ${member.name}`}
                                    isDisabled={isSubmitting}
                                    onClick={() => open(member)}
                                />
                            </li>
                        ))}
                    </ul>
                )}
            </StaffSection>
            <FormModal
                isOpen={isOpen}
                onOpenChange={setIsOpen}
                icon={UserPlus01}
                title={editing ? "Edit roster member" : "Add roster member"}
                description={modalRestaurant ? `${modalRestaurant.name} · ${modalRestaurant.location}` : undefined}
                submitLabel={editing ? "Save changes" : "Add member"}
                isSubmitDisabled={!name.trim() || (!editing && !canAdd) || !validHours || !validEffectiveDate || (deactivate && hoursChanged)}
                isSubmitting={isSubmitting}
                error={submitError}
                onSubmit={() => void submit()}
            >
                <Input autoFocus isRequired label="Full name" value={name} maxLength={100} onChange={setName} />
                <InputNumber label="Normal working hours" value={normalHours} onChange={setNormalHours}
                    minValue={0.5} maxValue={24} step={0.5} isDisabled={isSubmitting || !!editing?.ended_on} />
                {editing && !editing.ended_on && (
                    <Input label="Effective from" type="date" value={effectiveFrom} onChange={setEffectiveFrom}
                        isDisabled={isSubmitting}
                        hint="Hours changes start after today. Earlier attendance keeps its original assigned hours."
                        isInvalid={!validEffectiveDate} />
                )}
                {editing && (
                    <div className="text-sm text-tertiary">
                        <p className="font-medium text-secondary">Working hours history</p>
                        <ul className="mt-1 space-y-1">
                            {editing.work_schedules.map((schedule) => (
                                <li key={schedule.effective_from}>From {schedule.effective_from}: {formatWorkDuration(schedule.normal_work_minutes * 60)} per day</li>
                            ))}
                        </ul>
                    </div>
                )}
                {editing && !editing.ended_on && <Checkbox label="End roster membership after today" isSelected={deactivate} onChange={setDeactivate} />}
            </FormModal>
        </>
    );
};
