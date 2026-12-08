import { useEffect, useState } from "react";
import { Trash01 } from "@untitledui/icons";
import { Input } from "@/components/base/input/input";
import { InputNumber } from "@/components/base/input/input-number";
import { FormModal } from "@/components/feedback/form-modal";
import { type Bill, type BillItem, api } from "@/lib/api";

const REASONS = ["Guest changed their mind", "Entered by mistake", "Item not available"];

interface RemoveItemModalProps {
    billId: number;
    /** The item to remove; the modal is open while this is set. */
    item: BillItem | undefined;
    onClose: () => void;
    onRemoved: (bill: Bill) => void;
}

export const RemoveItemModal = ({ billId, item, onClose, onRemoved }: RemoveItemModalProps) => {
    const [count, setCount] = useState(1);
    const [reason, setReason] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();

    useEffect(() => {
        setCount(1);
        setReason("");
        setError(undefined);
    }, [item]);

    const submit = async () => {
        if (!item) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            onRemoved(await api.reduceBillItem(billId, item.id, item.quantity - count, reason));
            onClose();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen={!!item}
            onOpenChange={(open) => !open && onClose()}
            icon={Trash01}
            title={`Remove ${item?.name ?? "item"}`}
            description="The item was already ordered, so the reason is kept with the bill."
            submitLabel="Remove"
            isSubmitting={isSubmitting}
            isSubmitDisabled={!reason.trim() || Number.isNaN(count)}
            error={error}
            onSubmit={submit}
        >
            {item && item.quantity > 1 && (
                <InputNumber label={`How many of ${item.quantity}?`} minValue={1} maxValue={item.quantity} step={1} value={count} onChange={setCount} />
            )}
            <div className="flex flex-col gap-2">
                <Input isRequired label="Reason" placeholder="Why is it being removed?" maxLength={200} value={reason} onChange={setReason} />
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
        </FormModal>
    );
};
