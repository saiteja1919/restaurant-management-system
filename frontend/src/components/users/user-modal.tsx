import { useEffect, useState } from "react";
import { UserPlus01 } from "@untitledui/icons";
import { Checkbox } from "@/components/base/checkbox/checkbox";
import { Input } from "@/components/base/input/input";
import { Label } from "@/components/base/input/label";
import { Toggle } from "@/components/base/toggle/toggle";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type Restaurant, type Role, type User, api } from "@/lib/api";
import { cx } from "@/utils/cx";

const ROLES: { id: Role; label: string; hint: string }[] = [
    { id: "captain", label: "Captain", hint: "Takes orders and payments at allocated restaurants" },
    { id: "admin", label: "Admin / Manager", hint: "Sees and manages everything" },
];

interface UserModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    /** When set, the modal edits this user instead of creating one. */
    user?: User;
    /** The signed-in admin can't remove their own access. */
    isSelf: boolean;
    restaurants: Restaurant[];
    onSaved: () => void;
}

export const UserModal = ({ isOpen, onOpenChange, user, isSelf, restaurants, onSaved }: UserModalProps) => {
    const [name, setName] = useState("");
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [role, setRole] = useState<Role>("captain");
    const [isActive, setIsActive] = useState(true);
    const [restaurantIds, setRestaurantIds] = useState<number[]>([]);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<ApiError>();

    useEffect(() => {
        if (!isOpen) return;
        setName(user?.name ?? "");
        setUsername(user?.username ?? "");
        setPassword("");
        setRole(user?.role ?? "captain");
        setIsActive(user?.is_active ?? true);
        setRestaurantIds(user?.restaurant_ids ?? []);
        setError(undefined);
    }, [isOpen, user]);

    const submit = async () => {
        setIsSubmitting(true);
        setError(undefined);
        const restaurant_ids = role === "admin" ? [] : restaurantIds;
        try {
            if (user) {
                await api.updateUser(user.id, {
                    name,
                    role,
                    restaurant_ids,
                    // Sending these signs the user out, so only send real changes.
                    ...(isActive !== user.is_active && { is_active: isActive }),
                    ...(password && { password }),
                });
            } else await api.createUser({ name, username, password, role, restaurant_ids });
            onSaved();
            onOpenChange(false);
        } catch (err) {
            setError(err as ApiError);
        } finally {
            setIsSubmitting(false);
        }
    };

    const fieldErrors = error?.fieldErrors ?? {};
    const passwordHint = user
        ? `Leave empty to keep the current one. A new password signs ${isSelf ? "you" : "them"} out.`
        : "At least 8 characters. Share it with them privately.";

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={UserPlus01}
            title={user ? `Edit ${user.name}` : "Add a user"}
            description={user ? `Username: ${user.username}` : "Create a login and choose what they can use."}
            submitLabel={user ? "Save changes" : "Create user"}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!name.trim() || !username.trim() || (user ? password.length > 0 && password.length < 8 : password.length < 8)}
            error={Object.keys(fieldErrors).length ? undefined : error?.message}
            onSubmit={submit}
            width="lg"
        >
            <Input autoFocus isRequired label="Full name" maxLength={100} value={name} onChange={setName} isInvalid={!!fieldErrors.name} hint={fieldErrors.name} />
            {!user && (
                <Input
                    isRequired
                    label="Username"
                    autoComplete="off"
                    value={username}
                    onChange={setUsername}
                    isInvalid={!!fieldErrors.username}
                    hint="3 or more letters, numbers or . _ @ - with no spaces"
                />
            )}
            <Input
                isRequired={!user}
                label={user ? "New password" : "Password"}
                type="password"
                autoComplete="new-password"
                maxLength={128}
                value={password}
                onChange={setPassword}
                isInvalid={!!fieldErrors.password}
                hint={fieldErrors.password ?? passwordHint}
            />

            {!isSelf && (
                <div className="flex flex-col gap-1.5">
                    <Label>Role</Label>
                    <div role="group" aria-label="Role" className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                        {ROLES.map((r) => (
                            <button
                                key={r.id}
                                type="button"
                                aria-pressed={role === r.id}
                                onClick={() => setRole(r.id)}
                                className={cx(
                                    "rounded-xl p-3 text-left outline-focus-ring transition duration-100 ease-linear focus-visible:outline-2",
                                    role === r.id ? "bg-brand-primary ring-2 ring-brand" : "bg-primary ring-1 ring-primary hover:bg-primary_hover",
                                )}
                            >
                                <span className="block text-sm font-semibold text-primary">{r.label}</span>
                                <span className="block text-sm text-tertiary">{r.hint}</span>
                            </button>
                        ))}
                    </div>
                </div>
            )}

            {role === "captain" && (
                <div className="flex flex-col gap-2">
                    <Label>Allocated restaurants</Label>
                    {restaurants.length === 0 && <p className="text-sm text-tertiary">Add a restaurant first, then allocate it here.</p>}
                    <div className="flex max-h-48 flex-col gap-3 overflow-y-auto rounded-xl bg-secondary p-3">
                        {restaurants.map((r) => (
                            <Checkbox
                                key={r.id}
                                label={r.name}
                                hint={r.location}
                                isSelected={restaurantIds.includes(r.id)}
                                onChange={(selected) => setRestaurantIds((ids) => (selected ? [...ids, r.id] : ids.filter((id) => id !== r.id)))}
                            />
                        ))}
                    </div>
                </div>
            )}
            {user && !isSelf && (
                <Toggle label="Can sign in" hint="Turn off when someone leaves. Their past bills are kept." isSelected={isActive} onChange={setIsActive} />
            )}
        </FormModal>
    );
};
