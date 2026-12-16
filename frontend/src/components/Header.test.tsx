import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { Header } from "./Header";
import api, { getRequest } from "../lib/api";
import i18n, { LANGUAGE_KEY } from "../i18n";
import { UserContext } from "../layouts/UserContext";
import type { ThemeLiteral } from "../lib/types";
import { logInAs, renderWithProviders } from "../test/utils";

vi.mock("../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

/** The logged-in user's context, with a theme that can be changed as in MainLayout. */
function ThemeProvider({ children }: { children: React.ReactNode }) {
    const [theme, setTheme] = useState<ThemeLiteral>("light");
    return (
        <UserContext.Provider value={{ user: { id: 7, isAuthenticated: true }, setUser: () => {}, theme, setTheme }}>
            {children}
        </UserContext.Provider>
    );
}

function renderHeader(
    permissions: string[],
    pending: unknown[],
    path = "/",
    account?: object,
    isStaff = false,
    canViewExams = false,
    canListGrades = false,
) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/user/7/")
            return { id: 7, username: "john", first_name: "John", permissions, account, is_staff: isStaff };
        if (url === "/api/accounts/pending/") return pending;
        if (url === "/api/examinations/options/")
            return { can_view: canViewExams, can_add: false, examinable_licenses: [] };
        if (url === "/api/grades/options/") return { can_list: canListGrades };
        throw new Error(`Unexpected request ${url}`);
    });
    return renderWithProviders(
        <ThemeProvider>
            <Header />
        </ThemeProvider>,
        { path, route: "*" },
    );
}

