/** Typed client for the FastAPI backend in ../backend. */

export interface Restaurant {
    id: number;
    name: string;
    location: string;
    table_count: number;
}

export type SalesGrouping = "day" | "week" | "month";

export interface SalesFilters {
    start_date: string;
    end_date: string;
    group_by: SalesGrouping;
    restaurant_id: string;
}

export interface SalesItem {
    id: number;
    name: string;
    units: number;
    sales: string;
}

export interface SalesReport {
    billed: string;
    collected: string;
    outstanding: string;
    bills: number;
    average_bill: string;
    undated_bills: number;
    payments: Record<"cash" | "upi" | "card", string>;
    trend: { start: string; billed: string; bills: number }[];
    hourly_orders: number[];
    top_items: SalesItem[];
    slow_items: SalesItem[];
    zero_sales_items: SalesItem[];
    tables: { restaurant_id: number; restaurant: string; location: string; number: number; name: string; bills: number }[];
    customers: {
        identified_bills: number;
        repeat_customers: number;
        customers: { name: string; contact: string; visits: number; billed: string }[];
    };
}

export type RestaurantInput = Omit<Restaurant, "id">;

export interface AttendanceRosterMember {
    id: number;
    restaurant_id: number;
    name: string;
    started_on: string;
    ended_on: string | null;
    normal_work_minutes: number;
    work_schedules: { effective_from: string; normal_work_minutes: number }[];
    schedule_change_from: string;
}

export type AttendanceReportPeriod = "day" | "week" | "month";

export interface AttendanceReportFilters {
    period?: AttendanceReportPeriod;
    day?: string;
    memberId?: number;
}

export interface AttendanceReportTotals {
    days_worked: number;
    worked_seconds: number;
    overtime_seconds: number;
    incomplete_days: number;
}

export interface AttendanceReport {
    restaurant_id: number | null;
    restaurants: Restaurant[];
    period: AttendanceReportPeriod;
    day: string;
    date_from: string;
    date_to: string;
    today: string;
    time_zone: string;
    members: AttendanceRosterMember[];
    entries: (AttendanceReportTotals & {
        member: AttendanceRosterMember;
        days: {
            day: string;
            normal_work_minutes: number;
            worked_seconds: number;
            overtime_seconds: number;
            incomplete: boolean;
            has_punches: boolean;
        }[];
    })[];
    totals: AttendanceReportTotals;
}

export type AttendancePunchKind = "check_in" | "check_out";

export interface AttendancePunch {
    id: number;
    kind: AttendancePunchKind;
    attendance_at: string;
    entered_at: string;
    entered_by: string;
    missed: boolean;
    corrections: { previous_at: string; corrected_at: string; changed_at: string; changed_by: string; reason: string }[];
}

export interface AttendanceDay {
    restaurant_id: number | null;
    restaurants: Restaurant[];
    day: string;
    today: string;
    time_zone: string;
    can_record: boolean;
    entries: { member: AttendanceRosterMember; punches: AttendancePunch[]; can_record: boolean }[];
}

export interface TableLayout {
    ranges: [first: number, last: number][];
    names: Partial<Record<number, string>>;
}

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
    is_discontinued: boolean;
    /** False once taken off the default menu while restaurants that had it may still sell it. */
    in_default: boolean;
    name: string;
    category: string;
    image_url: string | null;
    description: string | null;
    prices: PortionPrices;
}

export type RestaurantItemStatus = "available" | "out_of_stock" | "discontinued";

/** A menu item as one restaurant sells it: its fields are that restaurant's values. */
export interface RestaurantMenuItem extends MenuItem {
    menu_name: string;
    status: RestaurantItemStatus;
    /** The item as its menu has it, before this restaurant's changes. */
    menu_values: Pick<MenuItem, "name" | "category" | "description" | "image_url" | "prices">;
    /** Fields this restaurant has changed. */
    customized: ("name" | "category" | "description" | "image_url" | "prices")[];
    /** Portions this restaurant sells at its own price. */
    price_overrides: PortionPrices;
}

