import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { expectAccessiblePage, logIn, mockAppRequests, renderApp, responses } from "./test/app";

vi.mock("./lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

// Stand-ins: these tests are about which page an address opens, not about the page.
vi.mock("./pages/CompetitionAttendance", () => ({ default: () => <h1>Attendance page</h1> }));
vi.mock("./pages/ContestFeedback", () => ({ default: () => <h1>Feedback page</h1> }));
vi.mock("./pages/ContestFeedbackEdit", () => ({ default: () => <h1>Feedback edit page</h1> }));

beforeEach(mockAppRequests);

describe("App", () => {
    it("redirects anonymous users to the login page", async () => {
        renderApp("/events/");
        expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/login");
        expect(screen.queryByRole("link", { name: "Profile" })).not.toBeInTheDocument();
    });

    it("sends users who have not completed their profile to the onboarding", async () => {
        const profile = responses["/api/user/7/"] as object;
        responses["/api/user/7/"] = { ...profile, account: { onboarded: false }, referee: {} };
        try {
            logIn();
            renderApp("/events/");
            expect(await screen.findByRole("heading", { name: /Welcome/ })).toBeInTheDocument();
            expect(window.location.pathname).toBe("/onboarding");
        } finally {
            responses["/api/user/7/"] = profile;
        }
    });

    it("toggles the theme", async () => {
        renderApp("/login");
        const toggle = await screen.findByRole("button", { name: "Switch to the dark theme" });
        expect(document.documentElement).toHaveAttribute("data-bs-theme", "light");
        await userEvent.click(toggle);
        expect(document.documentElement).toHaveAttribute("data-bs-theme", "dark");
        expect(localStorage.getItem("theme")).toBe("dark");
    });

    it("shows the theme saved on the profile after login", async () => {
        logIn();
        const previous = responses["/api/user/7/"] as object;
        responses["/api/user/7/"] = { ...previous, account: { onboarded: true, language: "en", theme: "dark" } };
        try {
            renderApp("/");
            expect(await screen.findByRole("button", { name: "Switch to the light theme" })).toBeInTheDocument();
            expect(document.documentElement).toHaveAttribute("data-bs-theme", "dark");
            expect(localStorage.getItem("theme")).toBe("dark");
        } finally {
            responses["/api/user/7/"] = previous;
        }
    });

    it.each([
        ["/competitions/3/attendance", "Attendance page"],
        ["/competitions/3/feedback", "Feedback page"],
        ["/feedback/1/edit", "Feedback edit page"],
    ])("opens the page at %s", async (path, heading) => {
        logIn();
        renderApp(path);
        expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
    });

    it("shows a 404 page", async () => {
        logIn();
        renderApp("/does-not-exist");
        expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    });
});

describe("accessibility", () => {
    const pages: [string, boolean, { name: string; level?: number }][] = [
        ["/does-not-exist", true, { name: "Page not found" }],
    ];

    it.each(pages)("finds no axe violations on %s", expectAccessiblePage);
});
