import { useState } from "react";
import { BankNote01, CreditCard01, QrCode01, Wallet02 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type OrderBilling, type PaymentInput, type PaymentMethod, api } from "@/lib/api";
import { formatRupees, toPaise } from "@/lib/format";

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
    const [split, setSplit] = useState(false);
    const [amounts, setAmounts] = useState<Record<PaymentMethod, string>>({ card: "", upi: "", cash: "" });
    const [reference, setReference] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();
    const amount = formatRupees(bill.amount_due);
    const entries = methods.filter(({ id }) => amounts[id] !== "").map(({ id }) => ({ method: id, amount: amounts[id] }));
    const validSplit = entries.length >= 2 && entries.every((entry) => /^\d+(?:\.\d{1,2})?$/.test(entry.amount) && toPaise(entry.amount) > 0)
        && entries.reduce((sum, entry) => sum + toPaise(entry.amount), 0) === toPaise(bill.amount_due);
    const canSubmit = (split ? validSplit : !!method) && bill.status === "checked_out" && !bill.settled;
    const withReference = (payment: PaymentInput): PaymentInput =>
        payment.method === "upi" && reference.trim() ? { ...payment, upi_reference: reference.trim() } : payment;

    const submit = async () => {
        if (!canSubmit || isSubmitting) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            if (split) await api.recordOrderSplitPayment(bill.order_id, entries.map(withReference));
            else if (method) await api.recordOrderPayment(bill.order_id, withReference({ method, amount: bill.amount_due }));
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
            isSubmitDisabled={!canSubmit}
            error={error}
            onSubmit={submit}
        >
            <div className="flex gap-2">
                <Button color={!split ? "primary" : "secondary"} onClick={() => setSplit(false)} isDisabled={isSubmitting}>Single method</Button>
                <Button color={split ? "primary" : "secondary"} onClick={() => setSplit(true)} isDisabled={isSubmitting}>Split payment</Button>
            </div>
            {split ? <div className="flex flex-col gap-3">
                <p className="text-sm text-tertiary">Enter amounts for at least two methods. The total must equal {amount}.</p>
                {methods.map((option) => <Input key={option.id} label={`${option.label} amount (₹)`} inputMode="decimal" value={amounts[option.id]} isDisabled={isSubmitting} onChange={(value) => setAmounts((current) => ({ ...current, [option.id]: value }))} />)}
            </div> : <div className="grid grid-cols-3 gap-2" role="group" aria-label="Payment method">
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
            </div>}
            {(split ? amounts.upi !== "" : method === "upi") && (
                <Input label="UPI reference" placeholder="Optional" maxLength={100} value={reference} onChange={setReference} isDisabled={isSubmitting} />
            )}
        </FormModal>
    );
};
