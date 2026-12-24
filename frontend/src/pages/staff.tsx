import { useState } from "react";
import { Edit01, Plus } from "@untitledui/icons";
import { Badge } from "@/components/base/badges/badges";
import { Button } from "@/components/base/buttons/button";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { PageHeader } from "@/components/layout/page-header";
import { RestaurantAvatar } from "@/components/restaurants/restaurant-avatar";
import { AttendanceRoster } from "@/components/users/attendance-roster";
import { StaffSection } from "@/components/users/staff-section";
import { UserModal } from "@/components/users/user-modal";
import { type User, api } from "@/lib/api";
import { useAsync } from "@/lib/use-async";
import { useAuth } from "@/providers/auth-provider";

/** Admin management: logins, roles, and which restaurants each captain works at. */
export const Staff = () => {
    const { user: me } = useAuth();
    const { data, error, isLoading, reload } = useAsync(async () => {
        const [users, restaurants] = await Promise.all([api.listUsers(), api.listRestaurants()]);
        return { users, restaurants };
    });
    const [editing, setEditing] = useState<User>();
    const [isOpen, setIsOpen] = useState(false);

    const open = (user?: User) => {
        setEditing(user);
        setIsOpen(true);
    };
    const restaurantName = (id: number) => data?.restaurants.find((r) => r.id === id)?.name ?? `#${id}`;

    return (
        <>
            <PageHeader title="Staff" />
            <div className="space-y-5">
                <StaffSection title="User logins">
                    <div className="flex justify-end">
                        <Button size="sm" color="secondary" iconLeading={Plus} isDisabled={!data} onClick={() => open()}>
                            Add user
                        </Button>
                    </div>
                    {error && <ErrorBanner error={error} onRetry={reload} />}
                    {isLoading && !data && <p className="text-sm text-tertiary">Loading staff…</p>}
                    {data && (
                        <ul className="divide-y divide-secondary rounded-xl bg-primary shadow-xs ring-1 ring-secondary">
                            {data.users.map((u) => (
                                <li key={u.id} className="flex items-center gap-4 px-4 py-4 sm:px-5">
                                    <RestaurantAvatar name={u.name} />
                                    <div className="flex min-w-0 flex-1 flex-col gap-2 md:flex-row md:items-center md:gap-6">
                                        <div className="min-w-0 md:w-56">
                                            <p className="truncate text-sm font-semibold text-primary">
                                                {u.name} {u.id === me?.id && <span className="font-normal text-tertiary">(you)</span>}
                                            </p>
                                            <p className="truncate text-sm text-tertiary">{u.username}</p>
                                        </div>
                                        <div className="flex flex-1 flex-wrap gap-1.5">
                                            <Badge color={u.role === "admin" ? "brand" : "blue"} size="sm">
                                                {u.role === "admin" ? "Admin" : "Captain"}
                                            </Badge>
                                            {!u.is_active && (
                                                <Badge color="error" size="sm">
                                                    Can't sign in
                                                </Badge>
                                            )}
                                            {u.role === "admin" ? (
                                                <Badge color="gray" size="sm">
                                                    All restaurants
                                                </Badge>
                                            ) : u.restaurant_ids.length ? (
                                                u.restaurant_ids.map((id) => (
                                                    <Badge key={id} color="gray" size="sm">
                                                        {restaurantName(id)}
                                                    </Badge>
                                                ))
                                            ) : (
                                                <Badge color="warning" size="sm">
                                                    No restaurants
                                                </Badge>
                                            )}
                                        </div>
                                    </div>
                                    <ButtonUtility size="sm" color="tertiary" icon={Edit01} tooltip={`Edit ${u.name}`} onClick={() => open(u)} />
                                </li>
                            ))}
                        </ul>
                    )}
                </StaffSection>
                {data && <AttendanceRoster restaurants={data.restaurants} />}
            </div>
            <UserModal
                isOpen={isOpen}
                onOpenChange={setIsOpen}
                user={editing}
                isSelf={!!editing && editing.id === me?.id}
                restaurants={data?.restaurants ?? []}
                onSaved={() => void reload()}
            />
        </>
    );
};