describe("Header", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        logInAs(7);
    });

    /** Opens the users menu and returns it. */
    async function openUsersMenu(name: string | RegExp = "Users") {
        await userEvent.setup().click(await screen.findByRole("button", { name }));
        return within(document.getElementById("users-menu")!.nextElementSibling as HTMLElement);
    }

    it("groups the event pages in one menu, marking the page shown", async () => {
        renderHeader(["competition.add_event"], [], "/events/12");
        await userEvent.setup().click(await screen.findByRole("button", { name: "Events" }));
        const menu = within(document.getElementById("events-menu")!.nextElementSibling as HTMLElement);
        expect(menu.getByRole("link", { name: "Upcoming" })).toHaveAttribute("href", "/events");
        expect(menu.getByRole("link", { name: "Upcoming" })).toHaveAttribute("aria-current", "page");
        expect(menu.getByRole("link", { name: "Past" })).toHaveAttribute("href", "/events/past");
        expect(menu.getByRole("link", { name: "New" })).toHaveAttribute("href", "/events/new");
        expect(menu.getByRole("link", { name: "Past" })).not.toHaveAttribute("aria-current");
        expect(menu.queryByRole("link", { name: "Search" })).not.toBeInTheDocument();
    });

    it("offers the search before New to those who may delete events", async () => {
        renderHeader(["competition.add_event", "competition.delete_event"], [], "/events");
        await userEvent.setup().click(await screen.findByRole("button", { name: "Events" }));
        const menu = within(document.getElementById("events-menu")!.nextElementSibling as HTMLElement);
        const links = menu.getAllByRole("link").map((link) => link.textContent);
        expect(links).toEqual(["Upcoming", "Past", "Search", "New"]);
        expect(menu.getByRole("link", { name: "Search" })).toHaveAttribute("href", "/events/search");
    });

    it("marks only the most specific event page", async () => {
        renderHeader([], [], "/events/past");
        await userEvent.setup().click(await screen.findByRole("button", { name: "Events" }));
        const menu = within(document.getElementById("events-menu")!.nextElementSibling as HTMLElement);
        expect(menu.getByRole("link", { name: "Past" })).toHaveAttribute("aria-current", "page");
        expect(menu.getByRole("link", { name: "Upcoming" })).not.toHaveAttribute("aria-current");
        expect(menu.queryByRole("link", { name: "New" })).not.toBeInTheDocument();
    });

    it("marks the page shown in the account menu", async () => {
        renderHeader([], [], "/security");
        await userEvent.setup().click(await screen.findByRole("button", { name: "John" }));
        expect(screen.getByRole("link", { name: "Security" })).toHaveAttribute("aria-current", "page");
        expect(screen.getByRole("link", { name: "Profile" })).not.toHaveAttribute("aria-current");
    });

    it("has the grades and exams in the account menu", async () => {
        renderHeader([], [], "/history");
        await userEvent.setup().click(await screen.findByRole("button", { name: "John" }));
        const link = screen.getByRole("link", { name: "Grades and exams" });
        expect(link).toHaveAttribute("href", "/history");
        expect(link).toHaveAttribute("aria-current", "page");
    });

    it("combines the user list and the pending accounts in one menu", async () => {
        renderHeader(["accounts.view_account"], []);
        const menu = await openUsersMenu();
        expect(menu.getByRole("link", { name: "All users" })).toHaveAttribute("href", "/users");
        expect(menu.getByRole("link", { name: "Pending accounts" })).toHaveAttribute("href", "/users/pending");
        // The pages are no longer links of their own in the navigation bar.
        expect(screen.getAllByRole("link", { name: /Pending accounts/ })).toHaveLength(1);
    });

    it("shows how many accounts are awaiting approval", async () => {
        renderHeader(["accounts.view_account"], [{ id: 1 }, { id: 2 }]);
        // The count shows on the closed menu too.
        const menu = await openUsersMenu("Users 2 accounts waiting");
        const link = menu.getByRole("link", { name: "Pending accounts 2 waiting" });
        expect(link).toHaveAttribute("href", "/users/pending");
    });

    it("marks only the pending accounts as the current page", async () => {
        renderHeader(["accounts.view_account"], [], "/users/pending");
        const menu = await openUsersMenu();
        expect(menu.getByRole("link", { name: "Pending accounts" })).toHaveAttribute("aria-current", "page");
        expect(menu.getByRole("link", { name: "All users" })).not.toHaveAttribute("aria-current");
    });

    it("offers adding users to those with the permission", async () => {
        renderHeader(["auth.add_user"], []);
        const menu = await openUsersMenu();
        expect(menu.getByRole("link", { name: "Add user" })).toHaveAttribute("href", "/users/new");
        expect(menu.queryByRole("link", { name: /Pending accounts/ })).not.toBeInTheDocument();
    });

    it("hides adding users from those without the permission", async () => {
        renderHeader([], []);
        const menu = await openUsersMenu();
        expect(menu.queryByRole("link", { name: "Add user" })).not.toBeInTheDocument();
    });

    it("shows the pending accounts to those who may approve accounts", async () => {
        renderHeader(["accounts.approve_account"], []);
        const menu = await openUsersMenu();
        expect(menu.getByRole("link", { name: "Pending accounts" })).toBeInTheDocument();
    });

    it("shows the job pages in a system menu to staff members", async () => {
        renderHeader(["errorlog.manage_tasks", "errorlog.view_errorlog"], [], "/worker/history", undefined, true);
        await userEvent.setup().click(await screen.findByRole("button", { name: "System" }));
        const menu = within(document.getElementById("system-menu")!.nextElementSibling as HTMLElement);
        expect(menu.getByRole("link", { name: "Scheduled jobs" })).toHaveAttribute("href", "/worker/schedules");
        expect(menu.getByRole("link", { name: "Job history" })).toHaveAttribute("href", "/worker/history");
        expect(menu.getByRole("link", { name: "Job history" })).toHaveAttribute("aria-current", "page");
        expect(menu.getByRole("link", { name: "Scheduled jobs" })).not.toHaveAttribute("aria-current");
    });

    it("shows the exams in an admin menu to those who may see them", async () => {
        renderHeader([], [], "/exams/3", undefined, false, true);
        await userEvent.setup().click(await screen.findByRole("button", { name: "Admin" }));
        const menu = within(document.getElementById("admin-menu")!.nextElementSibling as HTMLElement);
        expect(menu.getByRole("link", { name: "Exams" })).toHaveAttribute("href", "/exams");
        expect(menu.getByRole("link", { name: "Exams" })).toHaveAttribute("aria-current", "page");
    });

    it("lists the grades in the admin menu for those who may list them, but not the exams", async () => {
        renderHeader([], [], "/", undefined, false, false, true);
        await userEvent.setup().click(await screen.findByRole("button", { name: "Admin" }));
        const menu = within(document.getElementById("admin-menu")!.nextElementSibling as HTMLElement);
        expect(menu.getByRole("link", { name: "Grades" })).toHaveAttribute("href", "/grades");
        expect(menu.queryByRole("link", { name: "Exams" })).not.toBeInTheDocument();
    });

    it("hides the admin menu from those who may neither list grades nor see exams", async () => {
        renderHeader([], []);
        await screen.findByRole("button", { name: "Users" });
        await waitFor(() => expect(getRequest as Mock).toHaveBeenCalledWith("/api/grades/options/", expect.anything()));
        expect(screen.queryByRole("button", { name: "Admin" })).not.toBeInTheDocument();
    });

    it("hides the system menu from others", async () => {
        renderHeader([], [], "/");
        await screen.findByRole("button", { name: "Users" });
        expect(screen.queryByRole("button", { name: "System" })).not.toBeInTheDocument();
    });

    it("hides the pending accounts from users without the permission", async () => {
        renderHeader([], []);
        expect(await screen.findByRole("button", { name: "John" })).toBeInTheDocument();
        const menu = await openUsersMenu();
        expect(menu.getByRole("link", { name: "All users" })).toBeInTheDocument();
        expect(menu.queryByRole("link", { name: /Pending accounts/ })).not.toBeInTheDocument();
        expect(getRequest).not.toHaveBeenCalledWith("/api/accounts/pending/", expect.anything());
    });

    describe("language", () => {
        const account = { onboarded: true, email_confirmed: true, approval_notifications: "never", theme: "light" };

        it("shows the language saved on the profile", async () => {
            renderHeader([], [], "/", { ...account, language: "fr" });
            expect(await screen.findByRole("button", { name: "Langue : Français" })).toBeInTheDocument();
            expect(localStorage.getItem(LANGUAGE_KEY)).toBe("fr");
            expect(api.patch).not.toHaveBeenCalled();
        });

        it("names the app SwissRef in every language", async () => {
            for (const language of ["en", "de", "fr"]) {
                await i18n.changeLanguage(language);
                const { unmount } = renderHeader([], [], "/", { ...account, language });
                expect(screen.getByRole("link", { name: "SwissRef" })).toHaveAttribute("href", "/");
                unmount();
            }
        });

        it("shows the logo mark next to the name, hidden from screen readers", () => {
            renderHeader([], [], "/", { ...account, language: "en" });
            const mark = screen.getByRole("link", { name: "SwissRef" }).querySelector("svg.brand-mark");
            expect(mark).toHaveAttribute("aria-hidden", "true");
        });

        it("saves the language shown on a profile without one", async () => {
            await i18n.changeLanguage("de");
            renderHeader([], [], "/", { ...account, language: "" });
            await waitFor(() =>
                expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { language: "de" } }),
            );
            expect(screen.getByRole("button", { name: "Sprache: Deutsch" })).toBeInTheDocument();
        });
    });

    describe("theme", () => {
        const account = { onboarded: true, email_confirmed: true, approval_notifications: "never", language: "en" };

        it("shows the theme saved on the profile", async () => {
            renderHeader([], [], "/", { ...account, theme: "dark" });
            expect(await screen.findByRole("button", { name: "Switch to the light theme" })).toBeInTheDocument();
            expect(api.patch).not.toHaveBeenCalled();
        });

        it("saves the theme shown on a profile without one", async () => {
            renderHeader([], [], "/", { ...account, theme: "" });
            await waitFor(() =>
                expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { theme: "light" } }),
            );
            expect(screen.getByRole("button", { name: "Switch to the dark theme" })).toBeInTheDocument();
        });

        it("saves the theme picked on the profile", async () => {
            const user = userEvent.setup();
            renderHeader([], [], "/", { ...account, theme: "light" });
            await screen.findByRole("button", { name: "John" });
            await user.click(screen.getByRole("button", { name: "Switch to the dark theme" }));
            expect(api.patch).toHaveBeenCalledWith("/api/user/7/", { account: { theme: "dark" } });
            expect(screen.getByRole("button", { name: "Switch to the light theme" })).toBeInTheDocument();
        });
    });

    it("names the button that opens the menu on small screens in the language of the interface", async () => {
        renderHeader([], [], "/", { onboarded: true, language: "en" });
        expect(screen.getByLabelText("Toggle navigation")).toBeInTheDocument();
    });

    it("names the menu button in German too", async () => {
        renderHeader([], [], "/", { onboarded: true, language: "de" });
        expect(await screen.findByLabelText("Navigation ein- oder ausblenden")).toBeInTheDocument();
    });
});