/** How one restaurant should sell an item. Prices use the menu's portions; a portion left out uses the menu price. */
export type RestaurantItemInput = Pick<MenuItem, "name" | "category" | "description" | "image_url" | "prices">;

export type MenuItemInput = Omit<MenuItem, "id" | "menu_id" | "is_discontinued" | "in_default">;
/** Restaurant id → its own price for each portion; a portion left out sells at the menu price there. */
export type RestaurantPrices = Record<number, PortionPrices>;

export type MenuItemUpdate = Partial<Omit<MenuItem, "id">> & { restaurant_prices?: RestaurantPrices };

export interface MenuWithItems extends Menu {
    items: MenuItem[];
}

/** One batch entry: omit `id` to create, set it to replace that item on the menu. */
export type MenuItemBatchEntry = MenuItemInput & { id?: number };

export interface MenuItemBatchResult {
    created: number;
    updated: number;
    /** Zero-based indexes of new entries skipped because of a duplicate name and category. */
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

export type OrderStatus = "in_progress" | "checked_out" | "abandoned";
export type OrderStatusFilter = OrderStatus | "awaiting_payment" | "settled";
export type OrderType = "dine_in" | "takeaway";
export type PaymentMethod = "card" | "upi" | "cash";

export interface OrderLineInput {
    menu_item_id: number;
    portion: string;
    quantity: number;
}

export interface OrderLine extends OrderLineInput {
    id: number;
    unit_price: string;
    comment: string | null;
}

export interface OrderCustomer {
    customer_name: string | null;
    customer_phone: string | null;
    customer_email: string | null;
}

export interface Order extends OrderCustomer {
    id: number;
    restaurant_id: number;
    type: OrderType;
    status: OrderStatus;
    invoice_number: number;
    table_number: number | null;
    abandonment_reason: string | null;
    items: OrderLine[];
}

export interface TableOrder extends Order {
    type: "dine_in";
    table_number: number;
}

export interface TakeawayOrder extends Order {
    type: "takeaway";
    table_number: null;
}

export interface CheckoutAttribution {
    checked_out_at: string | null;
    checked_out_by?: string;
}

export type OrderListEntry = Pick<Order, "id" | "restaurant_id" | "type" | "status" | "invoice_number" | "table_number" | "customer_name"> & CheckoutAttribution & {
    table_name: string | null;
    created_at: string;
    settled: boolean;
};

interface OrderPage {
    orders: OrderListEntry[];
    has_more: boolean;
}

export interface TableOrderSummary {
    order_id: number;
    table_number: number;
    status: OrderStatus;
    item_count: number;
    total: string;
}

export interface PaymentInput {
    method: PaymentMethod;
    amount: string;
    upi_reference?: string;
}

export interface UpiReferenceRequest {
    id: number;
    upi_reference: string;
    status: "pending" | "approved" | "rejected";
}

export type AccountingEntry = Pick<Order, "id" | "restaurant_id" | "invoice_number" | "type" | "table_number" | "customer_name"> & {
    checked_out_at: string | null;
    amount_due: string;
    method: PaymentMethod | null;
    amount: string | null;
    upi_reference: string | null;
    upi_reference_request?: UpiReferenceRequest | null;
};

interface AccountingPage {
    entries: AccountingEntry[];
    has_more: boolean;
    payment_count: number;
    totals_by_method: Record<PaymentMethod, string>;
    total: string;
}

export type ExpenseStatus = "in_review" | "approved" | "reimbursed" | "rejected";
export type ExpenseReportInput = { restaurant_id: number; label: string; amount: string; incurred_by: string; spend_method: PaymentMethod; description?: string | null; receipt_photo?: string | null };
export type ExpenseReport = Omit<ExpenseReportInput, "incurred_by"> & {
    incurred_by: string | null;
    history: { id: number; actor_name: string; actor_user_id: number; edited_at: string; changes: Record<string, [string | null, string | null]>; receipt_action: string | null }[];
    has_receipt: boolean;
    receipt_error: string | null;
    id: number;
    submitted_by_user_id: number;
    status: ExpenseStatus;
    submitted_by: string | null;
    submitted_at: string;
    approved_by: string | null;
    approved_at: string | null;
    rejected_by: string | null;
    rejected_at: string | null;
    rejection_reason: string | null;
    reimbursed_by: string | null;
    reimbursed_at: string | null;
};

interface ExpenseReportPage {
    reports: ExpenseReport[];
    has_more: boolean;
}

export interface AccountingSummary {
    inflow: Record<PaymentMethod | "total", string>;
    outflow: Record<PaymentMethod | "total" | "expenses", string>;
    net: string;
    net_by_method: Record<PaymentMethod | "total", string>;
}

export interface AccountingScope {
    restaurantId?: number;
    from?: string;
    before?: string;
}

export type PromoCode = { code: string; restaurant_id?: number; description?: string } & (
    | { discount: string; minimum_bill?: string }
    | { type: "percentage"; percentage: string; minimum_bill: string; maximum_discount: string }
);

export type PromoCodeSuggestion = {
    code: string;
    description?: string;
    minimum_bill: string;
    eligible: boolean;
    ineligibility_reason?: string;
} & ({ discount: string } | { percentage: string; maximum_discount: string });

interface Payment extends PaymentInput {
    order_id: number;
}

interface CheckoutInput {
    order_total: string;
    amount_due: string;
}

interface FinalizedBill {
    order_id: number;
    total: string;
    promo_code: string | null;
    discount: string;
    packaging_charge: string;
    delivery_charge: string;
    amount_due: string;
    settled: boolean;
}

export interface OrderBilling extends FinalizedBill, CheckoutAttribution {
    promo_ineligibility_reason?: string;
    abandoned_at: string | null;
    abandoned_by?: string;
    status: OrderStatus;
    payment: Payment | null;
    payments: PaymentInput[];
    upi_reference_request?: UpiReferenceRequest | null;
}

export interface BillCharges {
    packaging_charge: string;
    delivery_charge: string;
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

const TOKEN_KEY = "rms.token";

export const session = {
    getToken: () => localStorage.getItem(TOKEN_KEY),
    setToken: (token: string) => localStorage.setItem(TOKEN_KEY, token),
    clear: () => localStorage.removeItem(TOKEN_KEY),
    onExpired: () => {},
};

const cleanMessage = (msg: string) => msg.replace(/^Value error, /, "");

async function request<T>(path: string, init?: RequestInit, responseType: "json" | "blob" = "json"): Promise<T> {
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

    const body = response.ok && responseType === "blob" ? await response.blob() : await response.json().catch(() => null);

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
        if (response.status === 502 && path.startsWith("/expense-reports") && typeof detail === "string") {
            throw new ApiError(response.status, detail);
        }
        if (response.status >= 500) {
            throw new ApiError(response.status, `The API returned an error (${response.status}). Is the backend running on port 8000?`);
        }
        throw new ApiError(response.status, typeof detail === "string" ? detail : `Request failed (${response.status})`);
    }

