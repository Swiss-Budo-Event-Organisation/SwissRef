import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { renderWithProviders } from "../../../test/utils";
import type { ExpenseRowType } from "../utils/Expenses";
import ExpenseSheet from "./ExpenseSheet";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const SHEET = "/api/events/1/expenses/";
const LOG = "/api/events/1/expenses/log/?limit=50";

function row(overrides: Partial<ExpenseRowType> = {}): ExpenseRowType {
    return {
        referee: 7,
        name: "Anna Arm",
        role: "referee",
        on_form: true,
        present_days: [3],
        iban_missing: false,
        travel: "10.00",
        meals: null,
        accommodation: null,
        days: {},
        status: "draft",
        locked_fields: [],
        iban_requested: false,
        total: "10.00",
        ...overrides,
    };
}

function sheetOf(...rows: ExpenseRowType[]) {
    return {
        event: 1,
        competitions: [{ id: 3, start: "2030-12-01T09:00:00+01:00" }],
        rows,
        split: null,
        total: "10.00",
        share: "10.00",
        rounding: "0.00",
    };
}

function refusal(status: number, data: unknown) {
    return Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, response: { status, data } });
}

let responses: Record<string, unknown>;

beforeEach(() => {
    vi.clearAllMocks();
    responses = { [SHEET]: sheetOf(row()), [LOG]: { results: [] } };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        const value = responses[url];
        if (value instanceof Error) throw value;
        return value;
    });
});

async function open() {
    const user = userEvent.setup();
    renderWithProviders(<ExpenseSheet event={1} onHide={() => {}} />, { toasts: true });
    await screen.findByRole("dialog", { name: "Expenses" });
    return user;
}

describe("ExpenseSheet steps", () => {
    it.each([
        ["referee_changed", "Confirm", "confirm", "confirmed", "Confirmed"],
        ["confirmed", "Reopen", "reopen", "draft", "Draft"],
    ] as const)("handles a row that is %s", async (status, button, step, next, badge) => {
        responses[SHEET] = sheetOf(row({ status }));
        (api.post as Mock).mockResolvedValue({ data: sheetOf(row({ status: next })) });
        const user = await open();
        await user.click(await screen.findByRole("button", { name: button }));
        // Only the URL: what is sent along is not what this test is about.
        expect((api.post as Mock).mock.calls[0][0]).toBe(`/api/events/1/expenses/7/${step}/`);
        expect(await screen.findByText(badge)).toBeInTheDocument();
    });

    it("shows why a step was refused", async () => {
        responses[SHEET] = sheetOf(row({ status: "referee_changed" }));
        (api.post as Mock).mockRejectedValue(refusal(400, { detail: "Nothing to confirm." }));
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "Confirm" }));
        expect(await screen.findByText("Nothing to confirm.")).toBeInTheDocument();
    });

    it("shows why saving was refused and keeps the entries", async () => {
        (api.put as Mock).mockRejectedValue(new Error("Network error"));
        const user = await open();
        const meals = await screen.findByRole("textbox", { name: "Anna Arm: Meals" });
        await user.type(meals, "5");
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(await screen.findByText("The expenses could not be saved. Please try again.")).toBeInTheDocument();
        expect(meals).toHaveValue("5");
    });

    it.each([
        ["1", false],
        ["100", false],
        ["x", false],
        ["2", true],
        ["99", true],
    ])("accepts the split %s: %s", async (split, accepted) => {
        const user = await open();
        await user.type(await screen.findByRole("textbox", { name: "Split" }), split);
        const save = screen.getByRole("button", { name: "Save" });
        if (accepted) expect(save).toBeEnabled();
        else expect(save).toBeDisabled();
    });

    it("offers to try again when the expenses can't be loaded", async () => {
        responses[SHEET] = new Error("Network error");
        const user = await open();
        expect(await screen.findByText("The expenses could not be loaded.")).toBeInTheDocument();
        responses[SHEET] = sheetOf(row());
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByRole("textbox", { name: "Anna Arm: Travel" })).toHaveValue("10.00");
    });

    it("says when nobody is on the form", async () => {
        responses[SHEET] = sheetOf();
        await open();
        expect(await screen.findByText(/Nobody is on the expense form yet/)).toBeInTheDocument();
    });
});

describe("ExpenseSheet history", () => {
    it("lists who changed what", async () => {
        responses[LOG] = {
            results: [
                {
                    id: 1,
                    created: "2030-12-02T10:00:00+01:00",
                    action: "update",
                    action_display: "changed",
                    actor: null,
                    target: { repr: "Anna Arm" },
                    changes: [{ field: "travel", label: "Travel", old: null, new: "10.00" }],
                },
            ],
        };
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "History" }));
        const entry = await screen.findByRole("listitem");
        expect(entry).toHaveTextContent("System: changed Anna Arm");
        expect(entry).toHaveTextContent("Travel: – → 10.00");
    });

    it("says when there are no entries", async () => {
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "History" }));
        expect(await screen.findByText("No entries yet.")).toBeInTheDocument();
    });

    it("offers to try again when the history can't be loaded", async () => {
        responses[LOG] = new Error("Network error");
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "History" }));
        expect(await screen.findByText("The history could not be loaded.")).toBeInTheDocument();
        responses[LOG] = { results: [] };
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText("No entries yet.")).toBeInTheDocument();
    });
});

describe("ExpenseSheet request for confirmation", () => {
    async function openRequest() {
        const user = await open();
        await screen.findByRole("table");
        await user.click(screen.getByRole("button", { name: "Send" }));
        const modal = await screen.findByRole("dialog", { name: "Send to the referees" });
        return { user, modal: within(modal) };
    }

    it("asks only the referees with saved rows, with the locked columns", async () => {
        responses[SHEET] = sheetOf(row(), row({ referee: 8, name: "Ben Bein", status: null }));
        (api.post as Mock).mockResolvedValue({ data: sheetOf(row({ status: "requested" })) });
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "Lock Travel for the referees" }));
        await user.click(screen.getByRole("button", { name: "Send" }));
        const modal = within(await screen.findByRole("dialog", { name: "Send to the referees" }));
        expect(modal.getByText("They cannot change: Travel.")).toBeInTheDocument();
        await user.click(modal.getByRole("button", { name: "Send to referees" }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/events/1/expenses/request/", {
                all: false,
                referees: [7],
                locked_fields: ["travel"],
                ask_iban: false,
            }),
        );
        expect(api.put).not.toHaveBeenCalled();
        expect(await screen.findByText("1 referee was asked.")).toBeInTheDocument();
    });

    it("has nobody to ask before anything is saved", async () => {
        responses[SHEET] = sheetOf(row({ status: null }));
        const { modal } = await openRequest();
        expect(modal.getByText(/no saved expenses to confirm yet/)).toBeInTheDocument();
        expect(modal.getByRole("button", { name: "Send to referees" })).toBeDisabled();
    });

    it("stays open with the reason when the request is refused", async () => {
        (api.post as Mock).mockRejectedValue(refusal(400, { detail: "The event is over." }));
        const { user, modal } = await openRequest();
        await user.click(modal.getByRole("button", { name: "Send to referees" }));
        expect(await modal.findByText("The event is over.")).toBeInTheDocument();
        expect(modal.getByRole("button", { name: "Send to referees" })).toBeEnabled();
    });
});
