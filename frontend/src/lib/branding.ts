import defaults from "@/config/branding.json";

export const branding = {
    name: import.meta.env.VITE_APP_NAME?.trim() || defaults.name,
    description: defaults.description,
};
