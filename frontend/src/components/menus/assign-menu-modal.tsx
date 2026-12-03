import { useEffect, useMemo, useState } from "react";
import { BookOpen01, Link01, Plus } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { FormModal } from "@/components/feedback/form-modal";
import { Select } from "@/components/base/select/select";
import { ApiError, type Menu, api } from "@/lib/api";

interface AssignMenuModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    restaurant: { id: number; name: string };
    /** Every known menu. */
    menus: Menu[];
    /** Menus already assigned to this restaurant. */
    assignedIds: Set<number>;
    onAssigned: () => void;
    onCreateNew: () => void;
}

export const AssignMenuModal = ({ isOpen, onOpenChange, restaurant, menus, assignedIds, onAssigned, onCreateNew }: AssignMenuModalProps) => {
    const [menuId, setMenuId] = useState<number | null>(null);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();

    const available = useMemo(() => menus.filter((m) => !assignedIds.has(m.id)), [menus, assignedIds]);
    const items = available.map((m) => ({ id: m.id, label: m.name, supportingText: m.brand ?? undefined, icon: BookOpen01 }));

    useEffect(() => {
        if (isOpen) {
            setMenuId(null);
            setError(undefined);
        }
    }, [isOpen]);

    const submit = async () => {
        if (menuId === null) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            await api.assignMenu(restaurant.id, menuId);
            onAssigned();
            onOpenChange(false);
        } catch (err) {
            setError((err as ApiError).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={Link01}
            title={`Assign a menu to ${restaurant.name}`}
            description="Pick an existing menu. The same menu can be served at several locations."
            submitLabel="Assign menu"
            isSubmitting={isSubmitting}
            isSubmitDisabled={menuId === null}
            error={error}
            onSubmit={submit}
        >
            {available.length > 0 ? (
                <Select
                    label="Menu"
                    placeholder="Select a menu"
                    items={items}
                    selectedKey={menuId}
                    onSelectionChange={(key) => setMenuId(key === null ? null : Number(key))}
                >
                    {(item) => (
                        <Select.Item id={item.id} supportingText={item.supportingText} icon={item.icon}>
                            {item.label}
                        </Select.Item>
                    )}
                </Select>
            ) : (
                <p className="rounded-lg bg-secondary px-3 py-2.5 text-sm text-tertiary">
                    {menus.length === 0 ? "No menus exist yet." : "Every known menu is already assigned here."} Create a new one instead.
                </p>
            )}
            <Button type="button" color="link-color" size="sm" iconLeading={Plus} onClick={onCreateNew} className="self-start">
                Create a new menu
            </Button>
        </FormModal>
    );
};
