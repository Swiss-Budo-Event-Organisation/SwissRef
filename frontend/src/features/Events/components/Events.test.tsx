import { ReactNode } from "react";
import { QueryClient } from "@tanstack/react-query";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { logInAs, renderWithProviders } from "../../../test/utils";
import { expectNoAxeViolations } from "../../../test/axe";
import { makeCompetition, makeEvent, makeLocation } from "../../../test/factories";
import CompetitionDetail from "./CompetitionDetail";
import EventApplications from "./EventApplications";
import EventDetail from "./EventDetail";
import EventApplicationsOverview from "./EventApplicationsOverview";
import EventForm from "./EventForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const location = makeLocation();
const competition = makeCompetition();
const event = makeEvent({ location, competitions: [competition] });

let responses: Record<string, unknown>;

/** An error as axios throws it for the given status. */
function httpError(status: number, data: unknown = {}) {
    return Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, status, response: { status, data } });
}

beforeEach(() => {
    vi.clearAllMocks();
    responses = {
        "/api/events/1/": event,
        "/api/grades/?event=1&page_size=200": { results: [] },
        "/api/address/5/": {
            street: "Main Street",
            house_number: "1",
            area_code: "3000",
            city: "Bern",
            country: "Switzerland",
        },
        "/api/licenses/": [
            { id: 1, name: "Regional" },
            { id: 2, name: "National B" },
        ],
        "/api/user/7/": { id: 7, username: "john", first_name: "John", last_name: "Doe", permissions: [] },
        "/api/events/1/applications/": [
            {
                id: 9,
                user: 8,
                name: "Jane Roe",
                competition: 3,
                status: 0,
                status_display: "Applied",
                created: "2030-10-02T10:00:00+02:00",
            },
        ],
        "/api/referees/": [
            { id: 7, user: 7, name: "John Doe" },
            { id: 8, user: 18, name: "Jane Roe" },
        ],
        "/api/locations/": [location],
        "/api/categories/": [{ id: 1, name: "National", parent: null }],
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url.startsWith("/api/feedback/?")) return { count: 0, results: [] };
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        const value = responses[url];
        if (value instanceof Error) throw value;
        return value;
    });
    logInAs(7);
});

/** Renders the element at the path, with other paths showing their name. */
function renderAt(element: ReactNode, path = "/events/new") {
    const { router } = renderWithProviders(
        // MainLayout's landmark, for axe.
        <main>{element}</main>,
        { path, routes: [{ path: "*", element: <h1>Elsewhere</h1> }], toasts: true },
    );
    return router;
}

describe("the applications overview for viewers", () => {
    it("shows only their days and the accommodation list without actions", async () => {
        const days = [
            { ...competition, info: "Seniors", can_view_applications: true },
            { ...competition, id: 4, info: "Juniors", can_view_applications: false },
        ];
        responses["/api/events/1/"] = {
            ...event,
            competitions: days,
            can_view_details: true,
            can_view_accommodation: true,
        };
        responses["/api/events/1/applications/"] = [];
        responses["/api/categories/"] = [];
        responses["/api/referees/"] = [];
        responses["/api/events/1/accommodation-requests/"] = [];
        renderAt(<EventApplicationsOverview pk={1} />, "/events/1/details");

        expect(await screen.findByText("Seniors")).toBeInTheDocument();
        expect(screen.queryByText("Juniors")).not.toBeInTheDocument();
        expect(await screen.findByRole("button", { name: /accommodation/i })).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /download|e-mail/i })).not.toBeInTheDocument();
    });
});

