import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { expectAccessiblePage, logIn, mockAppRequests, renderApp, responses } from "../../test/app";
import { DashboardType } from "./utils/Dashboard";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const empty = responses["/api/dashboard/"];

const item = { competition: 3, event: 1, name: "Swiss Open", start: "2030-12-01T09:00", location: "Dojo Bern" };

const full: DashboardType = {
    invitations: [{ ...item, application: 11 }],
    last_participation: { ...item, application: 12, event: 2, name: "Zurich Cup", start: "2024-11-01T09:00" },
    actions: {
        open_attendance: [{ ...item, competition: 4, name: "Bern Cup" }],
        invitations_to_send: [{ ...item, competition: 5, name: "Geneva Open" }],
        expenses_to_confirm: [{ event: 1, name: "Swiss Open", start: "2030-12-01T09:00" }],
        expenses_to_review: [{ event: 2, name: "Zurich Cup", changed: 2 }],
        pending_accounts: 2,
    },
    birthdays: [{ user: 18, name: "Jane Roe", date: "2030-12-10" }],
    missing_referees: [
        {
            ...item,
            competition: 6,
            name: "Basel Cup",
            referees: 4,
            candidates: 1,
            applied: true,
            registration_open: true,
        },
        {
            ...item,
            competition: 7,
            name: "Lugano Cup",
            referees: 3,
            candidates: 0,
            applied: false,
            registration_open: false,
        },
    ],
};

beforeEach(mockAppRequests);
afterEach(() => {
    responses["/api/dashboard/"] = empty;
});

/** The card with the heading. */
function card(name: string) {
    return within(screen.getByRole("region", { name }));
}

describe("the dashboard", () => {
    it("is the start page after login", async () => {
        logIn();
        renderApp("/");
        expect(await screen.findByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/");
        expect(document.title).toBe("Overview – SwissRef");
    });

    it("sends anonymous users to the login page", async () => {
        renderApp("/");
        expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/login");
    });

    it("says when there is nothing to show", async () => {
        logIn();
        renderApp("/");
        expect(await screen.findByText("Nothing to do right now.")).toBeInTheDocument();
        expect(screen.getByText("No upcoming invitations.")).toBeInTheDocument();
        expect(screen.getByText("You have not taken part in a competition yet.")).toBeInTheDocument();
        expect(screen.getByText("No birthdays in the next 14 days.")).toBeInTheDocument();
        expect(screen.getByText("Every upcoming competition has enough applications.")).toBeInTheDocument();
    });

    it("shows the overview", async () => {
        responses["/api/dashboard/"] = full;
        logIn();
        renderApp("/");
        await screen.findByRole("region", { name: "To do" });

        const todo = card("To do");
        expect(todo.getByText("5")).toBeInTheDocument();
        expect(todo.getByRole("link", { name: "Bern Cup" })).toHaveAttribute("href", "/competitions/4/attendance");
        expect(todo.getByRole("link", { name: "Geneva Open" })).toHaveAttribute("href", "/competitions/5/invitation");
        expect(todo.getByRole("link", { name: "Confirm your expenses: Swiss Open" })).toHaveAttribute(
            "href",
            "/events/1/expenses",
        );
        expect(todo.getByRole("link", { name: "2 referees changed their expenses: Zurich Cup" })).toHaveAttribute(
            "href",
            "/events/2/details",
        );
        expect(todo.getByRole("link", { name: /2 accounts awaiting approval/ })).toHaveAttribute(
            "href",
            "/users/pending",
        );

        const invitations = card("Your upcoming invitations");
        expect(invitations.getByRole("link", { name: "Swiss Open" })).toHaveAttribute("href", "/events/1");
        expect(screen.getByRole("region", { name: "Your upcoming invitations" })).toHaveTextContent(
            /1 Dec 2030\s*·\s*Dojo Bern/,
        );

        expect(card("Your last participation").getByRole("link", { name: "Zurich Cup" })).toHaveAttribute(
            "href",
            "/events/2",
        );

        const birthdays = card("Upcoming birthdays");
        expect(birthdays.getByText("Jane Roe")).toBeInTheDocument();
        expect(birthdays.getByText("10 December")).toBeInTheDocument();

        const missing = card("Still looking for referees");
        expect(missing.getByText("1 of 4 referees")).toBeInTheDocument();
        expect(missing.getByText("You applied")).toBeInTheDocument();
        expect(missing.getByText("0 of 3 referees")).toBeInTheDocument();
        expect(missing.getByText("Registration closed")).toBeInTheDocument();
    });

    it("offers to try again when it can't be loaded", async () => {
        delete responses["/api/dashboard/"];
        logIn();
        renderApp("/");
        expect(await screen.findByText("The overview could not be loaded.")).toBeInTheDocument();
        expect(screen.getByRole("heading", { level: 1, name: "Overview" })).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });

    it("is accessible", async () => {
        responses["/api/dashboard/"] = full;
        await expectAccessiblePage("/", true, { name: "Overview", level: 1 });
    });
});
