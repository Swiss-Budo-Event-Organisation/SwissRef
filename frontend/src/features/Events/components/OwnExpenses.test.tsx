import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { logInAs, renderWithProviders } from "../../../test/utils";
import { queryKeys } from "../../../lib/queryKeys";
import OwnExpenses from "./OwnExpenses";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const row = {
    event: 1,
    competitions: [
        { id: 3, start: "2030-11-30T09:00:00+01:00" },
        { id: 4, start: "2030-12-01T09:00:00+01:00" },
    ],
    referee: 7,
    name: "Anna Arm",
    role: "referee",
    on_form: true,
    present_days: [3],
    iban_missing: true,
    travel: "10.00",
    meals: "5.00",
    accommodation: null,
    days: { "3": "20.00" },
    status: "requested",
    locked_fields: ["travel"],
    iban_requested: true,
    total: "35.00",
};

beforeEach(() => {
    vi.clearAllMocks();
    logInAs(7);
});

function show(value: unknown) {
    (getRequest as Mock).mockImplementation(async () => {
        if (value instanceof Error) throw value;
        return value;
    });
    return renderWithProviders(<OwnExpenses event={1} />, {
        path: "/events/1/expenses",
        route: "/events/:pk/expenses",
    });
}

describe("OwnExpenses", () => {
    it("shows the amounts with the locked ones disabled and only the days present", async () => {
        show(row);
        expect(await screen.findByRole("heading", { name: /Your expenses/ })).toBeInTheDocument();
        expect(screen.getByRole("textbox", { name: "Travel" })).toBeDisabled();
        expect(screen.getByRole("textbox", { name: "Meals" })).toBeEnabled();
        expect(screen.getByRole("textbox", { name: "30 Nov 2030" })).toHaveValue("20.00");
        expect(screen.queryByRole("textbox", { name: "1 Dec 2030" })).not.toBeInTheDocument();
    });

    it("refreshes the sheet of the head referees after a change", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { ...row, status: "referee_changed", iban_requested: false } });
        const { client: queryClient } = show({ ...row, iban_missing: false, iban_requested: false });
        queryClient.setQueryData(queryKeys.eventExpenses(1), { stale: true });
        const user = userEvent.setup();
        const meals = await screen.findByRole("textbox", { name: "Meals" });
        await user.clear(meals);
        await user.type(meals, "7");
        await user.click(screen.getByRole("button", { name: "Confirm" }));
        await waitFor(() => expect(queryClient.getQueryState(queryKeys.eventExpenses(1))?.isInvalidated).toBe(true));
    });

    it("has a single confirm button and a way back to the event", async () => {
        show(row);
        await screen.findByRole("button", { name: "Confirm" });
        expect(screen.queryByRole("button", { name: /Save/ })).not.toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Back to the event" })).toHaveAttribute("href", "/events/1");
    });

    it("hides locked fields without an amount", async () => {
        show({ ...row, locked_fields: ["travel", "meals", "day:3"], travel: null, meals: "0.00" });
        await screen.findByRole("heading", { name: /Your expenses/ });
        expect(screen.queryByRole("textbox", { name: "Travel" })).not.toBeInTheDocument();
        expect(screen.queryByRole("textbox", { name: "Meals" })).not.toBeInTheDocument();
        // Empty but not locked stays; locked with an amount stays.
        expect(screen.getByRole("textbox", { name: "Accommodation" })).toBeInTheDocument();
        expect(screen.getByRole("textbox", { name: "30 Nov 2030" })).toBeDisabled();
    });

    it("sends only the unlocked fields and the IBAN when saving", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { ...row, status: "referee_changed" } });
        show(row);
        const user = userEvent.setup();
        const meals = await screen.findByRole("textbox", { name: "Meals" });
        await user.clear(meals);
        await user.type(meals, "7,5");
        await user.type(screen.getByRole("textbox", { name: "Your IBAN" }), "CH93 0076 2011 6238 5295 7");
        await user.click(screen.getByRole("button", { name: "Confirm" }));
        await waitFor(() => expect(api.patch).toHaveBeenCalled());
        expect(api.patch).toHaveBeenCalledWith("/api/events/1/expenses/mine/", {
            meals: "7.5",
            accommodation: null,
            days: [{ competition: 3, amount: "20.00" }],
            iban: "CH93 0076 2011 6238 5295 7",
        });
    });

    it("confirms unchanged amounts", async () => {
        (api.post as Mock).mockResolvedValue({ data: { ...row, status: "confirmed", iban_missing: false } });
        show({ ...row, iban_missing: false, iban_requested: false });
        const user = userEvent.setup();
        await user.click(await screen.findByRole("button", { name: "Confirm" }));
        await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/events/1/expenses/mine/confirm/"));
        expect(await screen.findByText("Your expenses are confirmed.")).toBeInTheDocument();
    });

    it("saves unsaved changes when confirming, for the head referee to confirm", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { ...row, status: "referee_changed", iban_requested: false } });
        show({ ...row, iban_missing: false, iban_requested: false });
        const user = userEvent.setup();
        const meals = await screen.findByRole("textbox", { name: "Meals" });
        await user.clear(meals);
        await user.type(meals, "7");
        await user.click(screen.getByRole("button", { name: "Confirm" }));
        await waitFor(() => expect(api.patch).toHaveBeenCalled());
        expect(api.post).not.toHaveBeenCalled();
        expect(await screen.findByText(/confirmed once the head referee confirms/)).toBeInTheDocument();
    });

    it("needs the IBAN before confirming when asked for it", async () => {
        show(row);
        await screen.findByRole("button", { name: "Confirm" });
        expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
    });

    it("waits for the head referee after a change", async () => {
        show({ ...row, status: "referee_changed", iban_requested: false });
        expect(await screen.findByText(/confirmed once the head referee confirms/)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
    });

    it("says when there is nothing to confirm", async () => {
        show(Object.assign(new Error("forbidden"), { isAxiosError: true, response: { status: 403, data: {} } }));
        expect(await screen.findByText("You have no expenses to confirm here.")).toBeInTheDocument();
    });
});
