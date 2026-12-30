import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../lib/api";
import {
    competition,
    events,
    expectAccessiblePage,
    logIn,
    mockAppRequests,
    renderApp,
    responses,
} from "../../test/app";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

beforeEach(mockAppRequests);

describe("the event pages", () => {
    it("lists and filters upcoming events", async () => {
        logIn();
        renderApp("/events/");
        expect(await screen.findByText("Swiss Open")).toBeInTheDocument();
        expect(screen.getByText("Zurich Cup")).toBeInTheDocument();
        expect(await screen.findByText(/Dojo Bern \(Bern\)/)).toBeInTheDocument();
        expect(screen.getByText("1 – 2 Dec 2030")).toBeInTheDocument();

        await userEvent.type(screen.getByLabelText("Search events"), "zurich");
        await waitFor(() => expect(screen.queryByText("Swiss Open")).not.toBeInTheDocument(), {
            timeout: 2000,
        });
        expect(screen.getByText("Zurich Cup")).toBeInTheDocument();
    });

    it("shows the number of competitions and all categories on the cards", async () => {
        const old = responses["/api/events/future/"];
        responses["/api/events/future/"] = [
            {
                ...events[0],
                competitions: [
                    { ...competition, category: [2] },
                    { ...competition, id: 2, category: [1, 2] },
                ],
            },
            events[1],
        ];
        try {
            logIn();
            renderApp("/events/");
            expect(await screen.findByText("2 competitions")).toBeInTheDocument();
            const list = within(await screen.findByRole("list", { name: "Categories" }));
            expect(list.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["National", "Region 1"]);
        } finally {
            responses["/api/events/future/"] = old;
        }
    });

    it("opens the event detail and applies for a competition", async () => {
        (api.post as Mock).mockResolvedValue({
            status: 201,
            data: { id: 5, competition: 3, status: 0, can_cancel: true },
        });
        logIn();
        renderApp("/events/");
        const user = userEvent.setup();
        const [details] = await screen.findAllByRole("link", { name: /^Open event/ });
        await user.click(details);

        expect(await screen.findByRole("heading", { level: 1, name: "Swiss Open" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/events/1");
        expect(screen.getByText("Seniors")).toBeInTheDocument();
        expect(screen.getByText("Mats: 4")).toBeInTheDocument();
        expect(screen.getByText("Referees: 12")).toBeInTheDocument();
        expect(screen.queryByText(/Observers/)).not.toBeInTheDocument();
        expect(await screen.findByText("License: National B (minimum: Regional)")).toBeInTheDocument();
        expect(await screen.findByText(/Main Street 1/)).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: /^Apply/ }));
        expect(api.post).toHaveBeenCalledWith("/api/applications/", { competition: 3, user: 7 });
        expect(await screen.findByText("Your application was received and registered.")).toBeInTheDocument();
    });

    it("greys out the apply button and says since when registration is closed", async () => {
        responses["/api/events/1/"] = {
            ...events[0],
            competitions: [{ ...competition, application_close: "2020-01-01T00:00" }],
        };
        try {
            logIn();
            renderApp("/events/1");
            expect(await screen.findByText("Registration closed on 1 Jan 2020 at 00:00.")).toBeInTheDocument();
            expect(await screen.findByRole("button", { name: /^Apply/ })).toBeDisabled();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("greys out the apply button and says why the user may not apply", async () => {
        responses["/api/events/1/"] = {
            ...events[0],
            competitions: [{ ...competition, can_apply: false, apply_blocked: "category" }],
        };
        try {
            logIn();
            renderApp("/events/1");
            expect(await screen.findByText("You are not a member of this competition's category.")).toBeInTheDocument();
            expect(screen.getByRole("button", { name: /^Apply/ })).toBeDisabled();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("opens the opening date of a competition that is not open yet", async () => {
        responses["/api/events/1/"] = {
            ...events[0],
            competitions: [{ ...competition, application_open: "2031-01-01T08:00" }],
        };
        try {
            logIn();
            renderApp("/events/1");
            expect(await screen.findByText("Registration opens on 1 Jan 2031 at 08:00.")).toBeInTheDocument();
            expect(screen.getByRole("button", { name: /^Apply/ })).toBeDisabled();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("applies again after withdrawing", async () => {
        responses["/api/events/1/"] = {
            ...events[0],
            competitions: [{ ...competition, own_application: { id: 9, status: -2, can_cancel: false } }],
        };
        try {
            logIn();
            renderApp("/events/1");
            expect(await screen.findByText("Cancelled")).toBeInTheDocument();
            expect(screen.getByRole("button", { name: /^Apply/ })).toBeEnabled();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("lists only the user's own events, unless asked for all", async () => {
        const old = responses["/api/events/future/"];
        const other = { ...competition, can_apply: false, apply_blocked: "category" };
        responses["/api/events/future/"] = [
            { ...events[0], competitions: [competition] },
            { ...events[1], competitions: [{ ...other, id: 4, event: 2 }] },
        ];
        try {
            logIn();
            renderApp("/events/");
            const user = userEvent.setup();
            expect(await screen.findByText("Swiss Open")).toBeInTheDocument();
            expect(screen.queryByText("Zurich Cup")).not.toBeInTheDocument();

            await user.click(screen.getByRole("checkbox", { name: "My events" }));
            expect(await screen.findByText("Zurich Cup")).toBeInTheDocument();
        } finally {
            responses["/api/events/future/"] = old;
        }
    });

    it("lists events in a category the user is a member, admin or observer of", async () => {
        const old = responses["/api/events/future/"];
        const blocked = { ...competition, can_apply: false, apply_blocked: "permission" };
        responses["/api/events/future/"] = [
            { ...events[0], competitions: [blocked], in_my_categories: false },
            { ...events[1], competitions: [{ ...blocked, id: 4, event: 2 }], in_my_categories: true },
        ];
        try {
            logIn();
            renderApp("/events/");
            expect(await screen.findByText("Zurich Cup")).toBeInTheDocument();
            expect(screen.queryByText("Swiss Open")).not.toBeInTheDocument();
        } finally {
            responses["/api/events/future/"] = old;
        }
    });

    it("keeps events with an active application in the list", async () => {
        const old = responses["/api/events/future/"];
        const blocked = { ...competition, can_apply: false, apply_blocked: "category" };
        responses["/api/events/future/"] = [
            { ...events[0], competitions: [blocked] },
            {
                ...events[1],
                competitions: [
                    { ...blocked, id: 4, event: 2, own_application: { id: 5, status: 0, can_cancel: true } },
                ],
            },
        ];
        try {
            logIn();
            renderApp("/events/");
            expect(await screen.findByText("Zurich Cup")).toBeInTheDocument();
            expect(screen.queryByText("Swiss Open")).not.toBeInTheDocument();
        } finally {
            responses["/api/events/future/"] = old;
        }
    });

    it("shows when no license is required", async () => {
        responses["/api/events/1/"] = {
            ...events[0],
            competitions: [{ ...competition, minimum_level: null }],
        };
        try {
            logIn();
            renderApp("/events/1");
            expect(await screen.findByText("License: National B (no license required)")).toBeInTheDocument();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("lays out several competitions in a grid", async () => {
        logIn();
        renderApp("/events/2");
        expect(await screen.findByRole("heading", { name: "Zurich Cup" })).toBeInTheDocument();
        const juniors = screen.getByText("Juniors");
        const veterans = screen.getByText("Veterans");
        expect(juniors.closest(".row")).not.toBeNull();
        expect(juniors.closest(".row")).toBe(veterans.closest(".row"));
    });

    it("links to the edit page for those who may edit", async () => {
        logIn();
        responses["/api/events/1/"] = { ...events[0], competitions: [competition], can_edit: true };
        try {
            renderApp("/events/1");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("link", { name: "Edit" }));
            expect(await screen.findByRole("heading", { name: "Edit Swiss Open" })).toBeInTheDocument();
        } finally {
            responses["/api/events/1/"] = { ...events[0], competitions: [competition] };
        }
    });

    it("hides the edit link from others", async () => {
        logIn();
        renderApp("/events/1");
        expect(await screen.findByRole("heading", { name: "Swiss Open" })).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
    });

    it("shows the New event link with the permission", async () => {
        logIn();
        renderApp("/events/");
        await userEvent.setup().click(await screen.findByRole("button", { name: "Events" }));
        expect(await screen.findByRole("link", { name: "New" })).toHaveAttribute("href", "/events/new");
    });

    describe("event details", () => {
        const applications = [
            {
                id: 11,
                user: 9,
                name: "Ana Bern",
                competition: 3,
                status: 1,
                status_display: "Selected",
                created: "2030-10-01T10:00:00+02:00",
            },
            {
                id: 9,
                user: 8,
                name: "Jane Roe",
                competition: 3,
                status: 0,
                status_display: "Applied",
                created: "2030-10-02T10:00:00+02:00",
            },
            {
                id: 12,
                user: 10,
                name: "Joe Rex",
                competition: 3,
                status: -3,
                status_display: "Declined",
                created: "2030-10-03T10:00:00+02:00",
            },
        ];

        function withEvent(extra: object) {
            const previous = { ...responses };
            responses["/api/events/1/"] = { ...events[0], competitions: [competition], ...extra };
            responses["/api/events/1/applications/"] = applications;
            return () => Object.assign(responses, previous);
        }

        it("shows the applications overview and Edit to admins", async () => {
            const restore = withEvent({ can_edit: true, can_view_details: true });
            try {
                logIn();
                renderApp("/events/1");
                expect(await screen.findByRole("link", { name: "Applications overview" })).toHaveAttribute(
                    "href",
                    "/events/1/details",
                );
                expect(screen.getByRole("link", { name: "Edit" })).toBeInTheDocument();
            } finally {
                restore();
            }
        });

        it("shows only the applications overview to observers", async () => {
            const restore = withEvent({ can_edit: false, can_view_details: true });
            try {
                logIn();
                renderApp("/events/1");
                const user = userEvent.setup();
                await user.click(await screen.findByRole("link", { name: "Applications overview" }));

                const day = within(await screen.findByRole("region", { name: /^Details/ }));
                // The day is a section below the title, its parts are sub-sections, in sentence case.
                expect(day.getByRole("heading", { level: 2 })).toBeInTheDocument();
                expect(day.getByRole("heading", { level: 3, name: "Details" })).not.toHaveClass("text-uppercase");
                expect(day.getByText("Invited by").nextSibling).toHaveTextContent("John Doe");
                expect(day.getByText("Desired license").nextSibling).toHaveTextContent("National B");
                expect(day.getByText("Mats").nextSibling).toHaveTextContent("4");
                const registration = day.getByText("Registration").nextSibling as HTMLElement;
                expect(registration.querySelector(".badge .bi")).toBeInTheDocument();
                expect(day.getByText("National")).toBeInTheDocument();
                const rows = day
                    .getAllByRole("row")
                    .slice(1)
                    .map((row) => row.textContent);
                expect(rows).toEqual([
                    expect.stringContaining("Ana BernSelected"),
                    expect.stringContaining("Jane RoeApplied"),
                    expect.stringContaining("Joe RexDeclined"),
                ]);
                // Nothing to edit.
                expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
                expect(screen.queryByRole("button", { name: /Remove/ })).not.toBeInTheDocument();
                expect(screen.queryByLabelText("Add an application")).not.toBeInTheDocument();
                expect(screen.queryByRole("textbox", { name: /^Name/ })).not.toBeInTheDocument();
            } finally {
                restore();
            }
        });

        it("filters the applications by referee name", async () => {
            const restore = withEvent({ can_view_details: true });
            try {
                logIn();
                renderApp("/events/1/details");
                const user = userEvent.setup();
                const search = await screen.findByRole("searchbox", { name: "Search referee" });

                await user.type(search, "jo");
                const day = within(screen.getByRole("region", { name: /^Details/ }));
                expect(day.queryByText("Ana Bern")).not.toBeInTheDocument();
                expect(day.getAllByRole("row")).toHaveLength(2);
                expect(day.getByText("1 of 3 match")).toBeInTheDocument();
                expect(screen.getByRole("status")).toHaveTextContent("1 application matching “jo”.");
                expect(day.getByText("Jo", { selector: "mark" })).toBeInTheDocument();

                await user.clear(search);
                await user.type(search, "nobody");
                expect(screen.getByRole("status")).toHaveTextContent(
                    "No application from a referee matching “nobody”.",
                );
                expect(day.getByText(/No referee matching “nobody” applied/)).toBeInTheDocument();

                await user.click(screen.getByRole("button", { name: "Clear" }));
                expect(day.getAllByRole("row")).toHaveLength(4);
            } finally {
                restore();
            }
        });

        it("refuses the details without the permission", async () => {
            const restore = withEvent({ can_view_details: false });
            try {
                logIn();
                renderApp("/events/1/details");
                expect(await screen.findByText(/don't have the permission to see the details/)).toBeInTheDocument();
            } finally {
                restore();
            }
        });
    });
});

describe("accessibility", () => {
    const pages: [string, boolean, { name: string; level?: number }][] = [
        ["/events/", true, { name: "Upcoming events" }],
        ["/events/1", true, { name: "Swiss Open", level: 1 }],
    ];

    it.each(pages)("finds no axe violations on %s", expectAccessiblePage);
});
