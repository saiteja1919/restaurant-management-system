import { useState } from "react";
import { Edit01, Plus, UserPlus01 } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { Checkbox } from "@/components/base/checkbox/checkbox";
import { Input } from "@/components/base/input/input";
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
    const [selectedId, setSelectedId] = useState<number>();
    const [editing, setEditing] = useState<AttendanceRosterMember>();
    const [isOpen, setIsOpen] = useState(false);
    const [name, setName] = useState("");
    const [deactivate, setDeactivate] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitError, setSubmitError] = useState<string>();
    const branches = data?.branches ?? restaurants;
    const activeIds = new Set(restaurants.map((restaurant) => restaurant.id));
    const selected = branches.find((restaurant) => restaurant.id === selectedId) ?? restaurants[0] ?? branches[0];
    const members = data?.members.filter((member) => member.restaurant_id === selected?.id);
    const canAdd = !!selected && activeIds.has(selected.id);

    const open = (member?: AttendanceRosterMember) => {
        setEditing(member);
        setName(member?.name ?? "");
        setDeactivate(false);
        setSubmitError(undefined);
        setIsOpen(true);
    };

    const submit = async () => {
        if (!editing && !canAdd) return;
        setIsSubmitting(true);
        setSubmitError(undefined);
        try {
            if (editing) await api.updateAttendanceMember(editing.id, { name: name.trim(), ...(deactivate && { deactivate: true }) });
            else if (selected) await api.addAttendanceMember({ name: name.trim(), restaurant_id: selected.id });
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
                {selected && (
                    <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
                        <NativeSelect
                            className="sm:max-w-sm"
                            label="Restaurant"
                            value={String(selected.id)}
                            options={branches.map((restaurant) => ({
                                value: String(restaurant.id),
                                label: `${restaurant.name} · ${restaurant.location}${activeIds.has(restaurant.id) ? "" : " (Archived)"}`,
                            }))}
                            onChange={(event) => setSelectedId(Number(event.currentTarget.value))}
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
                {!selected && !isLoading && <p className="text-sm text-tertiary">Add a restaurant before enrolling staff.</p>}
                {selected && members?.length === 0 && <p className="text-sm break-words text-tertiary">No roster members at {selected.name}.</p>}
                {!!members?.length && (
                    <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                        {members.map((member) => (
                            <li key={member.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                                <div className="min-w-0 flex-1">
                                    <p className="text-sm font-semibold break-words text-primary">{member.name}</p>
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
                description={selected ? `${selected.name} · ${selected.location}` : undefined}
                submitLabel={editing ? "Save changes" : "Add member"}
                isSubmitDisabled={!name.trim() || (!editing && !canAdd)}
                isSubmitting={isSubmitting}
                error={submitError}
                onSubmit={() => void submit()}
            >
                <Input autoFocus isRequired label="Full name" value={name} maxLength={100} onChange={setName} />
                {editing && !editing.ended_on && <Checkbox label="End roster membership after today" isSelected={deactivate} onChange={setDeactivate} />}
            </FormModal>
        </>
    );
};
