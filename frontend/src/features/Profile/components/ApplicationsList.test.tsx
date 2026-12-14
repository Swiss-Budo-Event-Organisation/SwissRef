import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { createTestQueryClient, renderWithProviders } from "../../../test/utils";
import ApplicationsList from "./ApplicationsList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

let responses: Record<string, unknown>;

/** A page of the own applications as the server sends it. */
function page(results: unknown[], next: string | null = null, count = results.length) {
    return { count, next, previous: null, results };
}

/** An own application for a competition starting the given number of days from now. */
function application(id: number, name: string, days: number, has_invitation = false, can_cancel = !has_invitation) {
    const start = new Date(Date.now() + 1000 * 60 * 60 * 24 * days).toISOString();
    return {
        id,
        user: 9,
        competition: id,
        status: has_invitation ? 2 : 0,
        has_invitation,
        can_cancel,
        competition_overview: {
            id,
            start,
            info: "",
            event: { id, name, start, end: null, location: { id, name: "Hall", description: "", address: 12 } },
        },
    };
}

beforeEach(() => {
    responses = {
        "/api/applications/": page([]),
        "/api/grades/user/": [],
        "/api/address/12/": {
            id: 12,
            street: "Main Street",
            house_number: "4",
            area_code: "3000",
            city: "Bern",
            country: "Switzerland",
        },
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
});

function renderPage() {
    // The applications are retried; without a delay, so a failure shows at once.
    const client = createTestQueryClient();
    client.setDefaultOptions({ queries: { ...client.getDefaultOptions().queries, retryDelay: 0 } });
    return renderWithProviders(<ApplicationsList user={9} />, { client });
}

describe("ApplicationsList", () => {
    it("withdraws an application until the invitation is sent", async () => {
        responses["/api/applications/"] = page([
            application(1, "Zurich Cup", 30),
            application(2, "Swiss Open", 30, true),
        ]);
        (api.post as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderPage();

        const open = (await screen.findByText(/Zurich Cup/)).closest(".card") as HTMLElement;
        const invited = screen.getByText(/Swiss Open/).closest(".card") as HTMLElement;
        expect(within(invited).queryByRole("button", { name: /^Withdraw/ })).not.toBeInTheDocument();
        await user.click(within(open).getByRole("button", { name: /^Withdraw/ }));
        await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Withdraw" }));
        expect(api.post).toHaveBeenCalledWith("/api/applications/1/cancel/");
    });

    it("filters the applications by tab and search", async () => {
        responses["/api/applications/"] = page([
            application(1, "Zurich Cup", 30),
            application(2, "Swiss Open", 30, true),
            application(3, "Geneva Open", -30, true),
            application(4, "Basel Trophy", -30),
        ]);
        const user = userEvent.setup();
        renderPage();

        expect(await screen.findByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.getByText(/Swiss Open/)).toBeInTheDocument();
        expect(screen.queryByText(/Geneva Open/)).not.toBeInTheDocument();
        expect(screen.queryByText(/Basel Trophy/)).not.toBeInTheDocument();

        await user.click(screen.getByRole("tab", { name: "Invited" }));
        expect(screen.queryByText(/Zurich Cup/)).not.toBeInTheDocument();
        expect(screen.getByText(/Swiss Open/)).toBeInTheDocument();

        await user.click(screen.getByRole("tab", { name: "Past invitations" }));
        expect(screen.getByText(/Geneva Open/)).toBeInTheDocument();
        expect(screen.queryByText(/Basel Trophy/)).not.toBeInTheDocument();

        await user.click(screen.getByRole("tab", { name: "All" }));
        for (const name of [/Zurich Cup/, /Swiss Open/, /Geneva Open/, /Basel Trophy/]) {
            expect(screen.getByText(name)).toBeInTheDocument();
        }

        await user.click(screen.getByRole("tab", { name: "Upcoming" }));
        await user.type(screen.getByRole("searchbox", { name: "Search applications" }), "zurich");
        expect(screen.getByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.queryByText(/Swiss Open/)).not.toBeInTheDocument();

        await user.clear(screen.getByRole("searchbox", { name: "Search applications" }));
        await user.type(screen.getByRole("searchbox", { name: "Search applications" }), "nothing");
        expect(screen.getByText("No application matching “nothing”.")).toBeInTheDocument();
    });

    it("loads older applications on request", async () => {
        responses["/api/applications/"] = page([application(1, "Zurich Cup", 30)], "/api/applications/?page=2", 2);
        responses["/api/applications/?page=2"] = page([application(2, "Geneva Open", -30, true)], null, 2);
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("tab", { name: "All" }));
        expect(screen.getByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.queryByText(/Geneva Open/)).not.toBeInTheDocument();
        expect(screen.getByText("1 of 2 applications loaded, the latest first.")).toBeInTheDocument();
        expect(getRequest).not.toHaveBeenCalledWith("/api/applications/?page=2", expect.anything());

        await user.click(screen.getByRole("button", { name: "Load older applications" }));
        expect(await screen.findByText(/Geneva Open/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Load older applications" })).not.toBeInTheDocument();
    });

    it("searches the history of applications on the server", async () => {
        responses["/api/applications/"] = page([application(1, "Zurich Cup", 30)], "/api/applications/?page=2", 30);
        const query =
            "?start_after=2010-01-01&start_before=2015-12-31&location=Bern+Arena&status=3&status=-3&search=kata";
        responses[`/api/applications/${query}`] = page(
            [application(7, "Swiss Open 2012", -5000, true)],
            `/api/applications/${query}&page=2`,
            2,
        );
        responses[`/api/applications/${query}&page=2`] = page([application(8, "Swiss Open 2011", -5400)], null, 2);
        const user = userEvent.setup();
        renderPage();
        await screen.findByText(/Zurich Cup/);
        // Only the All tab searches the history.
        expect(screen.queryByRole("form", { name: "Historic search" })).not.toBeInTheDocument();
        await user.click(screen.getByRole("tab", { name: "All" }));
        const toggle = screen.getByRole("button", { name: "Historic search" });
        expect(toggle).toHaveAttribute("aria-expanded", "false");
        await user.click(toggle);
        expect(toggle).toHaveAttribute("aria-expanded", "true");

        const form = within(screen.getByRole("form", { name: "Historic search" }));
        fireEvent.change(form.getByLabelText("Starting from"), { target: { value: "2010-01-01" } });
        fireEvent.change(form.getByLabelText("Starting until"), { target: { value: "2015-12-31" } });
        await user.type(form.getByLabelText("Location"), "Bern Arena");
        await user.click(form.getByLabelText("Status"));
        await user.click(screen.getByRole("option", { name: "Participated" }));
        await user.click(screen.getByRole("option", { name: "Declined" }));
        await user.type(form.getByLabelText("Text"), "kata");
        await user.click(form.getByRole("button", { name: "Search" }));

        expect(await screen.findByText(/Swiss Open 2012/)).toBeInTheDocument();
        expect(screen.queryByText(/Zurich Cup/)).not.toBeInTheDocument();
        expect(screen.getByText("2 applications found by the historic search.")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Load older applications" }));
        expect(await screen.findByText(/Swiss Open 2011/)).toBeInTheDocument();

        // The other tabs keep showing the loaded applications.
        await user.click(screen.getByRole("tab", { name: "Upcoming" }));
        expect(screen.getByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.queryByText(/Swiss Open 2012/)).not.toBeInTheDocument();

        // Back in the All tab, the search is open with its criteria.
        await user.click(screen.getByRole("tab", { name: "All" }));
        expect(screen.getByText(/Swiss Open 2012/)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Historic search" })).toHaveAttribute("aria-expanded", "true");
        expect(screen.getByLabelText("Location")).toHaveValue("Bern Arena");
        await user.click(screen.getByRole("button", { name: "Reset" }));
        expect(screen.getByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.queryByText(/Swiss Open 2012/)).not.toBeInTheDocument();
    });

    it("shows why the server refused a historic search", async () => {
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith("/api/applications/?")) {
                throw { response: { status: 400, data: { start_before: ["The end lies before the start."] } } };
            }
            if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
            return responses[url];
        });
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("tab", { name: "All" }));
        await user.click(screen.getByRole("button", { name: "Historic search" }));
        await user.type(screen.getByLabelText("Text"), "kata");
        await user.click(screen.getByRole("button", { name: "Search" }));
        expect(await screen.findByText("The end lies before the start.")).toBeInTheDocument();
    });

    it("points to the events when there are no applications", async () => {
        renderPage();
        expect(await screen.findByText("You have not applied for any upcoming competition.")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Browse upcoming events" })).toHaveAttribute("href", "/events");
    });

    it("offers to try again when the applications could not be loaded", async () => {
        const loaded = responses["/api/applications/"];
        delete responses["/api/applications/"];
        const user = userEvent.setup();
        renderPage();
        expect(await screen.findByText("Your applications could not be loaded.")).toBeInTheDocument();

        responses["/api/applications/"] = loaded;
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText("You have not applied for any upcoming competition.")).toBeInTheDocument();
    });

    it("keeps the tabs in one row", async () => {
        renderPage();
        const nav = (await screen.findByRole("tab", { name: "Upcoming" })).closest(".nav");
        expect(nav).toHaveClass("flex-nowrap", "overflow-x-auto", "text-nowrap");
    });
});

/** An own grade for the event of the given id. */
function grade(event: number) {
    return {
        id: 50,
        event,
        event_name: "Geneva Open",
        event_start: null,
        referee: 9,
        referee_name: "Eva Exam",
        grade: "8.50",
        entered_by: 3,
        entered_by_name: "Hanna Head",
        examinations: [],
        created: "",
        modified: "",
        feedback_note: "Keep going",
        personal_note: "Work on the timing",
        can_edit_grade: false,
        can_edit_admin_note: false,
        can_edit_personal_note: true,
        can_delete: false,
    };
}

describe("grades of applications", () => {
    it("are shown for the event with a grade, with the personal note to edit", async () => {
        responses["/api/applications/"] = page([
            application(3, "Geneva Open", -30, true),
            application(4, "Basel Trophy", -30, true),
        ]);
        responses["/api/grades/user/"] = [grade(3)];
        (api.patch as Mock).mockResolvedValue({ data: { ...grade(3), personal_note: "Better timing" } });
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("tab", { name: "Past invitations" }));

        const buttons = await screen.findAllByRole("button", { name: /Show the grade/ });
        expect(buttons).toHaveLength(1);
        await user.click(buttons[0]);
        const dialog = within(await screen.findByRole("dialog", { name: "Grade for Geneva Open" }));
        expect(dialog.getByText("8.50")).toBeInTheDocument();
        expect(dialog.getByText(/Entered by Hanna Head/)).toBeInTheDocument();
        expect(dialog.getByText("Keep going")).toBeInTheDocument();
        expect(dialog.getByText("Work on the timing")).toBeInTheDocument();

        await user.click(dialog.getByRole("button", { name: "Edit personal note for Geneva Open" }));
        const edit = within(await screen.findByRole("dialog", { name: "Personal note for Geneva Open" }));
        const note = edit.getByLabelText("Personal note");
        expect(note).toHaveValue("Work on the timing");
        await user.clear(note);
        await user.type(note, "Better timing");
        await user.click(edit.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/grades/user/50/", { personal_note: "Better timing" });
    });

    it("leave the applications as they are if they can't be loaded", async () => {
        responses["/api/applications/"] = page([application(1, "Zurich Cup", 30)]);
        delete responses["/api/grades/user/"];
        renderPage();
        expect(await screen.findByText(/Zurich Cup/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /Show the grade/ })).not.toBeInTheDocument();
    });
});
