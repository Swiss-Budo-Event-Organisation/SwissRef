import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { renderWithProviders } from "../../../test/utils";
import ExpenseSheet from "./ExpenseSheet";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const URL = "/api/events/1/expenses/7/confirm/";

function sheet(travel: string, status = "referee_changed") {
    return {
        event: 1,
        competitions: [{ id: 3, start: "2030-12-01T09:00:00+01:00" }],
        rows: [
            {
                referee: 7,
                name: "Anna Arm",
                role: "referee",
                on_form: true,
                present_days: [3],
                iban_missing: false,
                travel,
                meals: null,
                accommodation: null,
                days: { "3": "20.00" },
                status,
                locked_fields: [],
                iban_requested: false,
                total: travel,
            },
        ],
        split: null,
        total: travel,
        share: travel,
        rounding: "0.00",
    };
}

const seen = (travel: string) => ({
    travel,
    meals: null,
    accommodation: null,
    days: [{ competition: 3, amount: "20.00" }],
});

beforeEach(() => vi.clearAllMocks());

describe("ExpenseSheet confirmation of a referee's change", () => {
    it("sends the amounts shown and loads the new ones when they are out of date", async () => {
        let saved = sheet("10.00");
        (getRequest as Mock).mockImplementation(async () => saved);
        (api.post as Mock).mockImplementationOnce(async () => {
            saved = sheet("99.00");
            throw Object.assign(new Error("HTTP 409"), {
                isAxiosError: true,
                response: { status: 409, data: { detail: "Outdated." } },
            });
        });
        (api.post as Mock).mockResolvedValue({ data: sheet("99.00", "confirmed") });
        const user = userEvent.setup();
        renderWithProviders(<ExpenseSheet event={1} onHide={() => {}} />);
        // An unsaved entry would hide the new amounts, so it is dropped.
        await user.type(await screen.findByRole("textbox", { name: "Anna Arm: Meals" }), "5");
        await user.click(screen.getByRole("button", { name: "Confirm" }));

        expect(api.post).toHaveBeenLastCalledWith(URL, seen("10.00"));
        expect(await screen.findByText(/amounts were changed in the meantime/)).toBeInTheDocument();
        expect(screen.getByRole("textbox", { name: "Anna Arm: Travel" })).toHaveValue("99.00");
        expect(screen.getByRole("textbox", { name: "Anna Arm: Meals" })).toHaveValue("");
        expect(screen.queryByText("Outdated.")).not.toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Confirm" }));
        expect(api.post).toHaveBeenLastCalledWith(URL, seen("99.00"));
        expect(await screen.findByText("Confirmed")).toBeInTheDocument();
        expect(screen.queryByText(/amounts were changed in the meantime/)).not.toBeInTheDocument();
    });
});
