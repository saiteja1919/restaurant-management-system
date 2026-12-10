import { useEffect, useState } from "react";
import { Trash01 } from "@untitledui/icons";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { FormModal } from "@/components/feedback/form-modal";
import { type OrderLine, api } from "@/lib/api";

const REASONS = ["Guest changed their mind", "Entered by mistake", "Item not available"];

interface RemoveItemModalProps {
    orderId: number;
    item: OrderLine & { name: string };
    onClose: () => void;
    onRemoved: () => void;
}

export const RemoveItemModal = ({ orderId, item, onClose, onRemoved }: RemoveItemModalProps) => {
    const [count, setCount] = useState(1);
    const [reason, setReason] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();

    useEffect(() => {
        setCount(1);
        setReason("");
        setError(undefined);
    }, [item]);

    const removesLine = count === item.quantity;
    const validCount = Number.isInteger(count) && count >= 1 && count <= item.quantity;
    const submit = async () => {
        if (!validCount) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            if (removesLine) {
                await api.removeOrderItem(orderId, item.id, reason.trim() || null);
            } else {
                await api.updateOrderQuantity(orderId, item.id, item.quantity - count);
            }
            onRemoved();
            onClose();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && onClose()}
            icon={Trash01}
            title={`Remove ${item.name}`}
            submitLabel="Remove"
            isSubmitting={isSubmitting}
            isSubmitDisabled={!validCount}
            error={error}
            onSubmit={submit}
        >
            {item.quantity > 1 && (
                <InputNumber label={`How many of ${item.quantity}?`} minValue={1} maxValue={item.quantity} step={1} value={count} onChange={setCount} />
            )}
            {removesLine && (
                <div className="flex flex-col gap-2">
                    <Input label="Removal comment (optional)" maxLength={200} value={reason} onChange={setReason} />
                    <div className="flex flex-wrap gap-1.5">
                        {REASONS.map((r) => (
                            <button
                                key={r}
                                type="button"
                                onClick={() => setReason(r)}
                                className="rounded-md bg-primary px-2 py-1 text-xs font-medium text-secondary ring-1 ring-primary transition duration-100 ease-linear ring-inset hover:bg-primary_hover"
                            >
                                {r}
                            </button>
                        ))}
                    </div>
                </div>
            )}
        </FormModal>
    );
};