describe("CompetitionDetail", () => {
    it("links viewers to the invitation and the attendance", async () => {
        const viewed = { ...competition, can_view_invitation: true, can_view_attendance: true };
        renderAt(<CompetitionDetail competition={viewed} />, "/events/1");

        expect(await screen.findByRole("link", { name: /^Invitation/ })).toHaveAttribute(
            "href",
            "/competitions/3/invitation",
        );
        expect(screen.getByRole("link", { name: /^Attendance/ })).toHaveAttribute("href", "/competitions/3/attendance");
    });

    it("shows the application as busy and can't send it twice", async () => {
        let fail: (error: unknown) => void = () => {};
        (api.post as Mock).mockReturnValue(new Promise((_resolve, reject) => (fail = reject)));
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} />, "/events/1");

        const button = await screen.findByRole("button", { name: /^Apply/ });
        await user.click(button);
        const busy = await screen.findByRole("button", { name: /^Applying/ });
        expect(busy).toHaveAttribute("aria-busy", "true");
        expect(busy).toHaveAttribute("aria-disabled", "true");
        await user.click(busy);
        expect(api.post).toHaveBeenCalledTimes(1);

        fail(httpError(500));
        expect(await screen.findByText("Your application could not be sent. Please try again.")).toBeInTheDocument();
        await waitFor(() => expect(screen.getByRole("button", { name: /^Apply/ })).not.toHaveAttribute("aria-busy"));
    });

    it("reloads the event after applying, so the own application replaces Apply", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        const invalidate = vi.spyOn(QueryClient.prototype, "invalidateQueries");
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} />, "/events/1");

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));

        await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ["event", competition.event] }));
        invalidate.mockRestore();
    });

    it("shows the server's reasons when the application is refused", async () => {
        (api.post as Mock).mockRejectedValue(httpError(400, { non_field_errors: ["You have already applied."] }));
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} />, "/events/1");

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        expect(await screen.findByText("You have already applied.")).toBeInTheDocument();
    });

    it("still shows the competition when the licenses can't be loaded", async () => {
        responses["/api/licenses/"] = new Error("Network error");
        renderAt(<CompetitionDetail competition={competition} />, "/events/1");

        expect(await screen.findByText("License could not be loaded")).toBeInTheDocument();
        expect(screen.getByText("Mats: 4")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: /^Apply/ })).toBeInTheDocument();
    });

    it("shows the own application instead of Apply, and withdraws it", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderAt(
            <CompetitionDetail
                competition={{ ...competition, own_application: { id: 8, status: 0, can_cancel: true } }}
            />,
            "/events/1",
        );

        expect(await screen.findByText("Applied")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /^Apply/ })).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: /^Withdraw/ }));
        const dialog = await screen.findByRole("dialog");
        expect(dialog).toHaveTextContent("You cannot apply again for this day afterwards.");
        await user.click(within(dialog).getByRole("button", { name: "Withdraw" }));

        expect(api.post).toHaveBeenCalledWith("/api/applications/8/cancel/");
        expect(await screen.findByText("Your application was withdrawn.")).toBeInTheDocument();
    });

    it("can't withdraw once the invitation is sent", async () => {
        renderAt(
            <CompetitionDetail
                competition={{ ...competition, own_application: { id: 8, status: 2, can_cancel: false } }}
            />,
            "/events/1",
        );

        expect(await screen.findByText("Invited")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /^Withdraw/ })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /^Apply/ })).not.toBeInTheDocument();
    });
});

