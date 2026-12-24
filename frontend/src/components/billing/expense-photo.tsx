import { useId, useRef, useState } from "react";
import { UploadCloud02 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { api } from "@/lib/api";

async function compressPhoto(file: File): Promise<string> {
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Choose a JPG, PNG, or WebP photo.");
    if (file.size > 10 * 1024 * 1024) throw new Error("Choose a photo smaller than 10 MB.");
    const bitmap = await createImageBitmap(file);
    try {
        const canvas = document.createElement("canvas");
        const scale = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
        canvas.width = Math.max(1, Math.round(bitmap.width * scale));
        canvas.height = Math.max(1, Math.round(bitmap.height * scale));
        const context = canvas.getContext("2d");
        if (!context) throw new Error("Could not prepare the photo.");
        context.fillStyle = "white";
        context.fillRect(0, 0, canvas.width, canvas.height);
        context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
        for (const quality of [0.85, 0.7, 0.55, 0.4]) {
            const photo = canvas.toDataURL("image/jpeg", quality);
            if (atob(photo.split(",")[1]).length <= 250000) return photo;
        }
        throw new Error("Photo is too detailed to fit. Crop to the receipt and try again.");
    } finally { bitmap.close(); }
}

export function ExpensePhotoInput({ value, onChange, disabled, onBusyChange, uploadError }: {
    value?: string; onChange: (photo: string) => void; disabled: boolean; onBusyChange: (busy: boolean) => void; uploadError?: string;
}) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [fileName, setFileName] = useState("");
    const inputRef = useRef<HTMLInputElement>(null);
    const inputId = useId();
    const hintId = useId();
    return <div className="flex flex-col gap-2">
        <label htmlFor={inputId} className="text-sm font-medium text-secondary">Receipt photo (optional)</label>
        <div className={`flex flex-col gap-3 rounded-xl border border-dashed border-secondary bg-secondary p-4 sm:flex-row sm:items-center ${disabled || busy ? "opacity-60" : ""}`}>
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary text-fg-brand-primary shadow-xs ring-1 ring-secondary ring-inset">
                <UploadCloud02 className="size-5" aria-hidden="true" />
            </span>
            <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-primary" title={value ? fileName : undefined}>
                    {value ? fileName || "Receipt photo selected" : "Add a receipt photo"}
                </p>
                <p id={hintId} className="mt-0.5 text-xs text-tertiary">JPG, PNG or WebP · Up to 10 MB</p>
            </div>
            <Button type="button" size="sm" color="secondary" isDisabled={disabled || busy}
                aria-describedby={hintId} onClick={() => inputRef.current?.click()}>
                {busy ? "Preparing photo…" : value ? "Change photo" : "Choose photo"}
            </Button>
            <input ref={inputRef} id={inputId} type="file" accept="image/jpeg,image/png,image/webp" disabled={disabled || busy}
                hidden onChange={async (event) => {
                    const file = event.target.files?.[0]; event.target.value = "";
                    if (!file) return;
                    setBusy(true); onBusyChange(true); setError("");
                    try { onChange(await compressPhoto(file)); setFileName(file.name); }
                    catch (error) { setError(error instanceof Error ? error.message : "Could not prepare photo."); }
                    finally { setBusy(false); onBusyChange(false); }
                }} />
        </div>
        <p className="text-xs text-tertiary">Compressed to at most 250 KB. Kept until manually removed.</p>
        {busy && <p role="status" className="text-sm text-secondary">Preparing photo…</p>}
        {value && <><img src={value} alt="Receipt preview" className="max-h-72 rounded-lg object-contain" /><Button type="button" size="sm" color="secondary" isDisabled={disabled || busy} onClick={() => onChange("")}>Remove photo</Button></>}
        {error && <p role="alert" className="text-sm text-error-primary">{error}</p>}
        {uploadError && <p role="alert" className="text-sm text-error-primary">{uploadError}</p>}
    </div>;
}

export function ExpenseReceipt({ id, hasReceipt, onChanged }: { id: number; hasReceipt: boolean; onChanged: () => void }) {
    const [photo, setPhoto] = useState<string>();
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [selected, setSelected] = useState<string>();
    const [preparing, setPreparing] = useState(false);
    const [uploadError, setUploadError] = useState<string>();
    return <div className="flex flex-col gap-2 px-4 pb-4">
        <details>
            <summary className="cursor-pointer text-sm font-medium text-secondary">{hasReceipt ? "Replace receipt photo" : "Attach receipt photo"}</summary>
            <div className="mt-2 flex flex-col gap-2">
                <ExpensePhotoInput value={selected} onChange={(value) => { setSelected(value); setUploadError(undefined); }}
                    disabled={busy} onBusyChange={setPreparing} uploadError={uploadError} />
                <Button type="button" size="sm" color="secondary" isDisabled={!selected || busy || preparing} onClick={async () => {
                    if (!selected) return;
                    setBusy(true); setUploadError(undefined);
                    try { await api.uploadExpenseReceipt(id, selected); setSelected(undefined); setPhoto(undefined); onChanged(); }
                    catch (error) { setUploadError(error instanceof Error ? error.message : "Could not upload receipt. Please retry."); }
                    finally { setBusy(false); }
                }}>{uploadError ? "Retry receipt upload" : "Upload receipt"}</Button>
            </div>
        </details>
        {hasReceipt && <>
        <div className="flex gap-2">
            <Button size="sm" color="secondary" isDisabled={busy || preparing} onClick={async () => {
                if (photo) { setPhoto(undefined); return; }
                setBusy(true); setError("");
                try { setPhoto((await api.getExpenseReceipt(id)).url); }
                catch (error) { setError(error instanceof Error ? error.message : "Could not load receipt."); }
                finally { setBusy(false); }
            }}>{photo ? "Hide receipt" : "View receipt"}</Button>
            <Button size="sm" color="secondary" isDisabled={busy || preparing} onClick={async () => {
                setBusy(true); setError("");
                try { await api.removeExpenseReceipt(id); setPhoto(undefined); onChanged(); }
                catch (error) { setError(error instanceof Error ? error.message : "Could not remove receipt."); }
                finally { setBusy(false); }
            }}>Remove receipt photo</Button>
        </div>
        {photo && <img src={photo} referrerPolicy="no-referrer" alt="Expense receipt" className="max-h-[36rem] object-contain" />}
        {error && <p role="alert" className="text-sm text-error-primary">{error}</p>}
        </>}
    </div>;
}
