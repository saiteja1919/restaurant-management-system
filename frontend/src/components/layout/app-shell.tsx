import type { PropsWithChildren } from "react";
import { BookOpen01, Building02, HomeLine, Moon01, Sun } from "@untitledui/icons";
import { useLocation } from "react-router";
import { NavItemBase } from "@/components/application/app-navigation/base-components/nav-item";
import { NavList } from "@/components/application/app-navigation/base-components/nav-list";
import type { NavItemType } from "@/components/application/app-navigation/config";
import { ButtonUtility } from "@/components/base/buttons/button-utility";
import { useTheme } from "@/providers/theme-provider";
import { cx } from "@/utils/cx";
import { BrandMark } from "./brand-mark";

const NAV_ITEMS: NavItemType[] = [
    { label: "Dashboard", href: "/", icon: HomeLine },
    { label: "Restaurants", href: "/restaurants", icon: Building02 },
    { label: "Menus", href: "/menus", icon: BookOpen01 },
];

const SIDEBAR_WIDTH = 272;

/** The nav item whose section contains the current path (e.g. /restaurants/3 → /restaurants). */
const useActiveHref = () => {
    const { pathname } = useLocation();
    const match = NAV_ITEMS.filter((item) => item.href && (item.href === "/" ? pathname === "/" : pathname.startsWith(item.href)));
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
    const activeHref = useActiveHref();

    return (
        <div className="min-h-dvh bg-secondary_subtle lg:flex">
            {/* Desktop sidebar */}
            <aside
                style={{ width: SIDEBAR_WIDTH }}
                className="fixed inset-y-0 left-0 hidden flex-col border-r border-secondary bg-primary pt-6 lg:flex"
            >
                <BrandMark className="px-5" />
                <NavList activeUrl={activeHref} items={NAV_ITEMS} className="pt-6" />

                <div className="mt-auto flex items-center justify-between border-t border-secondary px-5 py-4">
                    <div className="flex flex-col">
                        <span className="text-sm font-semibold text-secondary">Owner workspace</span>
                        <span className="text-xs text-tertiary">Local API · port 8000</span>
                    </div>
                    <ThemeToggle />
                </div>
            </aside>
            <div style={{ paddingLeft: SIDEBAR_WIDTH }} className="hidden shrink-0 lg:block" />

            {/* Mobile header */}
            <header className="sticky top-0 z-40 border-b border-secondary bg-primary lg:hidden">
                <div className="flex h-14 items-center justify-between px-4">
                    <BrandMark />
                    <ThemeToggle />
                </div>
                <nav className="flex gap-1 overflow-x-auto px-3 pb-2">
                    {NAV_ITEMS.map((item) => (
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
