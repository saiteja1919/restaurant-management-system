import type { PropsWithChildren } from "react";
import { BarChart03, BookOpen01, Building02, Clock, HomeLine, LogOut01, Moon01, Receipt, Sun, Users01, Wallet02 } from "@untitledui/icons";
import { useLocation } from "react-router";
import { NavItemBase } from "@/components/application/app-navigation/base-components/nav-item";
import { NavList } from "@/components/application/app-navigation/base-components/nav-list";
import type { NavItemType } from "@/components/application/app-navigation/config";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { useAuth } from "@/providers/auth-provider";
import { useTheme } from "@/providers/theme-provider";
import { cx } from "@/utils/cx";
import { BrandMark } from "./brand-mark";

const ADMIN_NAV: NavItemType[] = [
    { label: "Dashboard", href: "/", icon: HomeLine },
    { label: "Sales Analytics", href: "/sales-analytics", icon: BarChart03 },
    { label: "Accounting", href: "/orders", icon: Receipt },
    { label: "Expense reports", href: "/expense-reports", icon: Wallet02 },
    { label: "Restaurants", href: "/restaurants", icon: Building02 },
    { label: "Menus", href: "/menus", icon: BookOpen01 },
    { label: "Staff", href: "/staff", icon: Users01 },
    { label: "Attendance", href: "/attendance", icon: Clock },
];

const CAPTAIN_NAV: NavItemType[] = [
    { label: "My restaurants", href: "/", icon: Building02 },
    { label: "Orders", href: "/orders", icon: Receipt },
    { label: "My expenses", href: "/expenses", icon: Wallet02 },
    { label: "Attendance", href: "/attendance", icon: Clock },
];

const SIDEBAR_WIDTH = 272;

/** The nav item whose section contains the current path (e.g. /restaurants/3 → /restaurants). */
const useActiveHref = (items: NavItemType[]) => {
    const { pathname } = useLocation();
    const match = items.filter((item) => item.href && (item.href === "/" ? pathname === "/" : pathname.startsWith(item.href)));
    return match.at(-1)?.href ?? "/";
};

const ThemeToggle = () => {
    const { theme, setTheme } = useTheme();
    const isDark = theme === "dark" || (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);

    return (
        <ButtonUtility
            size="sm"
            color="tertiary"
            icon={isDark ? Sun : Moon01}
            tooltip={isDark ? "Light mode" : "Dark mode"}
            onClick={() => setTheme(isDark ? "light" : "dark")}
        />
    );
};

export const AppShell = ({ children }: PropsWithChildren) => {
    const { user, signOut } = useAuth();
    const navItems = user?.role === "admin" ? ADMIN_NAV : CAPTAIN_NAV;
    const activeHref = useActiveHref(navItems);
    const signOutButton = <ButtonUtility size="sm" color="tertiary" icon={LogOut01} tooltip="Sign out" onClick={signOut} />;

    return (
        <div className="min-h-dvh bg-secondary_subtle lg:flex">
            {/* Desktop sidebar */}
            <aside
                style={{ width: SIDEBAR_WIDTH }}
                className="fixed inset-y-0 left-0 hidden flex-col border-r border-secondary bg-primary pt-6 lg:flex"
            >
                <BrandMark className="px-5" />
                <NavList activeUrl={activeHref} items={navItems} className="pt-6" />

                <div className="mt-auto flex items-center justify-between border-t border-secondary px-5 py-4">
                    <div className="flex min-w-0 flex-col">
                        <span className="truncate text-sm font-semibold text-secondary">{user?.name}</span>
                        <span className="text-xs text-tertiary">{user?.role === "admin" ? "Admin" : "Captain"}</span>
                    </div>
                    <div className="flex shrink-0">
                        <ThemeToggle />
                        {signOutButton}
                    </div>
                </div>
            </aside>
            <div style={{ paddingLeft: SIDEBAR_WIDTH }} className="hidden shrink-0 lg:block" />

            {/* Mobile header */}
            <header className="sticky top-0 z-40 border-b border-secondary bg-primary lg:hidden">
                <div className="flex h-14 items-center justify-between px-4">
                    <BrandMark />
                    <div className="flex">
                        <ThemeToggle />
                        {signOutButton}
                    </div>
                </div>
                <nav className="flex gap-1 overflow-x-auto px-3 pb-2">
                    {navItems.map((item) => (
                        <div key={item.href} className={cx("shrink-0")}>
                            <NavItemBase type="link" href={item.href} icon={item.icon} current={item.href === activeHref}>
                                {item.label}
                            </NavItemBase>
                        </div>
                    ))}
                </nav>
            </header>

            <main className="min-w-0 flex-1">
                <div className="mx-auto w-full max-w-6xl px-4 py-8 md:px-8 lg:py-10">{children}</div>
            </main>
        </div>
    );
};
