import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { renderWithProviders } from "../../../test/utils";
import { EditableEventType } from "../utils/EventForm";
import { makeCompetition, makeLocation } from "../../../test/factories";
import EventForm from "./EventForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const event: EditableEventType = {
    id: 1,
    name: "Swiss Open",
    info: "",
    location: 1,
    status: 1,
    competitions: [makeCompetition()],
    accommodations: [
        {
            id: 6,
            name: "Hotel Bern",
            type: 2,
            start: null,
            end: null,
            info: "",
            address: { street: "Lake Street", house_number: "1", area_code: "3000", city: "Bern", country: "" },
        },
    ],
};

let responses: Record<string, unknown>;

beforeEach(() => {
    vi.clearAllMocks();
    responses = {
        "/api/locations/": [makeLocation()],
        "/api/categories/": [{ id: 1, name: "National", parent: null }],
        "/api/referees/": [{ id: 7, user: 7, name: "John Doe" }],
        "/api/licenses/": [
            { id: 1, name: "Regional" },
            { id: 2, name: "National B" },
        ],
        "/api/address/5/": { street: "Main Street", house_number: "1", area_code: "3000", city: "Bern", country: "" },
        "/api/user/7/": { id: 7, username: "john", first_name: "John", last_name: "Doe", permissions: [] },
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        const value = responses[url];
        if (value instanceof Error) throw value;
        return value;
    });
});

function renderForm(edited?: EditableEventType) {
    const user = userEvent.setup();
    renderWithProviders(
        <main>
            <EventForm event={edited} />
        </main>,
        { path: "/events/1/edit", toasts: true },
    );
    return user;
}

function refuseSave(status: number, data: unknown) {
    const error = Object.assign(new Error(`HTTP ${status}`), {
        isAxiosError: true,
        response: { status, data },
    });
    for (const method of [api.put, api.patch, api.post]) (method as Mock).mockRejectedValue(error);
}

async function save(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "Save" }));
}

describe("EventForm saving", () => {
    it("shows the server's errors at the fields", async () => {
        refuseSave(400, { name: ["An event of this name exists."] });
        const user = renderForm(event);
        await save(user);
        expect((await screen.findAllByText(/An event of this name exists\./)).length).toBeGreaterThan(0);
        expect(screen.getByLabelText(/^Name/, { selector: "#event-name" })).toHaveAttribute("aria-invalid", "true");
    });

    it.each([
        [403, { detail: "Only invitors may do this." }, "Only invitors may do this."],
        [403, {}, "You may not edit this event."],
        [500, {}, "The event could not be saved. Please try again."],
    ])("explains a refusal with status %i", async (status, data, message) => {
        refuseSave(status, data);
        const user = renderForm(event);
        await save(user);
        expect(await screen.findByText(message)).toBeInTheDocument();
    });

    it("says when the form can't be loaded", async () => {
        responses["/api/categories/"] = new Error("Network error");
        renderForm();
        expect(await screen.findByText("The form could not be loaded. Please reload the page.")).toBeInTheDocument();
    });
});

describe("EventForm accommodation", () => {
    it("removes a new accommodation right away", async () => {
        const user = renderForm();
        await user.click(await screen.findByRole("button", { name: "Add accommodation" }));
        const card = screen.getByRole("region", { name: "Accommodation 1" });
        await user.type(within(card).getByLabelText(/^Name/), "Hostel");
        await user.click(screen.getByRole("button", { name: "Remove Hostel" }));
        expect(screen.queryByRole("region", { name: "Hostel" })).not.toBeInTheDocument();
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("asks before removing a saved accommodation", async () => {
        const user = renderForm(event);
        await user.click(await screen.findByRole("button", { name: "Remove Hotel Bern" }));
        let dialog = await screen.findByRole("dialog", { name: "Remove Hotel Bern?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(screen.getByRole("region", { name: "Hotel Bern" })).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Remove Hotel Bern" }));
        dialog = await screen.findByRole("dialog", { name: "Remove Hotel Bern?" });
        await user.click(within(dialog).getByRole("button", { name: "Remove" }));
        await waitFor(() => expect(screen.queryByRole("region", { name: "Hotel Bern" })).not.toBeInTheDocument());
    });
});
