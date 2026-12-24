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
import { api, type AttendanceRosterMember, type Restaurant } from "@/lib/api";
import { useAsync } from "@/lib/use-async";

export const AttendanceRoster = ({ restaurants }: { restaurants: Restaurant[] }) => {
    const { data, error, isLoading, reload } = useAsync(api.listAttendanceRoster);
    const [editing, setEditing] = useState<AttendanceRosterMember>();
    const [isOpen, setIsOpen] = useState(false);
    const [name, setName] = useState("");
    const [branch, setBranch] = useState("");
    const [deactivate, setDeactivate] = useState(false);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [submitError, setSubmitError] = useState<string>();

    const open = (member?: AttendanceRosterMember) => {
        setEditing(member);
        setName(member?.name ?? "");
        setBranch(restaurants.length === 1 ? String(restaurants[0].id) : "");
        setDeactivate(false);
        setSubmitError(undefined);
        setIsOpen(true);
    };

    const submit = async () => {
        setIsSubmitting(true);
        setSubmitError(undefined);
        try {
            if (editing) await api.updateAttendanceMember(editing.id, { name: name.trim(), ...(deactivate && { deactivate: true }) });
            else await api.addAttendanceMember({ name: name.trim(), restaurant_id: Number(branch) });
            setIsOpen(false);
            await reload();
        } catch (err) {
            setSubmitError((err as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <section className="mt-10" aria-labelledby="attendance-roster-heading">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <h2 id="attendance-roster-heading" className="text-lg font-semibold text-primary">Attendance roster</h2>
                <Button size="sm" color="secondary" iconLeading={Plus} isDisabled={!restaurants.length || isSubmitting} onClick={() => open()}>
                    Add roster member
                </Button>
            </div>
            {error && <ErrorBanner error={error} onRetry={reload} />}
            {isLoading && !data && <p className="text-sm text-tertiary">Loading roster…</p>}
            {!restaurants.length && <p className="text-sm text-tertiary">Add a restaurant before enrolling staff.</p>}
            {!!restaurants.length && data?.length === 0 && <p className="text-sm text-tertiary">No roster members yet.</p>}
            {!!data?.length && (
                <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                    {data.map((member) => (
                        <li key={member.id} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                            <div className="min-w-0 flex-1">
                                <p className="break-words text-sm font-semibold text-primary">{member.name}</p>
                                <p className="text-sm text-tertiary">{restaurants.find((restaurant) => restaurant.id === member.restaurant_id)?.name ?? `Restaurant #${member.restaurant_id}`}</p>
                            </div>
                            {member.ended_on && <Badge color="gray" size="sm">Inactive</Badge>}
                            <ButtonUtility size="sm" color="tertiary" icon={Edit01} tooltip={`Edit ${member.name}`} isDisabled={isSubmitting} onClick={() => open(member)} />
                        </li>
                    ))}
                </ul>
            )}
            <FormModal
                isOpen={isOpen}
                onOpenChange={setIsOpen}
                icon={UserPlus01}
                title={editing ? "Edit roster member" : "Add roster member"}
                submitLabel={editing ? "Save changes" : "Add member"}
                isSubmitDisabled={!name.trim() || (!editing && !branch)}
                isSubmitting={isSubmitting}
                error={submitError}
                onSubmit={() => void submit()}
            >
                <Input autoFocus isRequired label="Full name" value={name} maxLength={100} onChange={setName} />
                {!editing && (
                    <NativeSelect
                        label="Restaurant"
                        value={branch}
                        options={[{ value: "", label: "Select a restaurant" }, ...restaurants.map((restaurant) => ({ value: String(restaurant.id), label: `${restaurant.name} · ${restaurant.location}` }))]}
                        onChange={(event) => setBranch(event.currentTarget.value)}
                    />
                )}
                {editing && !editing.ended_on && (
                    <Checkbox label="End roster membership after today" isSelected={deactivate} onChange={setDeactivate} />
                )}
            </FormModal>
        </section>
    );
};
