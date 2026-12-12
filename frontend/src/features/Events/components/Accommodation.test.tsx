import { ReactNode } from "react";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { logInAs, renderWithProviders } from "../../../test/utils";
import { expectNoAxeViolations } from "../../../test/axe";
import { makeCompetition, makeEvent, makeOffer } from "../../../test/factories";
import type { AccommodationRequestType } from "../../../lib/types";
import BookingList from "./BookingList";
import CompetitionDetail from "./CompetitionDetail";
import OwnAccommodation from "./OwnAccommodation";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const competition = makeCompetition();
const offer = makeOffer();
const event = makeEvent({ competitions: [competition], accommodations: [offer] });
const request: AccommodationRequestType = {
    id: 4,
    event: 1,
    accommodation: offer.id,
    accommodation_name: offer.name,
    arrival: "2030-11-30",
    departure: "2030-12-02",
    remark: "",
    can_edit: true,
};

let responses: Record<string, unknown>;

beforeEach(() => {
    vi.clearAllMocks();
    responses = {
        "/api/licenses/": [{ id: 1, name: "Regional" }],
        "/api/referees/": [{ id: 8, user: 18, name: "Jane Roe" }],
        "/api/events/1/accommodation-requests/": [
            {
                id: 4,
                referee: 8,
                name: "Jane Roe",
                accommodation: offer.id,
                accommodation_name: offer.name,
                type_display: "Double room",
                arrival: "2030-11-30",
                departure: "2030-12-02",
                remark: "Vegetarian",
            },
        ],
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
    logInAs(7);
});

function renderAt(element: ReactNode) {
    renderWithProviders(<main>{element}</main>, { path: "/events/1", toasts: true });
}

describe("applying for an event with accommodation", () => {
    it("asks for the accommodation and sends it with the application", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} event={event} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        const dialog = await screen.findByRole("dialog", { name: "Accommodation at Swiss Open" });
        expect(api.post).not.toHaveBeenCalled();
        await expectNoAxeViolations(dialog);

        await user.click(within(dialog).getByRole("radio", { name: /Hotel Bern/ }));
        await user.type(within(dialog).getByLabelText("Remark"), "Vegetarian");
        await user.click(within(dialog).getByRole("button", { name: "Apply" }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/applications/", {
                competition: competition.id,
                user: 7,
                accommodation_request: {
                    accommodation: offer.id,
                    arrival: "2030-11-30",
                    departure: "2030-12-02",
                    remark: "Vegetarian",
                },
            }),
        );
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });

    it("asks to choose before sending", async () => {
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} event={event} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Apply" }));

        expect(within(dialog).getByText("Choose one of the accommodations or none.")).toBeInTheDocument();
        expect(api.post).not.toHaveBeenCalled();
    });

    it("shows when the accommodation is available and checks the stay against it", async () => {
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} event={event} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        const dialog = await screen.findByRole("dialog");
        expect(
            within(dialog).getByText(/Earliest check-in: 30 Nov 2030, 14:00 · latest check-out: 2 Dec 2030, 11:00/),
        ).toBeInTheDocument();
        await user.click(within(dialog).getByRole("radio", { name: /Hotel Bern/ }));
        const departure = within(dialog).getByLabelText("Departure day");
        expect(departure).toHaveAttribute("type", "date");
        expect(departure).toHaveAttribute("max", "2030-12-02");
        await user.clear(departure);
        await user.type(departure, "2030-12-04");
        await user.click(within(dialog).getByRole("button", { name: "Apply" }));

        expect(within(dialog).getByText("The accommodation is not available on that day.")).toBeInTheDocument();
        expect(api.post).not.toHaveBeenCalled();
    });

    it("shows the server's error next to the date it concerns", async () => {
        const error = Object.assign(new Error("HTTP 400"), {
            response: {
                status: 400,
                data: { accommodation_request: { departure: ["The accommodation is not available on that day."] } },
            },
        });
        (api.post as Mock).mockRejectedValue(error);
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} event={event} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("radio", { name: /Hotel Bern/ }));
        await user.click(within(dialog).getByRole("button", { name: "Apply" }));

        const departure = await within(dialog).findByLabelText("Departure day");
        await waitFor(() => expect(departure).toHaveAttribute("aria-invalid", "true"));
        expect(departure).toHaveAccessibleDescription("The accommodation is not available on that day.");
        expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    });

    it("sends nothing when the dialog is closed", async () => {
        const user = userEvent.setup();
        renderAt(<CompetitionDetail competition={competition} event={event} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("radio", { name: "I don't need accommodation" }));
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));

        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.post).not.toHaveBeenCalled();
    });

    it("applies right away once the referee has a request for the event", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        const withRequest = { ...event, own_accommodation_request: request };
        renderAt(<CompetitionDetail competition={competition} event={withRequest} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        expect(api.post).toHaveBeenCalledWith("/api/applications/", { competition: competition.id, user: 7 });
    });

    it("applies for another day right away once invited, without asking for accommodation", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        const user = userEvent.setup();
        const invitedDay = makeCompetition({ id: 99, own_application: { id: 9, status: 2, can_cancel: false } });
        const invitedEvent = { ...event, competitions: [invitedDay, competition] };
        renderAt(<CompetitionDetail competition={competition} event={invitedEvent} />);

        await user.click(await screen.findByRole("button", { name: /^Apply/ }));

        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        expect(api.post).toHaveBeenCalledWith("/api/applications/", { competition: competition.id, user: 7 });
    });
});

