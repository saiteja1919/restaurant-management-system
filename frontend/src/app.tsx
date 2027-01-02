import { Navigate, Outlet, Route, Routes } from "react-router";
import { Button } from "@/components/base/buttons/button";
import { ErrorBanner } from "@/components/feedback/error-banner";
import { AppShell } from "@/components/layout/app-shell";
import { Attendance } from "@/pages/attendance";
import { Dashboard } from "@/pages/dashboard";
import { ExpenseReportsPage } from "@/pages/expense-reports";
import { Login } from "@/pages/login";
import { MenuDetail } from "@/pages/menu-detail";
import { Menus } from "@/pages/menus";
import { MyExpenseReports } from "@/pages/my-expense-reports";
import { MyRestaurants } from "@/pages/my-restaurants";
import { Orders } from "@/pages/orders";
import { RestaurantDetail } from "@/pages/restaurant-detail";
import { Restaurants } from "@/pages/restaurants";
import { SalesAnalytics } from "@/pages/sales-analytics";
import { Staff } from "@/pages/staff";
import { TableBilling, TakeawayBilling } from "@/pages/table-billing";
import { Tables } from "@/pages/tables";
import { useAuth } from "@/providers/auth-provider";

const Shell = () => (
    <AppShell>
        <Outlet />
    </AppShell>
);

/** Signed-out visitors get the sign-in page at any address. The API enforces the same roles. */
export const App = () => {
    const { user, isChecking, error, retry, signOut } = useAuth();

    if (isChecking) return <div className="min-h-dvh bg-secondary_subtle" aria-busy="true" />;
    if (error) {
        return (
            <div className="mx-auto flex min-h-dvh max-w-lg flex-col justify-center gap-4 p-4">
                <ErrorBanner error={error} onRetry={retry} />
                <Button color="link-gray" size="sm" onClick={signOut}>
                    Sign out
                </Button>
            </div>
        );
    }
    if (!user) return <Login />;

    return (
        // A new key per user drops the previous user's data from memory.
        <Routes key={user.id}>
            <Route element={<Shell />}>
                <Route path="/attendance" element={<Attendance />} />
                <Route path="/orders" element={<Orders />} />
                <Route path="/restaurants/:restaurantId/tables" element={<Tables />} />
                <Route path="/restaurants/:restaurantId/tables/:table" element={<TableBilling />} />
                <Route path="/restaurants/:restaurantId/takeaway" element={<TakeawayBilling />} />
                <Route path="/restaurants/:restaurantId/takeaway/:orderId" element={<TakeawayBilling />} />
                {user.role === "admin" ? (
                    <>
                        <Route path="/" element={<Dashboard />} />
                        <Route path="/sales-analytics" element={<SalesAnalytics />} />
                        <Route path="/restaurants" element={<Restaurants />} />
                        <Route path="/restaurants/:restaurantId" element={<RestaurantDetail />} />
                        <Route path="/menus" element={<Menus />} />
                        <Route path="/menus/:menuId" element={<MenuDetail />} />
                        <Route path="/staff" element={<Staff />} />
                        <Route path="/expense-reports" element={<ExpenseReportsPage />} />
                    </>
                ) : (
                    <>
                        <Route path="/" element={<MyRestaurants />} />
                        <Route path="/expenses" element={<MyExpenseReports />} />
                    </>
                )}
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
    );
};
