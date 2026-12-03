/** Typed client for the FastAPI backend in ../backend. */

export interface Restaurant {
    id: number;
    name: string;
    location: string;
    table_count: number;
}

export type RestaurantInput = Omit<Restaurant, "id">;

export interface Menu {
    id: number;
    name: string;
    brand: string | null;
}

export type MenuInput = Omit<Menu, "id">;

const BASE_URL = import.meta.env.VITE_API_URL ?? "/api";

interface ValidationIssue {
    loc: (string | number)[];
    msg: string;
}

export class ApiError extends Error {
    readonly status: number;
    /** Field name → message, from FastAPI 422 validation errors. */
    readonly fieldErrors: Record<string, string>;

    constructor(status: number, message: string, fieldErrors: Record<string, string> = {}) {
        super(message);
        this.status = status;
        this.fieldErrors = fieldErrors;
    }
}

const cleanMessage = (msg: string) => msg.replace(/^Value error, /, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
    let response: Response;
    try {
        response = await fetch(`${BASE_URL}${path}`, {
            ...init,
            headers: { "Content-Type": "application/json", ...init?.headers },
        });
    } catch {
        throw new ApiError(0, "Can't reach the API. Is the backend running on port 8000?");
    }

    if (response.status === 204) return undefined as T;

    const body = await response.json().catch(() => null);

    if (!response.ok) {
        const detail = body?.detail;
        if (Array.isArray(detail)) {
            const fieldErrors: Record<string, string> = {};
            for (const issue of detail as ValidationIssue[]) {
                const field = String(issue.loc.at(-1));
                fieldErrors[field] ??= cleanMessage(issue.msg);
            }
            throw new ApiError(response.status, "Please fix the highlighted fields.", fieldErrors);
        }
        if (response.status >= 500) {
            throw new ApiError(response.status, `The API returned an error (${response.status}). Is the backend running on port 8000?`);
        }
        throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status})`);
    }

    return body as T;
}

export const api = {
    listRestaurants: () => request<Restaurant[]>("/restaurants"),
    getRestaurant: (id: number) => request<Restaurant>(`/restaurants/${id}`),
    createRestaurant: (input: RestaurantInput) => request<Restaurant>("/restaurants", { method: "POST", body: JSON.stringify(input) }),

    createMenu: (input: MenuInput) => request<Menu>("/menus", { method: "POST", body: JSON.stringify(input) }),
    listRestaurantMenus: (restaurantId: number) => request<Menu[]>(`/restaurants/${restaurantId}/menus`),
    assignMenu: (restaurantId: number, menuId: number) => request<void>(`/restaurants/${restaurantId}/menus/${menuId}`, { method: "POST" }),
};