    return body as T;
}

async function addOrderItems(orderId: number, items: OrderLineInput[], onSaved: (count: number) => void) {
    await request<OrderLine[]>(`/orders/${orderId}/items/batch`, { method: "POST", body: JSON.stringify({ items }) });
    onSaved(items.length);
}

const accountingScopeParams = ({ restaurantId, from, before }: AccountingScope) => {
    const params = new URLSearchParams();
    if (restaurantId !== undefined) params.set("restaurant_id", String(restaurantId));
    if (from) params.set("date_from", from);
    if (before) params.set("date_before", before);
    return params;
};

const attendanceReportParams = (filters: AttendanceReportFilters) => {
    const params = new URLSearchParams();
    if (filters.period) params.set("period", filters.period);
    if (filters.day) params.set("day", filters.day);
    if (filters.memberId !== undefined) params.set("member_id", String(filters.memberId));
    return params;
};

export const api = {
    getSalesReport: ({ restaurant_id, ...filters }: SalesFilters) => {
        const query = new URLSearchParams(filters);
        if (restaurant_id) query.set("restaurant_id", restaurant_id);
        return request<SalesReport>(`/sales-analytics?${query}`);
    },

    imageUploadSignature: () => request<{ upload_url: string; api_key: string; signature: string; params: Record<string, string> }>("/images/upload-signature", { method: "POST" }),
    login: (username: string, password: string) => request<LoginResult>("/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
    getMe: () => request<User>("/auth/me"),
    listUsers: () => request<User[]>("/users"),
    createUser: (input: UserInput) => request<User>("/users", { method: "POST", body: JSON.stringify(input) }),
    updateUser: (id: number, changes: UserUpdate) => request<User>(`/users/${id}`, { method: "PATCH", body: JSON.stringify(changes) }),
    listAttendanceRoster: () => request<AttendanceRosterMember[]>("/attendance/roster"),
    addAttendanceMember: (input: Pick<AttendanceRosterMember, "name" | "restaurant_id"> & { normal_work_minutes?: number }) =>
        request<AttendanceRosterMember>("/attendance/roster", { method: "POST", body: JSON.stringify(input) }),
    updateAttendanceMember: (id: number, changes: { name?: string; deactivate?: boolean; normal_work_minutes?: number; effective_from?: string }) =>
        request<AttendanceRosterMember>(`/attendance/roster/${id}`, { method: "PATCH", body: JSON.stringify(changes) }),
    getAttendanceDay: (restaurantId?: number | null, day?: string) =>
        request<AttendanceDay>(`${restaurantId == null ? "/attendance" : `/restaurants/${restaurantId}/attendance`}${day ? `?day=${encodeURIComponent(day)}` : ""}`),
    getAttendanceReport: (restaurantId?: number | null, filters: AttendanceReportFilters = {}) =>
        request<AttendanceReport>(`${restaurantId == null ? "/attendance/report" : `/restaurants/${restaurantId}/attendance/report`}?${attendanceReportParams(filters)}`),
    getAttendanceReportPdf: (restaurantId?: number | null, filters: AttendanceReportFilters = {}) =>
        request<Blob>(`${restaurantId == null ? "/attendance/report.pdf" : `/restaurants/${restaurantId}/attendance/report.pdf`}?${attendanceReportParams(filters)}`, undefined, "blob"),
    addAttendancePunch: (restaurantId: number, memberId: number, entry: { day: string; kind: AttendancePunchKind; local_time?: string }) =>
        request<AttendancePunch>(`/restaurants/${restaurantId}/attendance/${memberId}/punches`, { method: "POST", body: JSON.stringify(entry) }),
    correctAttendancePunch: (restaurantId: number, memberId: number, punchId: number, entry: { local_time: string; reason: string }) =>
        request<AttendancePunch>(`/restaurants/${restaurantId}/attendance/${memberId}/punches/${punchId}`, { method: "PATCH", body: JSON.stringify(entry) }),

    listRestaurants: (includeArchived = false) => request<Restaurant[]>(`/restaurants${includeArchived ? "?include_archived=true" : ""}`),
    getRestaurant: (id: number, includeArchived = false) => request<Restaurant>(`/restaurants/${id}${includeArchived ? "?include_archived=true" : ""}`),
    createRestaurant: (input: RestaurantInput) => request<Restaurant>("/restaurants", { method: "POST", body: JSON.stringify(input) }),
    updateRestaurant: (id: number, input: RestaurantInput & { remove_tables?: number[] }) =>
        request<Restaurant>(`/restaurants/${id}`, { method: "PUT", body: JSON.stringify(input) }),
    deleteRestaurant: (id: number) => request<void>(`/restaurants/${id}`, { method: "DELETE" }),
    getTableLayout: (restaurantId: number, includeArchived = false) =>
        request<TableLayout>(`/restaurants/${restaurantId}/tables${includeArchived ? "?include_archived=true" : ""}`),
    renameTable: (restaurantId: number, tableNumber: number, name: string | null) =>
        request<void>(`/restaurants/${restaurantId}/tables/${tableNumber}`, { method: "PATCH", body: JSON.stringify({ name }) }),
    deleteTable: (restaurantId: number, tableNumber: number) =>
        request<void>(`/restaurants/${restaurantId}/tables/${tableNumber}`, { method: "DELETE" }),

    listMenus: () => request<Menu[]>("/menus"),
    createMenu: (input: MenuInput) => request<Menu>("/menus", { method: "POST", body: JSON.stringify(input) }),
    renameMenu: (menuId: number, name: string) => request<Menu>(`/menus/${menuId}`, { method: "PATCH", body: JSON.stringify({ name }) }),
    deleteMenu: (menuId: number) => request<void>(`/menus/${menuId}`, { method: "DELETE" }),
    listRestaurantMenus: (restaurantId: number) => request<Menu[]>(`/restaurants/${restaurantId}/menus`),
    /** Every item sold at the restaurant, from all its menus, as the restaurant sells it. Admins can include discontinued items. */
    listRestaurantMenuItems: (restaurantId: number, includeDiscontinued = false) =>
        request<RestaurantMenuItem[]>(`/restaurants/${restaurantId}/menu-items${includeDiscontinued ? "?include_discontinued=true" : ""}`),
    /** Change an item at one restaurant only. Values equal to the menu's follow the menu again. */
    setRestaurantItem: (restaurantId: number, itemId: number, values: RestaurantItemInput) =>
        request<RestaurantMenuItem>(`/restaurants/${restaurantId}/menu-items/${itemId}`, { method: "PUT", body: JSON.stringify(values) }),
    /** Mark an item available, out of stock or (admins only) discontinued at one restaurant. */
    setRestaurantItemStatus: (restaurantId: number, itemId: number, status: RestaurantItemStatus) =>
        request<RestaurantMenuItem>(`/restaurants/${restaurantId}/menu-items/${itemId}/status`, { method: "PUT", body: JSON.stringify({ status }) }),
    assignMenu: (restaurantId: number, menuId: number) => request<void>(`/restaurants/${restaurantId}/menus/${menuId}`, { method: "POST" }),
    unassignMenu: (restaurantId: number, menuId: number) => request<void>(`/restaurants/${restaurantId}/menus/${menuId}`, { method: "DELETE" }),

    getMenu: (menuId: number, includeDiscontinued = false) =>
        request<MenuWithItems>(`/menus/${menuId}${includeDiscontinued ? "?include_discontinued=true" : ""}`),
    /** Add an item to a menu; with `onlyAt`, the menu's other restaurants get it as discontinued. */
    /** `onlyAt` sells it only there (empty: the default menu only); `restaurantPrices` sets restaurants' own prices. */
    addMenuItem: (menuId: number, item: MenuItemInput, onlyAt?: number[], restaurantPrices?: RestaurantPrices) =>
        request<MenuItem>(`/menus/${menuId}/items`, {
            method: "POST",
            body: JSON.stringify({ ...item, ...(onlyAt && { only_at: onlyAt }), ...(restaurantPrices && { restaurant_prices: restaurantPrices }) }),
        }),
    /** Give each restaurant the same version of an item, all or nothing. */
    setItemAtRestaurants: (itemId: number, restaurantIds: number[], values: RestaurantItemInput) =>
        request<RestaurantMenuItem[]>(`/menu-items/${itemId}/restaurants`, {
            method: "PUT",
            body: JSON.stringify({ ...values, restaurant_ids: restaurantIds }),
        }),
    /** Set an item's state at several restaurants, all or nothing. Admin only. */
    /** `inDefault` also puts the item on or off the default menu. */
    setItemStatusAtRestaurants: (itemId: number, restaurantIds: number[], status: RestaurantItemStatus, inDefault?: boolean) =>
        request<RestaurantMenuItem[]>(`/menu-items/${itemId}/restaurants/status`, {
            method: "PUT",
            body: JSON.stringify({ status, restaurant_ids: restaurantIds, ...(inDefault !== undefined && { in_default: inDefault }) }),
        }),
    /** Without `only`, rows reach the default menu and every restaurant on it. */
    saveMenuItems: (menuId: number, items: MenuItemBatchEntry[], only?: { restaurant_ids: number[]; update_default: boolean }) =>
        request<MenuItemBatchResult>(`/menus/${menuId}/items/batch`, { method: "POST", body: JSON.stringify({ items, ...only }) }),
    updateMenuItem: (itemId: number, changes: MenuItemUpdate) => request<MenuItem>(`/menu-items/${itemId}`, { method: "PATCH", body: JSON.stringify(changes) }),

    listCurrentTableOrders: (restaurantId: number) => request<TableOrderSummary[]>(`/restaurants/${restaurantId}/tables/orders/current`),
    getCurrentTableOrder: async (restaurantId: number, tableNumber: number) => {
        try {
            return await request<TableOrder>(`/restaurants/${restaurantId}/tables/${tableNumber}/orders/current`);
        } catch (error) {
            if (error instanceof ApiError && error.status === 404 && error.message === "Order not found") return null;
            throw error;
        }
    },
    getOrder: (orderId: number) => request<Order>(`/orders/${orderId}`),
    createTakeawayOrder: (restaurantId: number, input: { items: OrderLineInput[] } & Partial<OrderCustomer>) =>
        request<TakeawayOrder>(`/restaurants/${restaurantId}/orders`, { method: "POST", body: JSON.stringify(input) }),
    getOrderByInvoice: (restaurantId: number, invoiceNumber: number) =>
        request<Order>(`/restaurants/${restaurantId}/orders/${invoiceNumber}`),
    listOrders: (restaurantId: number | undefined, orderType: OrderType | undefined, orderStatus: OrderStatusFilter | undefined, page: number) => {
        const params = new URLSearchParams({ page: String(page) });
        if (orderType) params.set("order_type", orderType);
        if (orderStatus) params.set("order_status", orderStatus);
        const path = restaurantId === undefined ? "/orders" : `/restaurants/${restaurantId}/orders`;
        return request<OrderPage>(`${path}?${params}`);
    },
    listAccounting: (
        restaurantId: number | undefined, method: PaymentMethod | undefined, page: number,
        checkout?: { from?: string; before?: string },
    ) => {
        const params = new URLSearchParams({ page: String(page) });
        if (restaurantId !== undefined) params.set("restaurant_id", String(restaurantId));
        if (method) params.set("method", method);
        if (checkout?.from) params.set("checked_out_from", checkout.from);
        if (checkout?.before) params.set("checked_out_before", checkout.before);
        return request<AccountingPage>(`/accounting?${params}`);
    },
    getAccountingSummary: (scope: AccountingScope, method?: PaymentMethod) => {
        const params = accountingScopeParams(scope);
        if (method) params.set("method", method);
        return request<AccountingSummary>(`/accounting/summary?${params}`);
    },
    listExpenseReports: (scope: AccountingScope, page: number, filters: { status?: ExpenseStatus; search?: string; amountFrom?: string; amountTo?: string; submittedByUserId?: number } = {}) => {
        const params = accountingScopeParams(scope);
        params.set("page", String(page));
        if (filters.status) params.set("status", filters.status);
        if (filters.search) params.set("search", filters.search);
        if (filters.amountFrom) params.set("amount_from", filters.amountFrom);
        if (filters.amountTo) params.set("amount_to", filters.amountTo);
        if (filters.submittedByUserId) params.set("submitted_by_user_id", String(filters.submittedByUserId));
        return request<ExpenseReportPage>(`/expense-reports?${params}`);
    },
    submitExpenseReport: (expense: ExpenseReportInput) =>
        request<ExpenseReport>("/expense-reports", { method: "POST", body: JSON.stringify(expense) }),
    getExpenseReceipt: (id: number) => request<{ url: string; expires_in: number }>(`/expense-reports/${id}/receipt`),
    uploadExpenseReceipt: (id: number, receipt_photo: string) =>
        request<ExpenseReport>(`/expense-reports/${id}/receipt`, { method: "PUT", body: JSON.stringify({ receipt_photo }) }),
    removeExpenseReceipt: (id: number) => request<void>(`/expense-reports/${id}/receipt`, { method: "DELETE" }),
    resubmitExpenseReport: (id: number, expense: ExpenseReportInput) =>
        request<ExpenseReport>(`/expense-reports/${id}`, { method: "PUT", body: JSON.stringify(expense) }),
    changeExpenseStatus: (reportId: number, status: Exclude<ExpenseStatus, "in_review">, rejectionReason?: string) =>
        request<ExpenseReport>(`/expense-reports/${reportId}/status`, {
            method: "PATCH", body: JSON.stringify({ status, rejection_reason: rejectionReason }),
        }),
    updateUpiReference: (orderId: number, reference: string | null) =>
        request<{ upi_reference: string | null }>(`/orders/${orderId}/payments/upi-reference`, {
            method: "PATCH", body: JSON.stringify({ upi_reference: reference }),
        }),
    submitUpiReference: (orderId: number, reference: string) =>
        request<UpiReferenceRequest>(`/orders/${orderId}/payments/upi-reference-requests`, {
            method: "POST", body: JSON.stringify({ upi_reference: reference }),
        }),
    reviewUpiReference: (orderId: number, requestId: number, status: "approved" | "rejected") =>
        request<UpiReferenceRequest>(`/orders/${orderId}/payments/upi-reference-requests/${requestId}`, {
            method: "PATCH", body: JSON.stringify({ status }),
        }),
    getOrderBilling: (orderId: number) => request<OrderBilling>(`/orders/${orderId}/billing`),
    getOrderItemNames: (orderId: number) => request<Record<number, string>>(`/orders/${orderId}/menu-item-names`),
    addOrderItems,
    async submitTableDraft(
        restaurantId: number, tableNumber: number, orderId: number | null, items: OrderLineInput[], onSaved: (count: number) => void,
    ) {
        if (orderId === null) {
            await request<TableOrder>(`/restaurants/${restaurantId}/tables/${tableNumber}/orders`, {
                method: "POST",
                body: JSON.stringify({ items }),
            });
            onSaved(items.length);
            return;
        }
        await addOrderItems(orderId, items, onSaved);
    },
    updateOrderCustomer: (orderId: number, details: OrderCustomer) => request<void>(`/orders/${orderId}`, { method: "PATCH", body: JSON.stringify(details) }),
    updateOrderQuantity: (orderId: number, lineId: number, quantity: number) =>
        request<OrderLine>(`/orders/${orderId}/items/${lineId}`, { method: "PATCH", body: JSON.stringify({ quantity }) }),
    removeOrderItem: (orderId: number, lineId: number, comment: string | null) =>
        request<void>(`/orders/${orderId}/items/${lineId}/remove`, { method: "POST", body: JSON.stringify({ comment }) }),
    createPromoCode: (promo: PromoCode) => request<PromoCode>("/promo-codes", { method: "POST", body: JSON.stringify(promo) }),
    listOrderPromoSuggestions: (orderId: number) => request<PromoCodeSuggestion[]>(`/orders/${orderId}/promo-codes`),
    setOrderPromo: (orderId: number, code: string | null) =>
        request<unknown>(`/orders/${orderId}/promo-code`, { method: "PUT", body: JSON.stringify({ code }) }),
    transferTableOrder: (orderId: number, table_number: number) =>
        request<void>(`/orders/${orderId}/table`, { method: "PATCH", body: JSON.stringify({ table_number }) }),
    abandonOrder: (orderId: number, reason: string) => request<void>(`/orders/${orderId}/abandon`, { method: "POST", body: JSON.stringify({ reason }) }),
    checkoutOrder: (orderId: number, checkout: CheckoutInput) =>
        request<FinalizedBill>(`/orders/${orderId}/checkout`, { method: "POST", body: JSON.stringify(checkout) }),
    setOrderCharges: (orderId: number, charges: BillCharges) =>
        request<BillCharges & { total: string; discount: string; amount_due: string }>(`/orders/${orderId}/charges`, {
            method: "PUT", body: JSON.stringify(charges),
        }),
    recordOrderPayment: (orderId: number, payment: PaymentInput) =>
        request<Payment>(`/orders/${orderId}/payment`, { method: "POST", body: JSON.stringify(payment) }),
    recordOrderSplitPayment: (orderId: number, payments: PaymentInput[]) =>
        request<PaymentInput[]>(`/orders/${orderId}/payments`, { method: "POST", body: JSON.stringify({ payments }) }),
};
