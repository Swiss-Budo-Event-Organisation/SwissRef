import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";
import { renderWithProviders } from "../../../test/utils";
import { due, Invoice } from "../utils/Invoices";
import Invoices from "./Invoices";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

vi.mock("../../../lib/download", () => ({ downloadFile: vi.fn() }));

function invoice(id: number, total: string, amount = "0.00"): Invoice {
    return {
        id,
        number: id,
        user_name: "Lea",
        ordered: "2026-12-31T10:00:00Z",
        total,
        amount,
        reference: "",
        lines: [],
        step: "",
        send_error: "",
        send_status: null,
        can_send: false,
        new_contact: false,
    };
}

const LISTED = [invoice(1, "40.00"), invoice(2, "10.00", "30.00"), invoice(3, "5.00", "5.00")];

beforeEach(() => {
    vi.clearAllMocks();
    (api.post as Mock).mockResolvedValue({ data: {} });
    (downloadFile as Mock).mockResolvedValue(undefined);
});

function show(permissions = ["shop.view_invoice", "shop.change_invoice"], listed = LISTED) {
    (getRequest as Mock).mockImplementation(async (url: string) =>
        url.startsWith("/api/shop/invoices/") ? listed : { permissions },
    );
    renderWithProviders(<Invoices />, { user: 5, toasts: true });
    return userEvent.setup();
}

describe("marking all invoices", () => {
    it("asks first, then sends the open ones with the totals shown", async () => {
        const user = show();
        await user.click(await screen.findByRole("button", { name: "Mark all as done" }));
        let dialog = screen.getByRole("dialog");
        expect(dialog).toHaveTextContent("Mark 2 orders as invoiced or credited?");
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.post).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Mark all as done" }));
        dialog = screen.getByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Mark all as done" }));
        expect(api.post).toHaveBeenCalledWith("/api/shop/invoices/mark/", {
            invoices: [
                { id: 1, total: "40.00" },
                { id: 2, total: "10.00" },
            ],
        });
        expect(await screen.findByText("Marked.")).toBeInTheDocument();
    });

    it("says why the server refused", async () => {
        (api.post as Mock).mockRejectedValue({
            isAxiosError: true,
            response: { status: 400, data: { detail: "An order has changed meanwhile. Check the amounts." } },
        });
        const user = show();
        await user.type((await screen.findAllByLabelText("Invoice number (optional)"))[0], " R-1 ");
        await user.click(screen.getByRole("button", { name: "Mark invoiced" }));
        expect(await screen.findByText("An order has changed meanwhile. Check the amounts.")).toBeInTheDocument();
        expect(api.post).toHaveBeenCalledWith("/api/shop/invoices/mark/", {
            invoices: [{ id: 1, total: "40.00", reference: "R-1" }],
        });
    });
});

describe("the invoices", () => {
    it("shows no way to mark to those who may only look", async () => {
        show(["shop.view_invoice"]);
        expect(await screen.findByText(/To credit/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /Mark/ })).not.toBeInTheDocument();
        expect(screen.queryByLabelText("Invoice number (optional)")).not.toBeInTheDocument();
    });

    it("loads the done ones too when asked", async () => {
        const user = show();
        await user.click(await screen.findByRole("checkbox", { name: "Show done ones too" }));
        await waitFor(() => expect(getRequest).toHaveBeenCalledWith("/api/shop/invoices/?all=1", expect.anything()));
    });

    it("downloads the export and says when that fails", async () => {
        const user = show();
        const button = await screen.findByRole("button", { name: "Export open (XLSX)" });
        await waitFor(() => expect(button).toBeEnabled());
        await user.click(button);
        expect(downloadFile).toHaveBeenCalledWith("/api/shop/invoices/export/", "invoices.xlsx");
        (downloadFile as Mock).mockRejectedValue(new Error("no"));
        await user.click(button);
        expect(await screen.findByRole("alert")).toBeInTheDocument();
    });

    it("has nothing to export when everything is done", async () => {
        show(undefined, [invoice(3, "5.00", "5.00")]);
        expect(await screen.findByText("Invoiced")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Export open (XLSX)" })).toBeDisabled();
        expect(screen.queryByRole("button", { name: /Mark/ })).not.toBeInTheDocument();
    });

    it("works out what is left to the centime", () => {
        expect(due(invoice(1, "0.30", "0.10"))).toBe(0.2);
        expect(due(invoice(1, "19.99", "20.00"))).toBe(-0.01);
        expect(due(invoice(1, "1.10", "1.10"))).toBe(0);
    });
});
