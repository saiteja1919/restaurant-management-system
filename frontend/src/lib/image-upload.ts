import { api } from "./api";

export async function uploadMenuImage(file: File): Promise<string> {
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Choose a JPG, PNG, or WebP image.");
    if (file.size > 5 * 1024 * 1024) throw new Error("Images must be 5 MB or smaller.");
    const signed = await api.imageUploadSignature();
    const form = new FormData();
    Object.entries(signed.params).forEach(([key, value]) => form.append(key, value));
    form.append("api_key", signed.api_key);
    form.append("signature", signed.signature);
    form.append("file", file);
    const response = await fetch(signed.upload_url, { method: "POST", body: form, signal: AbortSignal.timeout(120_000) });
    const body = await response.json();
    if (!response.ok || typeof body.secure_url !== "string") throw new Error("Image upload failed. Please try again.");
    return body.secure_url;
}
