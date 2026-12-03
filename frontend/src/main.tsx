import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { AppShell } from "@/components/layout/app-shell";
import { Dashboard } from "@/pages/dashboard";
import { MenuDetail } from "@/pages/menu-detail";
import { Menus } from "@/pages/menus";
import { NotFound } from "@/pages/not-found";
import { RestaurantDetail } from "@/pages/restaurant-detail";
import { Restaurants } from "@/pages/restaurants";
import { RouteProvider } from "@/providers/router-provider";
import { ThemeProvider } from "@/providers/theme-provider";
import "@/styles/globals.css";

createRoot(document.getElementById("root")!).render(
    <StrictMode>
        <ThemeProvider storageKey="theme">
            <BrowserRouter>
                <RouteProvider>
                    <Routes>
                        <Route path="/" element={<AppShell><Dashboard /></AppShell>} />
                        <Route path="/restaurants" element={<AppShell><Restaurants /></AppShell>} />
                        <Route path="/restaurants/:restaurantId" element={<AppShell><RestaurantDetail /></AppShell>} />
                        <Route path="/menus" element={<AppShell><Menus /></AppShell>} />
                        <Route path="/menus/:menuId" element={<AppShell><MenuDetail /></AppShell>} />
                        <Route path="*" element={<NotFound />} />
                    </Routes>
                </RouteProvider>
            </BrowserRouter>
        </ThemeProvider>
    </StrictMode>,
);
