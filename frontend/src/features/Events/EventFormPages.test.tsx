import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../lib/api";
import { competition, logIn, mockAppRequests, renderApp, responses } from "../../test/app";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

beforeEach(mockAppRequests);

describe("the event creation and edit pages", () => {
    it("creates an event with several competition days", async () => {
        (api.post as Mock).mockResolvedValue({ data: { id: 1, name: "Swiss Open" } });
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();
        expect(await screen.findByRole("heading", { name: "New event" })).toBeInTheDocument();
        expect(screen.getByRole("heading", { level: 2, name: "Event" })).toBeInTheDocument();

        await user.type(screen.getByLabelText(/^Name/), "Swiss Open");
        await user.selectOptions(screen.getByRole("combobox", { name: "Venue" }), "Dojo Bern");

        const day1 = within(screen.getByRole("region", { name: "Day 1" }));
        fireEvent.change(day1.getByLabelText(/^Date/), { target: { value: "2030-12-01" } });
        await user.click(day1.getByLabelText(/^Categories/));
        await user.type(screen.getByLabelText("Search categories"), "reg");
        expect(screen.queryByRole("option", { name: "National" })).not.toBeInTheDocument();
        await user.clear(screen.getByLabelText("Search categories"));
        const national = screen.getByRole("option", { name: "National" });
        expect(national).toHaveAttribute("aria-selected", "false");
        await user.click(national);
        expect(national).toHaveAttribute("aria-selected", "true");
        expect(national.querySelector(".bi-check-lg")).not.toHaveClass("invisible");
        expect(day1.getByLabelText(/^Categories/)).toHaveTextContent("National");
        await user.click(day1.getByRole("button", { name: "Now" }));
        expect(day1.getByLabelText("Registration opens")).not.toHaveValue("");
        await user.selectOptions(day1.getByLabelText(/^Invited by/), "John Doe");
        await user.selectOptions(day1.getByLabelText(/^Minimum license/), "Regional");
        expect(day1.getByLabelText(/^Desired license/)).toHaveValue("1");
        await user.selectOptions(day1.getByLabelText(/^Desired license/), "National B");
        await user.type(day1.getByLabelText("Referees needed"), "12");
        expect(day1.getByText(/Sunday \(1 Dec\)/)).toBeInTheDocument();

        await user.click(day1.getByRole("button", { name: /Copy to next day/ }));
        const day2 = within(screen.getByRole("region", { name: "Day 2" }));
        expect(day2.getByLabelText(/^Date/)).toHaveValue("2030-12-02");
        await user.clear(day2.getByLabelText("Referees needed"));
        await user.type(day2.getByLabelText("Referees needed"), "8");

        await user.click(screen.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(window.location.pathname).toBe("/events/1"));
        expect(api.post).toHaveBeenCalledTimes(1);
        const [url, payload] = (api.post as Mock).mock.calls[0];
        expect(url).toBe("/api/events/create/");
        expect(payload).toMatchObject({ name: "Swiss Open", location: 1 });
        expect(payload.competitions).toEqual([
            expect.objectContaining({
                start: "2030-12-01T09:00",
                duration: "08:00:00",
                category: [1],
                invitor: 7,
                minimum_level: 1,
                desired_level: 2,
                referees: 12,
            }),
            expect.objectContaining({ start: "2030-12-02T09:00", category: [1], referees: 8 }),
        ]);
    });

    it("creates an event as a preview", async () => {
        (api.post as Mock).mockResolvedValue({ data: { id: 1, name: "Swiss Open" } });
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();

        const statusSelect = await screen.findByRole("combobox", { name: "Status" });
        expect(statusSelect).toHaveValue("0");
        expect(
            within(statusSelect)
                .getAllByRole("option")
                .map((o) => o.textContent),
        ).toEqual(["Active", "Hidden", "Preview"]);
        await user.selectOptions(statusSelect, "Preview");
        await user.type(screen.getByLabelText(/^Name/), "Swiss Open");
        await user.selectOptions(screen.getByRole("combobox", { name: "Venue" }), "Dojo Bern");
        const day1 = within(screen.getByRole("region", { name: "Day 1" }));
        fireEvent.change(day1.getByLabelText(/^Date/), { target: { value: "2030-12-01" } });
        await user.click(day1.getByLabelText(/^Categories/));
        await user.click(screen.getByRole("option", { name: "National" }));
        await user.selectOptions(day1.getByLabelText(/^Invited by/), "John Doe");
        await user.selectOptions(day1.getByLabelText(/^Desired license/), "National B");
        await user.type(day1.getByLabelText("Referees needed"), "0");

        await user.click(screen.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(api.post).toHaveBeenCalledTimes(1));
        const [, payload] = (api.post as Mock).mock.calls[0];
        expect(payload).toMatchObject({ status: 2 });
        expect(payload.competitions[0]).toMatchObject({ referees: 0 });
    });

    it("cancels the creation", async () => {
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();
        await user.click(await screen.findByRole("link", { name: "Cancel" }));
        expect(await screen.findByRole("heading", { name: "Upcoming events" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/events");
    });

    it("creates an event and continues on its edit page", async () => {
        (api.post as Mock).mockResolvedValue({ data: { id: 1, name: "Swiss Open" } });
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();
        await user.type(await screen.findByLabelText(/^Name/), "Swiss Open");
        await user.selectOptions(screen.getByRole("combobox", { name: "Venue" }), "Dojo Bern");
        const day1 = within(screen.getByRole("region", { name: "Day 1" }));
        fireEvent.change(day1.getByLabelText(/^Date/), { target: { value: "2030-12-01" } });
        await user.click(day1.getByLabelText(/^Categories/));
        await user.type(screen.getByLabelText("Search categories"), "national{Enter}");
        await user.selectOptions(day1.getByLabelText(/^Invited by/), "John Doe");
        await user.selectOptions(day1.getByLabelText(/^Desired license/), "National B");

        await user.click(screen.getByRole("button", { name: "Save and continue editing" }));

        expect(await screen.findByRole("heading", { name: "Edit Swiss Open" })).toBeInTheDocument();
        expect(window.location.pathname).toBe("/events/1/edit");
    });

    it("highlights missing fields instead of submitting", async () => {
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();
        await user.click(await screen.findByRole("button", { name: "Add competition day" }));
        expect(screen.getByRole("region", { name: "Day 2" })).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Remove Day 2" }));
        expect(screen.queryByRole("region", { name: "Day 2" })).not.toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Save" }));

        const summary = (await screen.findByText(/^Please correct these \d+ fields/)).closest(".alert") as HTMLElement;
        // The summary takes the focus and leads to each field.
        expect(summary).toHaveFocus();
        expect(screen.getByLabelText(/^Name/)).toHaveClass("is-invalid");
        expect(screen.getByLabelText(/^Name/)).toHaveAttribute("aria-invalid", "true");
        expect(screen.getByText("Choose at least one category.")).toBeInTheDocument();
        await user.click(within(summary).getByRole("button", { name: /^Name:/ }));
        expect(screen.getByLabelText(/^Name/)).toHaveFocus();
        expect(api.post).not.toHaveBeenCalled();
    });

    it("refuses the event creation page without the permission", async () => {
        const getUser7 = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) =>
            url === "/api/user/7/" ? { ...(responses[url] as object), permissions: [] } : getUser7(url, signal),
        );
        logIn();
        renderApp("/events/new");
        expect(await screen.findByText(/don't have the permission to create events/)).toBeInTheDocument();
        // The page keeps its title, but not the form.
        expect(screen.getByRole("heading", { level: 1, name: "New event" })).toBeInTheDocument();
        expect(screen.queryByLabelText(/^Name/)).not.toBeInTheDocument();
        await userEvent.setup().click(screen.getByRole("button", { name: "Events" }));
        expect(await screen.findByRole("link", { name: "Past" })).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "New" })).not.toBeInTheDocument();
    });

    it("asks for a new location when none exist yet", async () => {
        const getLocations = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) =>
            url === "/api/locations/" ? [] : getLocations(url, signal),
        );
        logIn();
        renderApp("/events/new");
        expect(await screen.findByLabelText("New location")).toBeChecked();
        expect(screen.getByLabelText("Existing location")).toBeDisabled();
        expect(screen.getByLabelText(/^Venue name/)).toBeInTheDocument();
    });

    it("shows errors returned by the server", async () => {
        (api.post as Mock).mockRejectedValue(
            Object.assign(new Error("Bad Request"), {
                isAxiosError: true,
                response: { status: 400, data: { competitions: { 0: { invitor: ["Invalid referee."] } } } },
            }),
        );
        logIn();
        renderApp("/events/new");
        const user = userEvent.setup();
        await user.click(await screen.findByLabelText("New location"));
        await user.type(screen.getByLabelText(/^Name/), "Zurich Cup");
        await user.type(screen.getByLabelText(/^Venue name/), "Hall Zurich");
        await user.type(screen.getByLabelText(/^Street/), "Hallenstrasse");
        await user.type(screen.getByLabelText(/^City/), "Zurich");
        const day1 = within(screen.getByRole("region", { name: "Day 1" }));
        fireEvent.change(day1.getByLabelText(/^Date/), { target: { value: "2030-12-01" } });
        await user.click(day1.getByLabelText(/^Categories/));
        await user.type(screen.getByLabelText("Search categories"), "region{Enter}");
        expect(day1.getByLabelText(/^Categories/)).toHaveTextContent("Region 1");
        expect(window.location.pathname).toBe("/events/new");
        await user.selectOptions(day1.getByLabelText(/^Invited by/), "Jane Roe");
        await user.selectOptions(day1.getByLabelText(/^Minimum license/), "Regional");

        await user.click(screen.getByRole("button", { name: "Save" }));

        expect(await screen.findByText("Invalid referee.")).toBeInTheDocument();
        const [, payload] = (api.post as Mock).mock.calls[0];
        expect(payload.new_location).toMatchObject({ name: "Hall Zurich", address: { city: "Zurich" } });
        expect(window.location.pathname).toBe("/events/new");
    });

    it("edits an event and stays on the edit page", async () => {
        const saved = {
            id: 1,
            name: "Swiss Open 2",
            info: "",
            location: 1,
            status: 0,
            competitions: [{ ...competition, info: "Masters" }],
        };
        (api.put as Mock).mockResolvedValue({ data: saved });
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        const name = await screen.findByLabelText(/^Name/);
        expect(name).toHaveValue("Swiss Open");
        expect(screen.getByRole("combobox", { name: "Venue" })).toHaveValue("1");
        const day1 = within(screen.getByRole("region", { name: "Day 1" }));
        expect(day1.getByLabelText(/^Date/)).toHaveValue("2030-12-01");
        expect(day1.getByLabelText(/^End/)).toHaveValue("17:00");
        expect(day1.getByLabelText(/^Categories/)).toHaveTextContent("National");
        expect(day1.getByLabelText("Referees needed")).toHaveValue(12);

        await user.clear(name);
        await user.type(name, "Swiss Open 2");
        await user.click(screen.getByRole("button", { name: "Save and continue editing" }));

        await waitFor(() => expect(api.put).toHaveBeenCalledTimes(1));
        const [url, payload] = (api.put as Mock).mock.calls[0];
        expect(url).toBe("/api/events/1/edit/");
        expect(payload).toMatchObject({ name: "Swiss Open 2", location: 1 });
        expect(payload.competitions).toEqual([
            expect.objectContaining({ id: 3, start: "2030-12-01T09:00", duration: "08:00:00" }),
        ]);
        expect(await screen.findByDisplayValue("Masters")).toBeInTheDocument();
        expect(window.location.pathname).toBe("/events/1/edit");
        expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute("href", "/events/1");
    });

    it("shows the applications and adds one for any referee", async () => {
        (api.post as Mock).mockResolvedValue({ data: {} });
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        const section = within(await screen.findByRole("region", { name: /^Applications/ }));
        expect(section.getByRole("cell", { name: "Jane Roe" })).toBeInTheDocument();
        expect(section.getByRole("cell", { name: "Applied" })).toBeInTheDocument();
        const select = section.getByLabelText("Add an application");
        // Jane Roe has applied already.
        expect(within(select).queryByRole("option", { name: "Jane Roe" })).not.toBeInTheDocument();
        await user.selectOptions(select, "John Doe");
        await user.click(section.getByRole("button", { name: "Add" }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/events/1/applications/", { user: 7, competition: 3 }),
        );
        expect(await screen.findByText("John Doe was added.")).toBeInTheDocument();
    });

    it("lets admins cancel or decline but not delete an application", async () => {
        (api.patch as Mock).mockResolvedValue({ data: {} });
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        await user.click(await screen.findByRole("button", { name: "Remove the application of Jane Roe" }));
        expect(screen.getByRole("button", { name: "Set to cancelled" })).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Delete from the database" })).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Set to declined" }));
        const dialog = await screen.findByRole("dialog", { name: "Decline the application of Jane Roe?" });
        expect(api.patch).not.toHaveBeenCalled();
        await user.click(within(dialog).getByRole("button", { name: "Set to declined" }));

        await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/api/events/1/applications/9/", { status: -3 }));
        expect(await screen.findByText("The application of Jane Roe was declined.")).toBeInTheDocument();
        expect(api.delete).not.toHaveBeenCalled();
    });

    it("lets staff delete an application after confirming", async () => {
        (api.delete as Mock).mockResolvedValue({ data: null });
        const getStaff = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) =>
            url === "/api/user/7/"
                ? { ...(responses[url] as object), is_staff: true, permissions: ["competition.purge_application"] }
                : getStaff(url, signal),
        );
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();
        const toggle = await screen.findByRole("button", { name: "Remove the application of Jane Roe" });

        await user.click(toggle);
        await user.click(await screen.findByRole("button", { name: "Delete from the database" }));
        let dialog = await screen.findByRole("dialog", { name: "Delete the application?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.delete).not.toHaveBeenCalled();

        await user.click(toggle);
        await user.click(await screen.findByRole("button", { name: "Delete from the database" }));
        dialog = await screen.findByRole("dialog", { name: "Delete the application?" });
        await user.click(within(dialog).getByRole("button", { name: "Delete" }));
        await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/api/events/1/applications/9/"));
        expect(await screen.findByText("The application of Jane Roe was deleted.")).toBeInTheDocument();
    });

    it("archives an event after confirming", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { id: 1, status: -1 } });
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        await user.click(await screen.findByRole("button", { name: "Archive event" }));
        const dialog = await screen.findByRole("dialog", { name: "Archive Swiss Open?" });
        await user.click(within(dialog).getByRole("button", { name: "Archive event" }));

        await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/api/events/1/status/", { status: -1 }));
        expect(await screen.findByText("Swiss Open was archived.")).toBeInTheDocument();
        await waitFor(() => expect(window.location.pathname).toBe("/events"));
    });

    it("deletes an event after confirming", async () => {
        (api.delete as Mock).mockResolvedValue({ data: null });
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        await user.click(await screen.findByRole("button", { name: "Delete event" }));
        let dialog = await screen.findByRole("dialog", { name: "Delete Swiss Open?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.delete).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Delete event" }));
        dialog = await screen.findByRole("dialog", { name: "Delete Swiss Open?" });
        await user.click(within(dialog).getByRole("button", { name: "Delete event" }));

        await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/api/events/1/edit/"));
        expect(await screen.findByText("Swiss Open was deleted.")).toBeInTheDocument();
    });

    it("shows an archived event read only until it is reactivated", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { id: 1, status: 0 } });
        const getEdit = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) =>
            url === "/api/events/1/edit/" ? { ...(responses[url] as object), status: -1 } : getEdit(url, signal),
        );
        logIn();
        renderApp("/events/1/edit");
        const user = userEvent.setup();

        expect(await screen.findByText(/This event is archived/)).toBeInTheDocument();
        expect(screen.queryByLabelText(/^Name/)).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Reactivate" }));

        await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/api/events/1/status/", { status: 0 }));
        expect(await screen.findByText("Swiss Open is active again.")).toBeInTheDocument();
    });

    it("refuses the edit page without the permission", async () => {
        const getEdit = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) => {
            if (url === "/api/events/1/edit/") {
                throw Object.assign(new Error("Forbidden"), { isAxiosError: true, response: { status: 403 } });
            }
            return getEdit(url, signal);
        });
        logIn();
        renderApp("/events/1/edit");
        expect(await screen.findByText(/don't have the permission to edit this event/)).toBeInTheDocument();
    });
});