describe("OwnAccommodation", () => {
    it("tells that accommodation is available", () => {
        renderAt(<OwnAccommodation event={event} />);
        expect(screen.getByText("Accommodation available")).toBeInTheDocument();
    });

    it("shows nothing without offers", () => {
        renderAt(<OwnAccommodation event={makeEvent()} />);
        expect(screen.queryByText("Accommodation available")).not.toBeInTheDocument();
    });

    it("lets a referee selected again ask for accommodation", async () => {
        (api.post as Mock).mockResolvedValue({ data: request });
        const user = userEvent.setup();
        const selected = makeCompetition({ own_application: { id: 9, status: 1, can_cancel: false } });
        renderAt(<OwnAccommodation event={{ ...event, competitions: [selected] }} />);

        expect(screen.getByText("You haven't asked for accommodation for this event yet.")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Request accommodation" }));
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("radio", { name: "I don't need accommodation" }));
        await user.click(within(dialog).getByRole("button", { name: "Save" }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/events/1/accommodation-request/", {
                accommodation: null,
                arrival: null,
                departure: null,
                remark: "",
            }),
        );
    });

    it("offers no request once invited", () => {
        const invited = makeCompetition({ own_application: { id: 9, status: 2, can_cancel: false } });
        renderAt(<OwnAccommodation event={{ ...event, competitions: [invited] }} />);
        expect(screen.queryByRole("button", { name: "Request accommodation" })).not.toBeInTheDocument();
        expect(screen.queryByText("Accommodation available")).not.toBeInTheDocument();
    });

    it("offers no request for a withdrawn application", () => {
        const withdrawn = makeCompetition({ own_application: { id: 9, status: -2, can_cancel: false } });
        renderAt(<OwnAccommodation event={{ ...event, competitions: [withdrawn] }} />);
        expect(screen.getByText("Accommodation available")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Request accommodation" })).not.toBeInTheDocument();
    });

    it("changes the own request", async () => {
        (api.patch as Mock).mockResolvedValue({ data: request });
        const user = userEvent.setup();
        renderAt(<OwnAccommodation event={{ ...event, own_accommodation_request: request }} />);

        expect(screen.getByText("Your accommodation: Hotel Bern")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Change" }));
        const dialog = await screen.findByRole("dialog");
        expect(within(dialog).getByRole("radio", { name: /Hotel Bern/ })).toBeChecked();
        await user.click(within(dialog).getByRole("radio", { name: "I don't need accommodation" }));
        await user.click(within(dialog).getByRole("button", { name: "Save" }));

        await waitFor(() =>
            expect(api.patch).toHaveBeenCalledWith("/api/accommodation-requests/4/", {
                accommodation: null,
                arrival: null,
                departure: null,
                remark: "",
            }),
        );
    });

    it("can't be changed once invited", () => {
        const locked = { ...request, can_edit: false };
        renderAt(<OwnAccommodation event={{ ...event, own_accommodation_request: locked }} />);
        expect(screen.queryByRole("button", { name: "Change" })).not.toBeInTheDocument();
    });
});

describe("BookingList", () => {
    it("lists the requests and e-mails them", async () => {
        (api.post as Mock).mockResolvedValue({ data: { recipients: ["hotel@example.ch"] } });
        const user = userEvent.setup();
        renderAt(<BookingList event={1} />);

        await user.click(screen.getByRole("button", { name: "Accommodation requests" }));
        const row = (await screen.findByRole("rowheader", { name: "Jane Roe" })).closest("tr") as HTMLElement;
        expect(within(row).getByText("Vegetarian")).toBeInTheDocument();
        await expectNoAxeViolations(document.body);

        await user.click(screen.getByRole("button", { name: /Send by e-mail/ }));
        const dialog = await screen.findByRole("dialog", { name: "Send the accommodation requests" });
        await user.click(within(dialog).getByRole("button", { name: /^Send$/ }));
        expect(within(dialog).getByText("Add at least one recipient.")).toBeInTheDocument();

        await user.type(within(dialog).getByRole("textbox", { name: /e-mail address/ }), "hotel@example.ch");
        await user.click(within(dialog).getByRole("button", { name: "Add address" }));
        await user.click(within(dialog).getByRole("button", { name: /^Send$/ }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/events/1/accommodation-requests/email/", {
                users: [],
                emails: ["hotel@example.ch"],
                message: "",
            }),
        );
        expect(
            await screen.findByText("The accommodation requests are being sent to 1 recipient."),
        ).toBeInTheDocument();
    });
});

describe("in another time zone", () => {
    afterEach(() => {
        vi.unstubAllEnvs();
    });

    it.each(["UTC", "America/Los_Angeles", "Pacific/Kiritimati"])(
        "shows the days of the offer and the stay as entered (%s)",
        async (timeZone) => {
            // Node reads the time zone from TZ whenever it changes.
            vi.stubEnv("TZ", timeZone);
            const user = userEvent.setup();
            renderAt(<CompetitionDetail competition={competition} event={event} />);

            await user.click(await screen.findByRole("button", { name: /^Apply/ }));
            const dialog = await screen.findByRole("dialog");
            expect(
                within(dialog).getByText(/Earliest check-in: 30 Nov 2030, 14:00 · latest check-out: 2 Dec 2030, 11:00/),
            ).toBeInTheDocument();
            await user.click(within(dialog).getByRole("radio", { name: /Hotel Bern/ }));
            expect(within(dialog).getByLabelText("Arrival day")).toHaveValue("2030-11-30");
            expect(within(dialog).getByLabelText("Departure day")).toHaveValue("2030-12-02");
        },
    );
});
