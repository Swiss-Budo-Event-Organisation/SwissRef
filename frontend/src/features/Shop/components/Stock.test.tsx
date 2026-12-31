import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import i18n from "../../../i18n";
import { formatNumericDate, today } from "../../../lib/helper";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { StockRow } from "../utils/Stock";
import StockOverview from "./StockOverview";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

function row(id: number, extra: Partial<StockRow> = {}): StockRow {
    return {
        id,
        item: 1,
        name: "Shirt",
        name_de: "",
        name_fr: "",
        size: "M",
        active: true,
        on_hand: 5,
        reserved: 0,
        waiting: 0,
        minimum: 0,
        expected_on: null,
        state: "available",
        ...extra,
    };
}

const ROWS = [
    row(1, { size: "S", on_hand: 1, minimum: 4, expected_on: "2027-01-12" }),
    row(2),
    row(3, { size: "XL", active: false, on_hand: 0, minimum: 2 }),
    row(4, { item: 2, name: "Tie", size: "" }),
];

function answer(rows: StockRow[] = ROWS) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/shop/stock/") return rows;
        if (url === "/api/shop/made-to-order/") return [];
        if (url === "/api/shop/deliveries/") {
            return [{ id: 1, received_on: "2026-12-30", note: "Box 1", lines: [{ variant: 2, quantity: 5 }] }];
        }
        if (url === "/api/shop/corrections/") {
            return [{ id: 1, variant: 4, quantity: -1, reason: "Lost", created: "2026-12-30T10:00:00Z" }];
        }
        throw new Error(url);
    });
}

beforeEach(() => {
    vi.clearAllMocks();
    answer();
    (api.post as Mock).mockResolvedValue({ data: {} });
});

async function show() {
    const view = renderWithProviders(
        <main>
            <h1>Stock</h1>
            <StockOverview />
        </main>,
        { toasts: true },
    );
    await screen.findByRole("button", { name: "Book delivery" });
    return view;
}