describe("EventDetail", () => {
    it("shows the dates and information of the event", async () => {
        renderAt(<EventDetail pk={1} />, "/events/1");

        expect(await screen.findByRole("heading", { level: 1, name: "Swiss Open" })).toBeInTheDocument();
        expect(screen.getByText(/1 – 2 Dec 2030/)).toBeInTheDocument();
        expect(screen.getByText("Annual tournament")).toBeInTheDocument();
        expect(await screen.findByText(/Main Street 1/)).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("says when no competition days are published", async () => {
        responses["/api/events/1/"] = { ...event, competitions: [] };
        renderAt(<EventDetail pk={1} />, "/events/1");

        expect(await screen.findByText("No competition days have been published yet.")).toBeInTheDocument();
    });

    it("shows the not found page for a missing event", async () => {
        responses["/api/events/1/"] = httpError(404);
        renderAt(<EventDetail pk={1} />, "/events/1");

        expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    });

    it("keeps the title when the event fails to load and offers to try again", async () => {
        responses["/api/events/1/"] = httpError(500);
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");

        expect(await screen.findByRole("heading", { level: 1, name: "Event" })).toBeInTheDocument();
        expect(screen.getByText("The event could not be loaded.").closest(".alert")).toHaveClass("alert-danger");
        responses["/api/events/1/"] = event;
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByRole("heading", { level: 1, name: "Swiss Open" })).toBeInTheDocument();
    });

    it("says when the grades fail to load and offers to try again", async () => {
        responses["/api/grades/?event=1&page_size=200"] = httpError(500);
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");

        expect(await screen.findByText("The grades of the event could not be loaded.")).toBeInTheDocument();
        responses["/api/grades/?event=1&page_size=200"] = { results: [] };
        await user.click(screen.getByRole("button", { name: "Try again" }));
        await waitFor(() =>
            expect(screen.queryByText("The grades of the event could not be loaded.")).not.toBeInTheDocument(),
        );
    });
});

describe("EventApplicationsOverview", () => {
    it("shows the accommodation requests to those who manage them", async () => {
        responses["/api/events/1/"] = { ...event, can_view_details: true, can_manage_accommodation: true };
        responses["/api/events/1/accommodation-requests/"] = [];
        renderAt(<EventApplicationsOverview pk={1} />, "/events/1/details");
        expect(await screen.findByRole("button", { name: "Accommodation requests" })).toBeInTheDocument();
    });

    it("hides the accommodation requests from everyone else", async () => {
        responses["/api/events/1/"] = { ...event, can_view_details: true };
        renderAt(<EventApplicationsOverview pk={1} />, "/events/1/details");
        await screen.findByText("Jane Roe");
        expect(screen.queryByRole("button", { name: "Accommodation requests" })).not.toBeInTheDocument();
    });

    it("leaves the accommodation requests off the event page", async () => {
        responses["/api/events/1/"] = { ...event, can_manage_accommodation: true };
        renderAt(<EventDetail pk={1} />, "/events/1");
        await screen.findByRole("heading", { level: 1 });
        expect(screen.queryByRole("button", { name: "Accommodation requests" })).not.toBeInTheDocument();
    });
});

describe("ExpenseForm", () => {
    function mockDownload() {
        (api.get as Mock).mockResolvedValue({ data: new Blob(["x"]), headers: {} });
        URL.createObjectURL = vi.fn(() => "blob:expenses");
        URL.revokeObjectURL = vi.fn();
    }

    it("is offered to those who may download it", async () => {
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        renderAt(<EventDetail pk={1} />, "/events/1");
        expect(await screen.findByRole("heading", { name: "Expense form" })).toBeInTheDocument();
    });

    it("is on the details page for those who see it", async () => {
        responses["/api/events/1/"] = { ...event, can_view_details: true, can_download_expenses: true };
        renderAt(<EventApplicationsOverview pk={1} />, "/events/1/details");
        expect(await screen.findByRole("heading", { name: "Expense form" })).toBeInTheDocument();
    });

    it("leaves the event page to those without the details page", async () => {
        responses["/api/events/1/"] = { ...event, can_view_details: true, can_download_expenses: true };
        renderAt(<EventDetail pk={1} />, "/events/1");
        await screen.findByRole("heading", { level: 1 });
        expect(screen.queryByRole("heading", { name: "Expense form" })).not.toBeInTheDocument();
    });

    it("is hidden from everyone else", async () => {
        renderAt(<EventDetail pk={1} />, "/events/1");
        await screen.findByRole("heading", { level: 1 });
        expect(screen.queryByRole("heading", { name: "Expense form" })).not.toBeInTheDocument();
    });

    it("downloads the PDF without the bank details by default", async () => {
        mockDownload();
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");
        await user.click(await screen.findByRole("button", { name: "Download PDF" }));
        await waitFor(() =>
            expect(api.get).toHaveBeenCalledWith("/api/events/1/expenses/pdf/", {
                responseType: "blob",
                params: undefined,
            }),
        );
    });

    it("downloads the XLSX file with the bank details when asked", async () => {
        mockDownload();
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");
        await user.click(await screen.findByRole("checkbox", { name: "Include the bank details of the referees" }));
        await user.click(screen.getByRole("button", { name: "Download XLSX" }));
        await waitFor(() =>
            expect(api.get).toHaveBeenCalledWith("/api/events/1/expenses/xlsx/", {
                responseType: "blob",
                params: { iban: "1" },
            }),
        );
    });

    it("adds the addresses when asked", async () => {
        mockDownload();
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");
        await user.click(await screen.findByRole("checkbox", { name: "Include the addresses of the referees" }));
        await user.click(screen.getByRole("button", { name: "Download PDF" }));
        await waitFor(() =>
            expect(api.get).toHaveBeenCalledWith("/api/events/1/expenses/pdf/", {
                responseType: "blob",
                params: { address: "1" },
            }),
        );
    });

    it("says when the file could not be downloaded", async () => {
        (api.get as Mock).mockRejectedValue(new Error("boom"));
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");
        await user.click(await screen.findByRole("button", { name: "Download PDF" }));
        expect(await screen.findByText("The file could not be downloaded. Please try again.")).toBeInTheDocument();
    });
});

describe("CompetitionDetail for observers", () => {
    it("links straight to the grades", async () => {
        const day = makeCompetition({ can_confirm_attendance: false, can_enter_grades: true });
        renderAt(<CompetitionDetail competition={day} />, "/events/1");
        const link = await screen.findByRole("link", { name: /^Attendance and grades/ });
        expect(link).toHaveAttribute("href", "/competitions/3/attendance/grades");
    });
});

describe("CompetitionDetail for those who give feedback", () => {
    it("links to the contest feedback", async () => {
        const day = makeCompetition({ can_give_feedback: true });
        renderAt(<CompetitionDetail competition={day} />, "/events/1");
        const link = await screen.findByRole("link", { name: /^Contest feedback/ });
        expect(link).toHaveAttribute("href", "/competitions/3/feedback");
    });
});

describe("EventApplications", () => {
    it("asks before declining an application", async () => {
        (api.patch as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderAt(<EventApplications eventId={1} competitions={[competition]} />, "/events/1/edit");

        const toggle = await screen.findByRole("button", { name: "Remove the application of Jane Roe" });
        await user.click(toggle);
        await user.click(screen.getByRole("button", { name: "Set to declined" }));
        let dialog = await screen.findByRole("dialog", { name: "Decline the application of Jane Roe?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.patch).not.toHaveBeenCalled();

        await user.click(toggle);
        await user.click(screen.getByRole("button", { name: "Set to cancelled" }));
        dialog = await screen.findByRole("dialog", { name: "Cancel the application of Jane Roe?" });
        await user.click(within(dialog).getByRole("button", { name: "Set to cancelled" }));
        await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/api/events/1/applications/9/", { status: -2 }));
    });

    it("says when every referee has applied", async () => {
        responses["/api/referees/"] = [{ id: 8, user: 18, name: "Jane Roe" }];
        renderAt(<EventApplications eventId={1} competitions={[competition]} />, "/events/1/edit");

        expect(await screen.findByText("All referees have already applied for this day.")).toBeInTheDocument();
        expect(screen.queryByLabelText("Add an application")).not.toBeInTheDocument();
        // The date is left out on phones.
        expect(screen.getByRole("columnheader", { name: "Applied on" })).toHaveClass("d-none", "d-sm-table-cell");
    });
});

describe("EventForm", () => {
    it("removes an empty day right away but asks for one with details", async () => {
        const user = userEvent.setup();
        renderAt(<EventForm />);

        await user.click(await screen.findByRole("button", { name: "Add competition day" }));
        await user.click(screen.getByRole("button", { name: "Remove Day 2" }));
        expect(screen.queryByRole("region", { name: "Day 2" })).not.toBeInTheDocument();
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Add competition day" }));
        const day2 = within(screen.getByRole("region", { name: "Day 2" }));
        fireEvent.change(day2.getByLabelText(/^Date/), { target: { value: "2030-12-02" } });
        await user.click(day2.getByRole("button", { name: "Remove Day 2" }));
        let dialog = await screen.findByRole("dialog", { name: "Remove Day 2?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        expect(screen.getByRole("region", { name: "Day 2" })).toBeInTheDocument();

        await user.click(day2.getByRole("button", { name: "Remove Day 2" }));
        dialog = await screen.findByRole("dialog", { name: "Remove Day 2?" });
        await user.click(within(dialog).getByRole("button", { name: "Remove day" }));
        await waitFor(() => expect(screen.queryByRole("region", { name: "Day 2" })).not.toBeInTheDocument());
    });

    it("asks before leaving with unsaved changes", async () => {
        const user = userEvent.setup();
        const router = renderAt(<EventForm />);

        await user.type(await screen.findByLabelText(/^Name/), "Swiss Open");
        await user.click(screen.getByRole("link", { name: "Cancel" }));
        let dialog = await screen.findByRole("dialog", { name: "Discard your changes?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(router.state.location.pathname).toBe("/events/new");
        expect(screen.getByLabelText(/^Name/)).toHaveValue("Swiss Open");

        await user.click(screen.getByRole("link", { name: "Cancel" }));
        dialog = await screen.findByRole("dialog", { name: "Discard your changes?" });
        await user.click(within(dialog).getByRole("button", { name: "Discard changes" }));
        expect(await screen.findByRole("heading", { name: "Elsewhere" })).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events");
    });

    it("leaves without asking when nothing changed", async () => {
        const user = userEvent.setup();
        const router = renderAt(<EventForm />);

        await user.click(await screen.findByRole("link", { name: "Cancel" }));
        expect(await screen.findByRole("heading", { name: "Elsewhere" })).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events");
    });

    it("marks the venue as required and helps filling in a new address", async () => {
        const user = userEvent.setup();
        renderAt(<EventForm />);

        expect(await screen.findByRole("combobox", { name: "Venue" })).toHaveAttribute("aria-required", "true");
        // The legend has the same mark as the labels of required fields.
        expect(
            screen.getByRole("group", { name: /^Location/ }).querySelector('legend [title="Required"]'),
        ).not.toBeNull();
        await user.click(screen.getByLabelText("New location"));
        expect(screen.getByLabelText(/^Street/)).toHaveAttribute("autocomplete", "address-line1");
        expect(screen.getByLabelText("Postal code")).toHaveAttribute("autocomplete", "postal-code");
        expect(screen.getByLabelText("Postal code")).toHaveAttribute("inputmode", "numeric");
        expect(screen.getByLabelText(/^City/)).toHaveAttribute("autocomplete", "address-level2");
        expect(screen.getByLabelText("Country")).toHaveAttribute("autocomplete", "country-name");
        expect(screen.getByRole("button", { name: "Save and continue editing" })).toBeInTheDocument();
    });

    it("marks only the venue name, street and city of a new location as required", async () => {
        const user = userEvent.setup();
        renderAt(<EventForm />);

        await user.click(await screen.findByLabelText("New location"));
        for (const label of [/^Venue name/, /^Street/, /^City/]) {
            expect(screen.getByLabelText(label)).toHaveAttribute("aria-required", "true");
        }
        for (const label of ["Description", "Number", "Postal code", "Country"]) {
            expect(screen.getByLabelText(label)).not.toHaveAttribute("aria-required", "true");
        }

        await user.click(screen.getByRole("button", { name: "Save" }));
        for (const label of [/^Venue name/, /^Street/, /^City/]) {
            expect(screen.getByLabelText(label)).toHaveAttribute("aria-invalid", "true");
        }
        for (const label of ["Number", "Postal code", "Country"]) {
            expect(screen.getByLabelText(label)).not.toHaveAttribute("aria-invalid", "true");
        }
    });

    it("describes the categories toggle and counts the chosen ones", async () => {
        const user = userEvent.setup();
        renderAt(<EventForm />);

        await user.click(await screen.findByRole("button", { name: "Save" }));
        const toggle = await screen.findByLabelText(/^Categories/);
        expect(toggle).toHaveAttribute("aria-invalid", "true");
        expect(toggle).toHaveAccessibleDescription(/Required.*Choose at least one category\./);

        await user.click(toggle);
        await user.click(screen.getByRole("option", { name: "National" }));
        expect(toggle).toHaveTextContent("1 selected: National");
    });

    it("tells that observers are checked again only with a new invitation", async () => {
        responses["/api/categories/"] = [
            { id: 1, name: "National", parent: null },
            { id: 2, name: "Region 1", parent: null },
        ];
        (api.put as Mock).mockResolvedValue({ data: { ...event, competitions: [competition] } });
        const user = userEvent.setup();
        renderAt(
            <EventForm
                event={{
                    id: 1,
                    name: "Swiss Open",
                    info: "",
                    location: location.id,
                    status: 0,
                    competitions: [makeCompetition({ invitation_sent: true })],
                }}
            />,
            "/events/1/edit",
        );

        await user.click(await screen.findByLabelText(/^Categories/));
        await user.click(screen.getByRole("option", { name: "Region 1" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        const dialog = await screen.findByRole("dialog", { name: "Categories changed after the invitation" });
        expect(dialog).toHaveTextContent(/checked again with a new invitation/);
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        expect(api.put).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Save" }));
        await user.click(
            within(await screen.findByRole("dialog", { name: "Categories changed after the invitation" })).getByRole(
                "button",
                { name: "Save anyway" },
            ),
        );
        await waitFor(() => expect(api.put).toHaveBeenCalledTimes(1));
    });
});

describe("ExpenseSheet", () => {
    const sheet = {
        event: 1,
        competitions: [
            { id: 3, start: "2030-11-30T09:00:00+01:00" },
            { id: 4, start: "2030-12-01T09:00:00+01:00" },
        ],
        rows: [
            {
                referee: 7,
                name: "Anna Arm",
                role: "referee",
                on_form: true,
                present_days: [3, 4],
                iban_missing: true,
                travel: null,
                meals: null,
                accommodation: null,
                days: {},
                status: null,
                locked_fields: [],
                iban_requested: false,
                total: null,
            },
            {
                referee: 8,
                name: "Ben Bein",
                role: "referee",
                on_form: true,
                present_days: [3],
                iban_missing: false,
                travel: "10.00",
                meals: null,
                accommodation: null,
                days: { "3": "20.00" },
                status: "draft",
                locked_fields: [],
                iban_requested: false,
                total: "30.00",
            },
        ],
        split: null,
        total: "30.00",
        share: "30.00",
        rounding: "0.00",
    };

    async function open() {
        responses["/api/events/1/"] = { ...event, can_download_expenses: true };
        responses["/api/events/1/expenses/"] = sheet;
        const user = userEvent.setup();
        renderAt(<EventDetail pk={1} />, "/events/1");
        await user.click(await screen.findByRole("button", { name: "Enter expenses" }));
        await screen.findByRole("cell", { name: /Same for everyone/ });
        return user;
    }

    it("greys out the days a referee is not present on", async () => {
        await open();
        expect(screen.getByRole("textbox", { name: "Ben Bein: 1 Dec 2030" })).toBeDisabled();
        expect(screen.getByRole("textbox", { name: "Anna Arm: 1 Dec 2030" })).toBeEnabled();
    });

    it("fills a column for everyone and keeps individual changes afterwards", async () => {
        const user = await open();
        await user.type(screen.getByRole("textbox", { name: "Value for everyone: Travel" }), "12,5");
        await user.click(screen.getByRole("button", { name: "Fill Travel for everyone" }));
        expect(screen.getByRole("textbox", { name: "Anna Arm: Travel" })).toHaveValue("12,5");
        expect(screen.getByRole("textbox", { name: "Ben Bein: Travel" })).toHaveValue("12,5");
        await user.clear(screen.getByRole("textbox", { name: "Ben Bein: Travel" }));
        await user.type(screen.getByRole("textbox", { name: "Ben Bein: Travel" }), "3");
        expect(screen.getByRole("textbox", { name: "Anna Arm: Travel" })).toHaveValue("12,5");
        expect(screen.getByRole("textbox", { name: "Ben Bein: Travel" })).toHaveValue("3");
    });

    it("fills a day only for the referees present", async () => {
        const user = await open();
        await user.type(screen.getByRole("textbox", { name: "Value for everyone: 1 Dec 2030" }), "40");
        await user.click(screen.getByRole("button", { name: "Fill 1 Dec 2030 for everyone" }));
        expect(screen.getByRole("textbox", { name: "Anna Arm: 1 Dec 2030" })).toHaveValue("40");
        expect(screen.getByRole("textbox", { name: "Ben Bein: 1 Dec 2030" })).toHaveValue("");
    });

    it("saves the amounts with dots, only the days present, empty as null", async () => {
        (api.put as Mock).mockResolvedValue({ data: sheet });
        const user = await open();
        await user.type(screen.getByRole("textbox", { name: "Anna Arm: Travel" }), "12,5");
        await user.click(screen.getByRole("button", { name: "Save" }));
        await waitFor(() => expect(api.put).toHaveBeenCalled());
        const [url, body] = (api.put as Mock).mock.calls[0];
        expect(url).toBe("/api/events/1/expenses/");
        expect(body.split).toBeNull();
        expect(body.rows[0]).toEqual({
            referee: 7,
            travel: "12.5",
            meals: null,
            accommodation: null,
            days: [
                { competition: 3, amount: null },
                { competition: 4, amount: null },
            ],
        });
        expect(body.rows[1].days).toEqual([{ competition: 3, amount: "20.00" }]);
    });

    it("refuses an amount that is no amount", async () => {
        const user = await open();
        await user.type(screen.getByRole("textbox", { name: "Anna Arm: Meals" }), "abc");
        expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    });

    it("always offers to ask for the IBAN, also when nobody lacks one", async () => {
        const user = await open();
        await user.click(screen.getByRole("button", { name: "Send" }));
        expect(await screen.findByRole("checkbox", { name: /Ask referees without an IBAN/ })).toBeEnabled();
    });

    it("saves the changes before sending them for confirmation", async () => {
        (api.put as Mock).mockResolvedValue({ data: sheet });
        (api.post as Mock).mockResolvedValue({ data: sheet });
        const user = await open();
        await user.type(screen.getByRole("textbox", { name: "Anna Arm: Travel" }), "4");
        await user.click(screen.getByRole("button", { name: "Send" }));
        await user.click(await screen.findByRole("button", { name: "Send to referees" }));
        await waitFor(() => expect(api.post).toHaveBeenCalled());
        expect(api.put).toHaveBeenCalledTimes(1);
        expect(api.post).toHaveBeenCalledWith("/api/events/1/expenses/request/", {
            all: true,
            locked_fields: [],
            ask_iban: true,
        });
    });

    it("sends the locked columns when asking for confirmation", async () => {
        (api.post as Mock).mockResolvedValue({ data: sheet });
        const user = await open();
        await user.click(screen.getByRole("button", { name: "Lock Travel for the referees" }));
        await user.click(screen.getByRole("button", { name: "Send" }));
        expect(await screen.findByText(/They cannot change: Travel/)).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Send to referees" }));
        await waitFor(() => expect(api.post).toHaveBeenCalled());
        expect(api.post).toHaveBeenCalledWith("/api/events/1/expenses/request/", {
            all: false,
            referees: [8],
            locked_fields: ["travel"],
            ask_iban: false,
        });
    });
});
