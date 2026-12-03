import { useEffect, useState } from "react";
import { Building02, MarkerPin01 } from "@untitledui/icons";
import { FormModal } from "@/components/feedback/form-modal";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { ApiError, type Restaurant, api } from "@/lib/api";

interface CreateRestaurantModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    onCreated: (restaurant: Restaurant) => void;
}

export const CreateRestaurantModal = ({ isOpen, onOpenChange, onCreated }: CreateRestaurantModalProps) => {
    const [name, setName] = useState("");
    const [location, setLocation] = useState("");
    const [tableCount, setTableCount] = useState<number>(10);
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<ApiError>();

    useEffect(() => {
        if (isOpen) {
            setName("");
            setLocation("");
            setTableCount(10);
            setError(undefined);
        }
    }, [isOpen]);

    const submit = async () => {
        setIsSubmitting(true);
        setError(undefined);
        try {
            const restaurant = await api.createRestaurant({ name, location, table_count: tableCount });
            onCreated(restaurant);
            onOpenChange(false);
        } catch (err) {
            setError(err as ApiError);
        } finally {
            setIsSubmitting(false);
        }
    };

    const fieldError = (field: string) => error?.fieldErrors?.[field];
    const hasFieldErrors = error && Object.keys(error.fieldErrors ?? {}).length > 0;

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={Building02}
            title="Add a restaurant"
            description="Register a new location. You can assign menus to it afterwards."
            submitLabel="Add restaurant"
            isSubmitting={isSubmitting}
            isSubmitDisabled={!name.trim() || !location.trim() || Number.isNaN(tableCount)}
            error={hasFieldErrors ? undefined : error?.message}
            onSubmit={submit}
        >
            <Input
                autoFocus
                isRequired
                label="Restaurant name"
                placeholder="e.g. Spice Route"
                value={name}
                onChange={setName}
                isInvalid={!!fieldError("name")}
                hint={fieldError("name")}
            />
            <Input
                isRequired
                label="Location"
                placeholder="e.g. Banjara Hills, Hyderabad"
                icon={MarkerPin01}
                value={location}
                onChange={setLocation}
                isInvalid={!!fieldError("location")}
                hint={fieldError("location")}
            />
            <InputNumber
                isRequired
                label="Number of tables"
                minValue={0}
                step={1}
                value={tableCount}
                onChange={setTableCount}
                isInvalid={!!fieldError("table_count")}
                hint={fieldError("table_count") ?? "Dine-in orders are taken against these tables."}
            />
        </FormModal>
    );
};
