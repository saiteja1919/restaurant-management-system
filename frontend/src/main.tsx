import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "@/app";
import { branding } from "@/lib/branding";
import { AuthProvider } from "@/providers/auth-provider";
import { RouteProvider } from "@/providers/router-provider";
import { ThemeProvider } from "@/providers/theme-provider";
import "@/styles/globals.css";

document.title = `${branding.name} — ${branding.description}`;

createRoot(document.getElementById("root")!).render(
    <StrictMode>
        <ThemeProvider storageKey="theme">
            <BrowserRouter>
                <RouteProvider>
                    <AuthProvider>
                        <App />
                    </AuthProvider>
                </RouteProvider>
            </BrowserRouter>
        </ThemeProvider>
    </StrictMode>,
);
