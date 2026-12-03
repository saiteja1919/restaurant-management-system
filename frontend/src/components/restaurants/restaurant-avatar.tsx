import { Avatar } from "@/components/base/avatar/avatar";

const initialsOf = (name: string) =>
    name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((word) => word[0]?.toUpperCase() ?? "")
        .join("");

export const RestaurantAvatar = ({ name, size = "md" }: { name: string; size?: "sm" | "md" | "lg" | "xl" }) => (
    <Avatar size={size} initials={initialsOf(name)} alt={name} />
);
