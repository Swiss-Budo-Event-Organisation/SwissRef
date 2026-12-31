import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { clearTokens } from "../../../lib/auth";
import { expectNoAxeViolations } from "../../../test/axe";
import { logInAs, renderWithProviders } from "../../../test/utils";
import PastEventList from "./PastEventList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const PAST = "/api/events/past/";
let responses: Record<string, unknown>;

function page(results: unknown[], next: string | null = null, count = results.length) {
    return { count, next, previous: null, results };
}

/** A past event that started the given number of days ago, with competitions with open attendance. */
function event(id: number, name: string, daysAgo: number, open: { id: number; head?: string }[] = []) {
    const start = new Date(Date.now() - 1000 * 60 * 60 * 24 * daysAgo).toISOString();
    return {
        id,
        name,
        start,
        end: null,
        info: "",
        attendance_complete: open.length === 0,
        location: { id, name: "Hall", description: "", address: 12 },
        open_competitions: open.map((c) => ({
            id: c.id,
            start,
            info: "",
            open_attendance: 2,
            head_referee: c.head ?? "Hanna Head",
        })),
    };
}

function staff(is_staff: boolean) {
    responses["/api/user/9/"] = {
        id: 9,
        username: "hanna",
        is_staff,
        permissions: is_staff ? ["competition.grade_all_events"] : [],
    };
}

beforeEach(() => {
    logInAs(9);
    responses = {
        [`${PAST}?attendance=mine`]: page([]),
        [PAST]: page([event(1, "Swiss Open", 3), event(2, "Zurich Cup", 40)]),
        "/api/categories/": [{ id: 4, name: "National", parent: null }],
        "/api/address/12/": { id: 12, street: "Main Street", city: "Bern" },
    };
    staff(false);
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
});

afterEach(() => clearTokens());

function renderList() {
    return renderWithProviders(
        <main>
            <PastEventList />
        </main>,
    );
}

