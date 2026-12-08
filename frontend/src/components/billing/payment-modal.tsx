import { useEffect, useState } from "react";
import { BankNote01, Phone, QrCode01, User01, Wallet02 } from "@untitledui/icons";
import { Input } from "@/components/base/input/input";
import { FormModal } from "@/components/feedback/form-modal";
import { ApiError, type Bill, type PaymentMethod, api } from "@/lib/api";
import { formatRupees } from "@/lib/format";
import { cx } from "@/utils/cx";

const METHODS: { id: PaymentMethod; label: string; icon: typeof QrCode01 }[] = [
    { id: "upi", label: "UPI", icon: QrCode01 },
    { id: "cash", label: "Cash", icon: BankNote01 },
];

interface PaymentModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    bill: Bill;
    onPaid: (bill: Bill) => void;
    /** The bill changed or was closed by someone else. */
    onConflict: () => void;
}

/** Customer details come first: the payment options stay locked until they are filled in. */
export const PaymentModal = ({ isOpen, onOpenChange, bill, onPaid, onConflict }: PaymentModalProps) => {
    const [name, setName] = useState("");
    const [phone, setPhone] = useState("");
    const [method, setMethod] = useState<PaymentMethod>();
    const [reference, setReference] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<ApiError>();

    useEffect(() => {
        if (!isOpen) return;
        setName("");
        setPhone("");
        setMethod(undefined);
        setReference("");
        setError(undefined);
    }, [isOpen]);

    const hasCustomer = name.trim() !== "" && phone.replace(/\D/g, "").length >= 8;

    const submit = async () => {
        if (!method) return;
        setIsSubmitting(true);
        setError(undefined);
        try {
            const paid = await api.payBill(bill.id, {
                method,
                customer: { name, phone },
                expected_total: bill.total,
                upi_reference: method === "upi" ? reference.trim() || null : null,
            });
            onPaid(paid);
            onOpenChange(false);
        } catch (err) {
            setError(err as ApiError);
            if ((err as ApiError).status === 409) onConflict();
        } finally {
            setIsSubmitting(false);
        }
    };

    const fieldErrors = error?.fieldErrors ?? {};

    return (
        <FormModal
            isOpen={isOpen}
            onOpenChange={onOpenChange}
            icon={Wallet02}
            title={`Collect ${formatRupees(bill.total)}`}
            description={`Table ${bill.table_number} · Bill #${bill.id}`}
            submitLabel={`${formatRupees(bill.total)} received`}
            isSubmitting={isSubmitting}
            isSubmitDisabled={!hasCustomer || !method || bill.status !== "open"}
            error={Object.keys(fieldErrors).length ? undefined : error?.message}
            onSubmit={submit}
        >
            <p className="text-sm font-semibold text-secondary">1. Customer details</p>
            <Input
                autoFocus
                isRequired
                label="Name"
                icon={User01}
                maxLength={200}
                value={name}
                onChange={setName}
                isInvalid={!!fieldErrors.name}
                hint={fieldErrors.name}
            />
            <Input
                isRequired
                label="Mobile number"
                icon={Phone}
                type="tel"
                inputMode="tel"
                placeholder="98765 43210"
                value={phone}
                onChange={(value) => {
                    setPhone(value);
                    setError(undefined);
                }}
                isInvalid={!!fieldErrors.phone}
                hint={fieldErrors.phone}
            />

            <p className={cx("text-sm font-semibold", hasCustomer ? "text-secondary" : "text-disabled")}>2. Payment method</p>
            <div role="group" aria-label="Payment method" className="grid grid-cols-2 gap-3">
                {METHODS.map(({ id, label, icon: Icon }) => (
                    <button
                        key={id}
                        type="button"
                        disabled={!hasCustomer}
                        aria-pressed={method === id}
                        onClick={() => setMethod(id)}
                        className={cx(
                            "flex items-center justify-center gap-2 rounded-xl p-4 text-md font-semibold outline-focus-ring transition duration-100 ease-linear focus-visible:outline-2 disabled:cursor-not-allowed disabled:opacity-50",
                            method === id ? "bg-brand-primary text-brand-secondary ring-2 ring-brand" : "bg-primary text-secondary ring-1 ring-primary hover:bg-primary_hover",
                        )}
                    >
                        <Icon className="size-5" aria-hidden="true" />
                        {label}
                    </button>
                ))}
            </div>
            {method === "upi" && (
                <Input label="UPI reference" placeholder="Optional, from the payment app" maxLength={100} value={reference} onChange={setReference} />
            )}
        </FormModal>
    );
};
