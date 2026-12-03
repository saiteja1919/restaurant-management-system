import { useEffect, useState } from "react";
import { BookOpen01, Tag01 } from "@untitledui/icons";
import { FormModal } from "@/components/feedback/form-modal";
import { Input } from "@/components/base/input/input";
import { ApiError, type Menu, api } from "@/lib/api";
import { rememberMenu } from "@/lib/menu-catalog";

interface CreateMenuModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    onCreated: (menu: Menu) => void | Promise<void>;
    /** Shown in the description when the menu will be assigned straight away. */
    restaurantName?: string;
}

export const CreateMenuModal = ({ isOpen, onOpenChange, onCreated, restaurantName }: CreateMenuModalProps) => {
    const [name, setName] = useState("");
    const [brand, setBrand] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<ApiError>();

    useEffect(() => {
        if (isOpen) {
            setName("");
            setBrand("");
            setError(undefined);
        }
    }, [isOpen]);

    const submit = async () => {
        setIsSubmitting(true);
        setError(undefined);
        try {
            const menu = await api.createMenu({ name, brand: brand.trim() || null });
            rememberMenu(menu);
            await onCreated(menu);
            onOpenChange(false);
        } catch (err) {
            setError(err as ApiError);
        } finally {
            setIsSubmitting(false);
        }
    };

    const nameError = error?.fieldErrors?.name ? "Enter a menu name" : undefined;

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={BookOpen01}
            title="Create a menu"
            description={
                restaurantName ? `The new menu will be assigned to ${restaurantName}.` : "Menus can be shared across restaurants and assigned per location."
            }
            submitLabel={restaurantName ? "Create & assign" : "Create menu"}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!name.trim()}
            error={nameError ? undefined : error?.message}
            onSubmit={submit}
        >
            <Input
                autoFocus
                isRequired
                label="Menu name"
                placeholder="e.g. Lunch specials"
                value={name}
                onChange={setName}
                isInvalid={!!nameError}
                hint={nameError}
            />
            <Input
                label="Brand"
                placeholder="Optional, e.g. Spice Route Express"
                icon={Tag01}
                value={brand}
                onChange={setBrand}
                hint="Group menus that belong to the same brand."
            />
        </FormModal>
    );
};