describe("PastEventList", () => {
    it("shows all past events when no attendance is open for the user", async () => {
        renderList();
        expect(await screen.findByText("Swiss Open")).toBeInTheDocument();
        expect(screen.getByText("Zurich Cup")).toBeInTheDocument();
        expect(screen.getByRole("tab", { name: "All past events" })).toHaveAttribute("aria-selected", "true");
        // Only system administrators see the open attendance of everyone.
        expect(screen.queryByRole("tab", { name: /All open attendance/ })).not.toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Open event: Swiss Open" })).toHaveAttribute("href", "/events/1");
        // The state is told by colour and in words.
        const card = within(screen.getByRole("article", { name: "Swiss Open" }));
        expect(card.getByText("Attendance recorded")).toHaveClass("text-bg-success");
        expect(screen.getByText(/the attendance of every competition day is recorded/)).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("starts with the own open attendance and links to it", async () => {
        responses[`${PAST}?attendance=mine`] = page([event(1, "Swiss Open", 3, [{ id: 7 }])]);
        const user = userEvent.setup();
        renderList();
        const card = within(await screen.findByRole("article", { name: "Swiss Open" }));
        expect(screen.getByRole("tab", { name: "My open attendance 1" })).toHaveAttribute("aria-selected", "true");
        expect(card.getByText(/2 referees without attendance/)).toBeInTheDocument();
        expect(card.getByText("Attendance missing")).toHaveClass("text-bg-warning");
        // The own tab doesn't name the head referee.
        expect(card.queryByText(/Head referee/)).not.toBeInTheDocument();
        expect(card.getByRole("link", { name: /^Attendance and grades ?of/ })).toHaveAttribute(
            "href",
            "/competitions/7/attendance",
        );
        expect(screen.queryByText("Zurich Cup")).not.toBeInTheDocument();
        await expectNoAxeViolations();

        await user.click(screen.getByRole("tab", { name: "All past events" }));
        expect(await screen.findByText("Zurich Cup")).toBeInTheDocument();
    });

    it("shows staff members the open attendance of every head referee", async () => {
        staff(true);
        responses[`${PAST}?attendance=all`] = page([event(1, "Swiss Open", 3, [{ id: 7 }, { id: 8, head: "Ben" }])]);
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("tab", { name: "All open attendance 1" }));
        const card = within(await screen.findByRole("article", { name: "Swiss Open" }));
        expect(card.getByText(/Head referee: Hanna Head/)).toBeInTheDocument();
        expect(card.getByText(/Head referee: Ben/)).toBeInTheDocument();
        expect(card.getAllByRole("link", { name: /^Attendance and grades ?of/ })).toHaveLength(2);
    });

    it("searches the past events on the server", async () => {
        responses[`${PAST}?search=swiss`] = page([event(1, "Swiss Open", 3)]);
        const user = userEvent.setup();
        renderList();
        await screen.findByText("Zurich Cup");
        await user.type(screen.getByRole("searchbox", { name: "Search past events" }), "swiss");
        expect(await screen.findByText("1 event found.")).toBeInTheDocument();
        expect(screen.queryByText("Zurich Cup")).not.toBeInTheDocument();
    });

    it("says when the categories of the filter could not be loaded", async () => {
        delete responses["/api/categories/"];
        const user = userEvent.setup();
        renderList();
        await screen.findByText("Zurich Cup");
        await user.click(screen.getByRole("button", { name: "Advanced filter" }));
        const form = within(screen.getByRole("form", { name: "Advanced filter" }));
        expect(await form.findByText("The categories could not be loaded.")).toBeInTheDocument();

        responses["/api/categories/"] = [{ id: 4, name: "National", parent: null }];
        await user.click(form.getByRole("button", { name: "Try again" }));
        expect(await form.findByLabelText("Category")).toBeInTheDocument();
    });

    it("filters all past events with the advanced filter", async () => {
        const query = "?start_after=2020-01-01&start_before=2020-12-31&location=Bern&category=4";
        responses[`${PAST}${query}`] = page([event(3, "Bern Open", 2000)], `${PAST}${query}&page=2`, 2);
        responses[`${PAST}${query}&page=2`] = page([event(4, "Bern Cup", 2100)], null, 2);
        const user = userEvent.setup();
        renderList();
        await screen.findByText("Zurich Cup");
        await user.click(screen.getByRole("button", { name: "Advanced filter" }));
        const form = within(screen.getByRole("form", { name: "Advanced filter" }));
        fireEvent.change(form.getByLabelText("Starting from"), { target: { value: "2020-01-01" } });
        fireEvent.change(form.getByLabelText("Starting until"), { target: { value: "2020-12-31" } });
        await user.type(form.getByLabelText("Location"), "Bern");
        await user.click(form.getByLabelText("Category"));
        await user.click(screen.getByRole("option", { name: "National" }));
        await user.click(form.getByRole("button", { name: "Apply filter" }));

        expect(await screen.findByText("Bern Open")).toBeInTheDocument();
        expect(screen.queryByText("Zurich Cup")).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Load older events" }));
        expect(await screen.findByText("Bern Cup")).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Reset" }));
        expect(await screen.findByText("Zurich Cup")).toBeInTheDocument();
    });

    it("shows why the server refused the filter", async () => {
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith(`${PAST}?start_after`)) {
                throw { response: { status: 400, data: { start_after: ["Enter a date as YYYY-MM-DD."] } } };
            }
            if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
            return responses[url];
        });
        const user = userEvent.setup();
        renderList();
        await screen.findByText("Zurich Cup");
        await user.click(screen.getByRole("button", { name: "Advanced filter" }));
        fireEvent.change(screen.getByLabelText("Starting from"), { target: { value: "2020-01-01" } });
        await user.click(screen.getByRole("button", { name: "Apply filter" }));
        expect(await screen.findByText("Enter a date as YYYY-MM-DD.")).toBeInTheDocument();
    });
});
