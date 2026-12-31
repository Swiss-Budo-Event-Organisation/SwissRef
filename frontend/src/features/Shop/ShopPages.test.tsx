import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../lib/api";
import { logIn, renderApp, responses } from "../../test/app";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

/** Logs in John with just these permissions. Lists of the shop are empty. */
function withPermissions(...permissions: string[]) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/user/7/") return { ...(responses[url] as object), permissions };
        if (url in responses) return responses[url];
        return [];
    });
    logIn();
}

const shopRequests = () =>
    (getRequest as Mock).mock.calls.map(([url]) => String(url)).filter((url) => url.startsWith("/api/shop/"));

beforeEach(() => vi.clearAllMocks());

/** Each page with the permission it needs and what others are told. */
const PAGES: [string, string, string][] = [
    ["/shop", "shop.view_item", "You are not allowed to see the shop."],
    ["/shop/basket", "shop.add_order", "You are not allowed to order."],
    ["/shop/orders", "shop.view_order", "You are not allowed to see orders."],
    ["/shop/process", "shop.change_order", "You are not allowed to process orders."],
    ["/shop/invoices", "shop.view_invoice", "You may not see the invoices of the shop."],
    ["/shop/manage", "shop.change_item", "You are not allowed to manage the catalogue."],
    ["/shop/manage/items/new", "shop.change_item", "You are not allowed to manage the catalogue."],
    ["/shop/stock", "shop.view_delivery", "You are not allowed to see the stock."],
    ["/shop/items/1", "shop.view_item", "You are not allowed to see the shop."],
];

const ALL = [...new Set(PAGES.map(([, permission]) => permission))];

describe("the pages of the shop", () => {
    it.each(PAGES)("%s is refused without %s, and loads nothing", async (path, permission, message) => {
        withPermissions(...ALL.filter((other) => other !== permission));
        renderApp(path);
        expect(await screen.findByText(message)).toBeInTheDocument();
        expect(shopRequests()).toEqual([]);
    });

    it.each(PAGES)("%s opens with %s alone", async (path, permission, message) => {
        withPermissions(permission);
        renderApp(path);
        await waitFor(() => expect(shopRequests()).not.toEqual([]));
        expect(screen.queryByText(message)).not.toBeInTheDocument();
    });
});

/** Each entry of the menu with its permission. */
const ENTRIES: [string, string][] = [
    ["/shop", "shop.view_item"],
    ["/shop/basket", "shop.add_order"],
    ["/shop/orders", "shop.view_order"],
    ["/shop/process", "shop.change_order"],
    ["/shop/invoices", "shop.view_invoice"],
    ["/shop/manage", "shop.change_item"],
    ["/shop/stock", "shop.view_delivery"],
];

describe("the menu of the shop", () => {
    it.each(ENTRIES)("offers %s only with %s", async (path, permission) => {
        withPermissions(permission);
        renderApp("/events/");
        const user = userEvent.setup();
        await user.click(await screen.findByRole("button", { name: "Shop" }));
        const links = screen
            .getAllByRole("link")
            .map((link) => link.getAttribute("href") ?? "")
            .filter((href) => href.startsWith("/shop"));
        expect(links).toEqual([path]);
    });
});
