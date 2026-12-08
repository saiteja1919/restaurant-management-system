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

/** Portion label → rupee amount as a decimal string, e.g. { Half: "99.50", Full: "175.00" }. */
export type PortionPrices = Record<string, string>;

export interface MenuItem {
    id: number;
    menu_id: number | null;
    name: string;
    category: string;
    image_url: string | null;
    description: string | null;
    prices: PortionPrices;
}

export type MenuItemInput = Omit<MenuItem, "id" | "menu_id">;
export type MenuItemUpdate = Partial<Omit<MenuItem, "id">>;

export interface MenuWithItems extends Menu {
    items: MenuItem[];
}

/** One batch entry: omit `id` to create, set it to replace that item on the menu. */
export type MenuItemBatchEntry = MenuItemInput & { id?: number };

export interface MenuItemBatchResult {
    created: number;
    updated: number;
    /** Indexes of new entries not added because the menu already has that name and category. */
    skipped: number[];
    items: MenuItem[];
}

export type Role = "admin" | "captain";

export interface User {
    id: number;
    name: string;
    username: string;
    role: Role;
    is_active: boolean;
    /** Restaurants allocated to a captain. Empty for admins, who can use all of them. */
    restaurant_ids: number[];
}

export interface UserInput {
    name: string;
    username: string;
    password: string;
    role: Role;
    restaurant_ids: number[];
}

export type UserUpdate = Partial<Omit<UserInput, "username"> & { is_active: boolean }>;

export interface LoginResult {
    access_token: string;
    expires_in: number;
    user: User;
}

export type PaymentMethod = "upi" | "cash";

export interface BillItem {
    id: number;
    menu_item_id: number;
    name: string;
    portion: string;
    unit_price: string;
    quantity: number;
    amount: string;
}

export interface AccountingEntry {
    id: number;
    bill_id: number;
    restaurant_id: number;
    table_number: number;
    customer: { id: number; name: string; phone: string };
    method: PaymentMethod;
    amount: string;
    upi_reference: string | null;
    received_by: string;
    received_at: string;
}

export interface Bill {
    id: number;
    restaurant_id: number;
    table_number: number;
    status: "open" | "paid" | "void";
    opened_at: string;
    opened_by: string;
    items: BillItem[];
    total: string;
    payment: AccountingEntry | null;
}

export interface OrderItem {
    menu_item_id: number;
    portion: string;
    quantity: number;
}

export interface PaymentInput {
    method: PaymentMethod;
    customer: { name: string; phone: string };
    /** The total shown to the guest; the API refuses the payment if the bill has changed since. */
    expected_total: string;
    upi_reference: string | null;
}

export interface AccountingPage {
    entries: AccountingEntry[];
    count: number;
    cash_total: string;
    upi_total: string;
    total: string;
}

export interface AccountingFilters {
    restaurant_id?: number;
    method?: PaymentMethod;
    received_from?: string;
    received_before?: string;
    limit?: number;
    offset?: number;
}

/** Server-side limit on entries per batch request. */
export const MAX_BATCH_ITEMS = 1000;

const BASE_URL = import.meta.env.VITE_API_URL ?? "/api";

export interface ValidationIssue {
    loc: (string | number)[];
    msg: string;
}

export class ApiError extends Error {
    readonly status: number;
    /** Field name → message, from FastAPI 422 validation errors. */
    readonly fieldErrors: Record<string, string>;
    /** Raw FastAPI 422 issues, for callers that need the full location (e.g. batch entry index). */
    readonly issues: ValidationIssue[];

    constructor(status: number, message: string, fieldErrors: Record<string, string> = {}, issues: ValidationIssue[] = []) {
        super(message);
        this.status = status;
        this.fieldErrors = fieldErrors;
        this.issues = issues;
    }
}

// ---------- session token ----------

const TOKEN_KEY = "rms.token";

export const session = {
    getToken: () => localStorage.getItem(TOKEN_KEY),
    setToken: (token: string) => localStorage.setItem(TOKEN_KEY, token),
    clear: () => localStorage.removeItem(TOKEN_KEY),
    /** Called when the API stops accepting the token (expired, password changed, deactivated). */
    onExpired: () => {},
};

