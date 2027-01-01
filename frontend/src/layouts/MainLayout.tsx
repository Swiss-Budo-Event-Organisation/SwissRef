import { useQueryClient } from "@tanstack/react-query";
import { Suspense, useLayoutEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Outlet, ScrollRestoration, useMatches } from "react-router-dom";
import { ToastContainer } from "react-toastify";
import { ThemeLiteral, UserType } from "../lib/types";
import { UserContext } from "./UserContext";
import { usePageTitle } from "./usePageTitle";
import { getUser } from "../lib/auth";
import { Header } from "../components/Header";
import { Footer } from "../components/Footer";
import LoadingIndicator from "../components/LoadingIndicator";
import { useSendFeedback } from "../features/Feedback/hooks/useSendFeedback";

/** The theme kept in this browser, or the system's; it is kept from now on. */
function initialTheme(): ThemeLiteral {
    const prefersDarkMode = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const stored = localStorage.getItem("theme");
    const theme: ThemeLiteral = stored === "light" || stored === "dark" ? stored : prefersDarkMode ? "dark" : "light";
    if (stored !== theme) localStorage.setItem("theme", theme);
    return theme;
}

function MainLayout() {
    const { t } = useTranslation();
    const id = getUser();
    const [user, setUserState] = useState<UserType>({ id, isAuthenticated: id !== undefined });
    const queryClient = useQueryClient();
    useSendFeedback(user.id);
    const [theme, setThemeState] = useState<ThemeLiteral>(initialTheme);
    // Before the browser paints, so the page never shows in the other theme.
    useLayoutEffect(() => {
        document.documentElement.setAttribute("data-bs-theme", theme);
    }, [theme]);
    const main = useRef<HTMLElement>(null);
    usePageTitle(main);
    // A new boundary for each route, so a page still loading shows the indicator at once.
    const matches = useMatches();
    const route = matches[matches.length - 1]?.id;
    /**
     * Notes who is logged in. When that changes, e.g. after the session expired
     * and someone else logs in, what was loaded for the one before is forgotten.
     */
    function setUser(next: UserType): void {
        if (next.id !== user.id) queryClient.clear();
        setUserState(next);
    }
    /** Shows the theme and remembers it in this browser. */
    function setTheme(next: ThemeLiteral): void {
        localStorage.setItem("theme", next);
        setThemeState(next);
    }
    return (
        <UserContext.Provider value={{ user, setUser, theme, setTheme }}>
            <a
                href="#main"
                className="skip-link visually-hidden-focusable position-fixed top-0 start-0 m-2 px-3 py-2 bg-body border rounded shadow"
            >
                {t("skipToMain")}
            </a>
            {/* Focused by the skip link below, so the next Tab reaches the menu; not a tab stop. */}
            <header id="site-nav" tabIndex={-1}>
                <Header />
            </header>
            {/* Focused after moving to another page, so it is announced; not a tab stop. */}
            <main id="main" ref={main} tabIndex={-1} className="container">
                <Suspense key={route} fallback={<LoadingIndicator />}>
                    <Outlet />
                </Suspense>
                {/* For keyboard users who have tabbed through the page: back to the menu at the top. */}
                <a
                    href="#site-nav"
                    className="skip-link visually-hidden-focusable position-fixed bottom-0 start-0 m-2 px-3 py-2 bg-body border rounded shadow"
                >
                    {t("skipToNavigation")}
                </a>
            </main>
            {/* Going back shows a page at the position it was left at. */}
            <ScrollRestoration />
            <ToastContainer autoClose={10000} />
            <Footer />
        </UserContext.Provider>
    );
}

export default MainLayout;
