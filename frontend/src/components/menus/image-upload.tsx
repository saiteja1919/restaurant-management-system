import { useState } from "react";
import { uploadMenuImage } from "@/lib/image-upload";

export function MenuImageUpload({ multiple = false, disabled = false, onUploaded, onBusyChange }: {
    multiple?: boolean;
    disabled?: boolean;
    onUploaded: (name: string, url: string) => void;
    onBusyChange?: (busy: boolean) => void;
}) {
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [progress, setProgress] = useState("");
    return <div className="flex flex-col gap-2">
        <label className="text-sm font-medium text-secondary">
            {multiple ? "Upload menu images" : "Upload image"}
            <input type="file" accept="image/jpeg,image/png,image/webp" multiple={multiple} disabled={disabled || busy}
                className="mt-2 block w-full rounded-lg border border-secondary p-2 text-sm text-primary"
                onChange={async (event) => {
                    const files = Array.from(event.target.files ?? []);
                    event.target.value = "";
                    if (!files.length) return;
                    setBusy(true); onBusyChange?.(true); setError("");
                    try {
                        for (let i = 0; i < files.length; i++) {
                            setProgress(`Uploading ${i + 1} of ${files.length}…`);
                            const url = await uploadMenuImage(files[i]);
                            onUploaded(files[i].name, url);
                        }
                    } catch (error) { setError(error instanceof Error ? error.message : "Image upload failed."); }
                    finally { setBusy(false); onBusyChange?.(false); setProgress(""); }
                }} />
        </label>
        <p className="text-xs text-tertiary">JPG, PNG, or WebP. Maximum 5 MB per image.</p>
        <p role="status" className="text-sm text-secondary">{progress}</p>
        {error && <p role="alert" className="text-sm text-error-primary">{error}</p>}
    </div>;
}
