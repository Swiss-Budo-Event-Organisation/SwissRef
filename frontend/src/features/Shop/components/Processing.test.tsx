import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";
import { renderWithProviders } from "../../../test/utils";
import { Order, OrderLine } from "../utils/Orders";
import EventCollection from "./EventCollection";
import OrderList from "./OrderList";
import ProcessOrders from "./ProcessOrders";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

vi.mock("../../../lib/download", () => ({ downloadFile: vi.fn() }));

function line(id: number, name: string, amounts: Partial<OrderLine> = {}): OrderLine {
    return {
        id,
        name,
        name_de: "",
        name_fr: "",
        size: "",
        price: "10.00",
        personalisation: "",
        quantity: 1,
        cancelled: 0,
        handed_over: 0,
        reserved: 0,
        ...amounts,
    };
}

function order(status: Order["status"], lines: OrderLine[]): Order {
    return { id: 7, status, remark: "", cancel_reason: "", event: null, created: "2026-12-30", total: "10.00", lines };
}

const refused = {
    isAxiosError: true,
    response: { status: 400, data: { detail: "This order can no longer be changed." } },
};

function show(ui: React.ReactNode, shown: Order, point: object | null = null) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url.startsWith("/api/shop/orders/")) return { next: null, results: [shown] };
        if (url.startsWith("/api/shop/manage/orders/")) return [{ ...shown, user_name: "Nina" }];
        if (url.startsWith("/api/shop/collection-events/")) return [];
        if (url === "/api/shop/events/4/collection/") return { point };
        return { permissions: ["shop.change_order"] };
    });
    renderWithProviders(ui, { user: 5, toasts: true });
    return userEvent.setup();
}

beforeEach(() => {
    vi.clearAllMocks();
    (api.post as Mock).mockResolvedValue({ data: {} });
});

describe("handing over", () => {
    const ready = order("in_progress", [line(71, "Shirt", { quantity: 3, reserved: 2 }), line(72, "Tie")]);

    it("hands over the ready pieces of one line, or all of them", async () => {
        const user = show(<ProcessOrders />, ready);
        await user.click(await screen.findByRole("button", { name: "Hand over Shirt" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/manage/orders/7/handover/", {
            lines: [{ id: 71, quantity: 2 }],
        });
        expect(screen.queryByRole("button", { name: "Hand over Tie" })).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Hand over all ready" }));
        expect((api.post as Mock).mock.lastCall?.[0]).toBe("/api/shop/manage/orders/7/handover/");
        expect((api.post as Mock).mock.lastCall?.[1]?.lines).toBeUndefined();
    });

    it("says why the server refused", async () => {
        (api.post as Mock).mockRejectedValue(refused);
        const user = show(<ProcessOrders />, ready);
        await user.click(await screen.findByRole("button", { name: "Hand over all ready" }));
        expect(await screen.findByText("This order can no longer be changed.")).toBeInTheDocument();
    });
});

describe("cancelling one's own order", () => {
    const placed = order("placed", [line(71, "Shirt")]);

    it("asks before cancelling, and keeps the order if told to", async () => {
        const user = show(<OrderList />, placed);
        await user.click(await screen.findByRole("button", { name: "Cancel order" }));
        await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Keep" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.post).not.toHaveBeenCalled();
    });

    it("cancels a single piece after asking, and says why it failed", async () => {
        (api.post as Mock).mockRejectedValue(refused);
        const user = show(<OrderList />, placed);
        await user.click(await screen.findByRole("button", { name: "Cancel Shirt" }));
        await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel item" }));
        expect(api.post).toHaveBeenCalledWith("/api/shop/orders/7/cancel/", { lines: [{ id: 71, quantity: 1 }] });
        expect(await screen.findByText("This order can no longer be changed.")).toBeInTheDocument();
    });
});

describe("the packing list", () => {
    it("says when it cannot be downloaded", async () => {
        (downloadFile as Mock).mockRejectedValue(new Error("no"));
        const user = show(<EventCollection event={4} />, order("placed", []), { order_until: null });
        await user.click(await screen.findByRole("button", { name: "Packing list (PDF)" }));
        expect(downloadFile).toHaveBeenCalled();
        expect(await screen.findByRole("alert")).toBeInTheDocument();
    });
});
