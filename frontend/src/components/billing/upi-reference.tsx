import { useState } from "react";
import { QrCode01 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { FormModal } from "@/components/feedback/form-modal";
import { api, type UpiReferenceRequest } from "@/lib/api";
import { useAuth } from "@/providers/auth-provider";

interface ReferenceProps {
    orderId: number;
    invoiceNumber: number;
    reference?: string | null;
    review?: UpiReferenceRequest | null;
    onChange: () => Promise<void>;
}

const ReferenceForm = ({ orderId, invoiceNumber, reference, isAdmin, close, onChange }: Omit<ReferenceProps, "review"> & {
    isAdmin: boolean;
    close: () => void;
}) => {
    const [draft, setDraft] = useState(reference ?? "");
    const [saving, setSaving] = useState(false);
    const [error, setError] = useState<string>();
    const needsReview = !isAdmin && !reference;

    const save = async () => {
        const value = draft.trim();
        if (saving || (!isAdmin && !value)) return;
        setSaving(true);
        setError(undefined);
        try {
            if (needsReview) await api.submitUpiReference(orderId, value);
            else await api.updateUpiReference(orderId, value || null);
            close();
            await onChange();
        } catch (err) {
            setError((err as Error).message);
            setSaving(false);
        }
    };

    return (
        <FormModal
            isOpen
            onOpenChange={(open) => !open && !saving && close()}
            icon={QrCode01}
            title={needsReview ? "Submit UPI reference" : reference ? "Edit UPI reference" : "Add UPI reference"}
            description={`Invoice #${invoiceNumber}`}
            submitLabel={needsReview ? "Send for approval" : "Save reference"}
            isSubmitting={saving}
            isSubmitDisabled={!isAdmin && !draft.trim()}
            error={error}
            onSubmit={save}
        >
            <Input
                autoFocus label="UPI reference" maxLength={100} value={draft} onChange={setDraft} isDisabled={saving}
                hint={isAdmin && reference ? "Leave blank to clear the reference." : undefined}
            />
        </FormModal>
    );
};

export const UpiReference = ({ orderId, invoiceNumber, reference, review, onChange }: ReferenceProps) => {
    const isAdmin = useAuth().user?.role === "admin";
    const [editing, setEditing] = useState(false);
    const [reviewing, setReviewing] = useState(false);
    const [error, setError] = useState<string>();
    const pending = review?.status === "pending" ? review : undefined;

    const decide = async (status: "approved" | "rejected") => {
        if (!pending || reviewing) return;
        setReviewing(true);
        setError(undefined);
        try {
            await api.reviewUpiReference(orderId, pending.id, status);
            await onChange();
        } catch (err) {
            setError((err as Error).message);
        } finally {
            setReviewing(false);
        }
    };

    return (
        <div className="flex min-w-0 flex-col gap-1 text-sm">
            {reference && <p className="break-all text-tertiary">UPI reference {reference}</p>}
            <div className="receipt-screen-only flex flex-col gap-1">
                {pending ? (
                    <>
                        <p className="break-all text-tertiary">Awaiting approval · {pending.upi_reference}</p>
                        {isAdmin && (
                            <div className="flex flex-wrap gap-2">
                                <Button size="sm" color="secondary" isDisabled={reviewing} onClick={() => void decide("rejected")}>Reject</Button>
                                <Button size="sm" isDisabled={reviewing} onClick={() => void decide("approved")}>Approve reference</Button>
                            </div>
                        )}
                    </>
                ) : (
                    <>
                        {!reference && review?.status === "rejected" && <p className="text-tertiary">Reference request rejected</p>}
                        <Button className="self-start" color="link-gray" size="sm" onClick={() => setEditing(true)}>
                            {reference ? "Edit UPI reference" : isAdmin ? "Add UPI reference" : "Submit UPI reference"}
                        </Button>
                    </>
                )}
                <InlineError message={error} />
            </div>
            {editing && <ReferenceForm orderId={orderId} invoiceNumber={invoiceNumber} reference={reference} isAdmin={isAdmin} close={() => setEditing(false)} onChange={onChange} />}
        </div>
    );
};