describe("StockOverview", () => {
    it("lists what to restock and every size", async () => {
        const { container } = await show();
        const restock = screen.getByLabelText("To restock");
        // A size that cannot be ordered is not to be restocked.
        expect(within(restock).getAllByText(/Shirt|Tie/)).toHaveLength(1);
        expect(within(restock).getByText("3 missing")).toBeVisible();
        expect(within(restock).getByText("Expected on 12 Jan 2027")).toBeVisible();
        expect(screen.getAllByRole("button", { name: /^Minimum and expected date of/ })).toHaveLength(4);
        expect(screen.getByText("Cannot be ordered")).toBeVisible();
        await expectNoAxeViolations(container);
    });

    it("shows the latest bookings once opened", async () => {
        const user = userEvent.setup();
        await show();
        expect(getRequest).not.toHaveBeenCalledWith("/api/shop/deliveries/", expect.anything());
        await user.click(screen.getByRole("button", { name: "Recent bookings" }));
        expect(await screen.findByText("5 × Shirt (M)")).toBeVisible();
        expect(screen.getByText("-1 × Tie")).toBeVisible();
    });

    it("books a delivery", async () => {
        const user = userEvent.setup();
        await show();
        await user.click(screen.getByRole("button", { name: "Book delivery" }));
        const dialog = screen.getByRole("dialog");
        await user.selectOptions(within(dialog).getByLabelText("Item 1"), "1");
        await user.type(within(dialog).getByLabelText("Quantity 1"), "3");
        // A line left empty is not sent.
        await user.click(within(dialog).getByRole("button", { name: "Add item" }));
        await expectNoAxeViolations(dialog);
        await user.click(within(dialog).getByRole("button", { name: "Book" }));
        expect(api.post).toHaveBeenCalledWith("/api/shop/deliveries/", {
            received_on: today(),
            note: "",
            lines: [{ variant: 1, quantity: 3 }],
        });
        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    });

    it("corrects the stock and shows why it is refused", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockRejectedValue({
            response: { status: 400, data: { quantity: ["There is not that much in stock."] } },
        });
        await show();
        await user.click(screen.getByRole("button", { name: "Correct stock" }));
        const dialog = screen.getByRole("dialog");
        await user.selectOptions(within(dialog).getByLabelText(/^Item/), "4");
        await user.type(within(dialog).getByLabelText(/^Change/), "-9");
        await user.type(within(dialog).getByLabelText(/^Reason/), "Lost");
        await user.click(within(dialog).getByRole("button", { name: "Save" }));
        expect(api.post).toHaveBeenCalledWith("/api/shop/corrections/", { variant: 4, quantity: -9, reason: "Lost" });
        expect(await within(dialog).findByText("There is not that much in stock.")).toBeVisible();
        // The availability changes only when asked for.
        await user.click(within(dialog).getByLabelText("Availability: set the item to currently unavailable"));
        await user.click(within(dialog).getByRole("button", { name: "Save" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/corrections/", {
            variant: 4,
            quantity: -9,
            reason: "Lost",
            available: false,
        });
    });

    it("sets the minimum and the expected date", async () => {
        const user = userEvent.setup();
        (api.patch as Mock).mockResolvedValue({ data: {} });
        await show();
        await user.click(screen.getByRole("button", { name: "Minimum and expected date of Tie" }));
        const dialog = screen.getByRole("dialog");
        const minimum = within(dialog).getByLabelText("Minimum stock");
        await user.clear(minimum);
        await user.type(minimum, "6");
        await user.click(within(dialog).getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/shop/stock/4/", { minimum: 6, expected_on: null });
    });

    it("shows and takes dates in the format of the language", async () => {
        const user = userEvent.setup();
        (api.patch as Mock).mockResolvedValue({ data: {} });
        await i18n.changeLanguage("de");
        try {
            renderWithProviders(<StockOverview />);
            await user.click(await screen.findByRole("button", { name: /von Shirt \(S\)$/ }));
            const dialog = screen.getByRole("dialog");
            const date = within(dialog).getByLabelText("Erwartete Lieferung");
            expect(date).toHaveValue("12.01.2027");
            await user.clear(date);
            await user.type(date, "31.02.2027");
            await user.click(within(dialog).getByRole("button", { name: "Speichern" }));
            expect(within(dialog).getByText(`Gib das Datum als ${formatNumericDate(today())} ein.`)).toBeVisible();
            expect(api.patch).not.toHaveBeenCalled();
            await user.clear(date);
            await user.type(date, "1.3.2027");
            await user.click(within(dialog).getByRole("button", { name: "Speichern" }));
            expect(api.patch).toHaveBeenCalledWith("/api/shop/stock/1/", { minimum: 4, expected_on: "2027-03-01" });
        } finally {
            await i18n.changeLanguage("en");
        }
    });

    it("says that there is nothing to keep", async () => {
        answer([]);
        renderWithProviders(<StockOverview />);
        expect(await screen.findByText("There is nothing to keep in stock yet.")).toBeVisible();
    });

    it("books made-to-order goods for their order line", async () => {
        const user = userEvent.setup();
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/shop/stock/") return [];
            return [
                {
                    id: 8,
                    order: 3,
                    name: "Badge",
                    name_de: "",
                    name_fr: "",
                    size: "",
                    personalisation: "Ann",
                    waiting: 1,
                },
            ];
        });
        await show();
        expect(screen.getByRole("button", { name: "Export made to order (1)" })).toBeVisible();
        await user.click(screen.getByRole("button", { name: "Book delivery" }));
        const dialog = screen.getByRole("dialog");
        await user.type(await within(dialog).findByLabelText("Badge “Ann”, order 3 (1 waiting)"), "1");
        await user.click(within(dialog).getByRole("button", { name: "Book" }));
        expect(api.post).toHaveBeenCalledWith(
            "/api/shop/deliveries/",
            expect.objectContaining({ lines: [{ order_line: 8, quantity: 1 }] }),
        );
    });
});
