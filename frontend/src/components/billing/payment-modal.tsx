import { useState } from "react";
import { BankNote01, CreditCard01, QrCode01, Wallet02 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type OrderBilling, type PaymentMethod, api } from "@/lib/api";
import { formatRupees } from "@/lib/format";

const methods = [
    { id: "card", label: "Card", icon: CreditCard01 },
    { id: "upi", label: "UPI", icon: QrCode01 },
    { id: "cash", label: "Cash", icon: BankNote01 },
] as const;

interface PaymentModalProps {
    bill: OrderBilling;
    orderLabel: string;
    onClose: () => void;
    onPaid: () => void;
    onConflict: () => void;
}

export const PaymentModal = ({ bill, orderLabel, onClose, onPaid, onConflict }: PaymentModalProps) => {
    const [method, setMethod] = useState<PaymentMethod>();
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const amount = formatRupees(bill.amount_due);

    const submit = async () => {
        if (!method || bill.status !== "checked_out" || bill.settled) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            await api.recordOrderPayment(bill.order_id, { method, amount: bill.amount_due });
            onPaid();
            onClose();
        } catch (error) {
            setError((error as Error).message);
            if (error instanceof ApiError && error.status === 409) onConflict();
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && onClose()}
            icon={Wallet02}
            title={`Collect ${amount}`}
            description={orderLabel}
            submitLabel={`Record ${amount} received`}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!method || bill.status !== "checked_out" || bill.settled}
            error={error}
            onSubmit={submit}
        >
            <div className="grid grid-cols-3 gap-2" role="group" aria-label="Payment method">
                {methods.map((option) => (
                    <Button
                        key={option.id}
                        color={method === option.id ? "primary" : "secondary"}
                        iconLeading={option.icon}
                        aria-pressed={method === option.id}
                        isDisabled={isSubmitting}
                        onClick={() => setMethod(option.id)}
                    >
                        {option.label}
                    </Button>
                ))}
            </div>
        </FormModal>
    );
};