const cleanMessage = (msg: string) => msg.replace(/^Value error, /, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const token = session.getToken();
    let response: Response;
    try {
        response = await fetch(`${BASE_URL}${path}`, {
            ...init,
            headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }), ...init?.headers },
        });
    } catch {
        throw new ApiError(0, "Can't reach the API. Is the backend running on port 8000?");
    }

    if (response.status === 204) return undefined as T;

    const body = await response.json().catch(() => null);

    // Ignore a late answer to an old token after someone has signed in again.
    if (response.status === 401 && token && token === session.getToken()) {
        session.clear();
        session.onExpired();
    }

    if (!response.ok) {
        const detail = body?.detail;
        if (Array.isArray(detail)) {
            const fieldErrors: Record<string, string> = {};
            for (const issue of detail as ValidationIssue[]) {
                const field = String(issue.loc.at(-1));
                fieldErrors[field] ??= cleanMessage(issue.msg);
            }
            throw new ApiError(response.status, "Please fix the highlighted fields.", fieldErrors, detail as ValidationIssue[]);
        }
        if (response.status >= 500) {
            throw new ApiError(response.status, `The API returned an error (${response.status}). Is the backend running on port 8000?`);
        }
        throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status})`);
    }

    return body as T;
}

export const api = {
    login: (username: string, password: string) =>
        request<LoginResult>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
    getMe: () => request<User>("/auth/me"),

    listUsers: () => request<User[]>("/users"),
    createUser: (input: UserInput) => request<User>("/users", { method: "POST", body: JSON.stringify(input) }),
    updateUser: (id: number, changes: UserUpdate) => request<User>(`/users/${id}`, { method: "PATCH", body: JSON.stringify(changes) }),

    listRestaurants: () => request<Restaurant[]>("/restaurants"),
    getRestaurant: (id: number) => request<Restaurant>(`/restaurants/${id}`),
    createRestaurant: (input: RestaurantInput) => request<Restaurant>("/restaurants", { method: "POST", body: JSON.stringify(input) }),

    updateRestaurant: (id: number, input: RestaurantInput) =>
        request<Restaurant>(`/restaurants/${id}`, { method: "PUT", body: JSON.stringify(input) }),

    listMenus: () => request<Menu[]>("/menus"),
    createMenu: (input: MenuInput) => request<Menu>("/menus", { method: "POST", body: JSON.stringify(input) }),
    listRestaurantMenus: (restaurantId: number) => request<Menu[]>(`/restaurants/${restaurantId}/menus`),
    assignMenu: (restaurantId: number, menuId: number) => request<void>(`/restaurants/${restaurantId}/menus/${menuId}`, { method: "POST" }),

    getMenu: (menuId: number) => request<MenuWithItems>(`/menus/${menuId}`),
    addMenuItem: (menuId: number, item: MenuItemInput) => request<MenuItem>(`/menus/${menuId}/items`, { method: "POST", body: JSON.stringify(item) }),
    saveMenuItems: (menuId: number, items: MenuItemBatchEntry[]) =>
        request<MenuItemBatchResult>(`/menus/${menuId}/items/batch`, { method: "POST", body: JSON.stringify({ items }) }),
    updateMenuItem: (itemId: number, changes: MenuItemUpdate) =>
        request<MenuItem>(`/menu-items/${itemId}`, { method: "PATCH", body: JSON.stringify(changes) }),

    listOpenBills: (restaurantId: number) => request<Bill[]>(`/restaurants/${restaurantId}/bills`),
    addToTable: (restaurantId: number, table: number, items: OrderItem[]) =>
        request<Bill>(`/restaurants/${restaurantId}/tables/${table}/items`, { method: "POST", body: JSON.stringify({ items }) }),
    reduceBillItem: (billId: number, billItemId: number, quantity: number, reason: string) =>
        request<Bill>(`/bills/${billId}/items/${billItemId}`, { method: "PATCH", body: JSON.stringify({ quantity, reason }) }),
    payBill: (billId: number, payment: PaymentInput) => request<Bill>(`/bills/${billId}/payment`, { method: "POST", body: JSON.stringify(payment) }),
    listAccounting: (filters: AccountingFilters) => {
        const query = new URLSearchParams();
        for (const [key, value] of Object.entries(filters)) if (value !== undefined) query.set(key, String(value));
        return request<AccountingPage>(`/accounting?${query}`);
    },
};
