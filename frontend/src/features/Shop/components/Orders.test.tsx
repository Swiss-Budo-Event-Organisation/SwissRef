import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { saveBasket } from "../utils/Basket";
import { Order } from "../utils/Orders";
import { Item } from "../utils/Shop";
import BasketView from "./BasketView";
import EventCollection from "./EventCollection";
import Invoices from "./Invoices";
import ItemDetail from "./ItemDetail";
import OrderList from "./OrderList";
import ProcessOrders from "./ProcessOrders";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const SHIRT: Item = {
    id: 1,
    category: 1,
    name: "Shirt",
    name_de: "",
    name_fr: "",
    description: "A shirt.",
    description_de: "",
    description_fr: "",
    info: "",
    info_de: "",
    info_fr: "",
    price: "40.00",
    vat_rate: 1,
    with_vat: true,
    state: "available",
    personalised: true,
    personalisation_label: "Your name",
    personalisation_label_de: "",
    personalisation_label_fr: "",
    personalisation_max_length: 30,
    made_to_order: true,
    variants: [
        { id: 11, size: "S", active: true, in_stock: true },
        { id: 12, size: "M", active: true, in_stock: true },
    ],
};

const ORDER: Order = {
    id: 7,
    status: "placed",
    remark: "Soon",
    cancel_reason: "",
    event: null,
    created: "2026-12-30T10:00:00Z",
    total: "120.00",
    lines: [
        {
            id: 71,
            name: "Shirt",
            name_de: "",
            name_fr: "",
            size: "M",
            price: "40.00",
            personalisation: "",
            quantity: 3,
            cancelled: 0,
            handed_over: 0,
            reserved: 1,
        },
    ],
};

const CUP = { id: 4, name: "Cup", start: "2027-01-12T09:00:00Z", order_until: null };

function answer({
    items = [SHIRT],
    orders = [ORDER],
    events = [] as (typeof CUP)[],
    older = [] as (typeof ORDER)[],
} = {}) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/shop/items/") return items;
        if (url === "/api/shop/categories/") return [{ id: 1, name: "Clothing", parent: null }];
        if (url.startsWith("/api/shop/orders/")) {
            const next = url.endsWith("=1") && older.length ? "more" : null;
            return { next, results: url.endsWith("=1") ? orders : older };
        }
        if (url.startsWith("/api/shop/collection-events/")) return events;
        if (url === "/api/shop/events/4/collection/") return { point: null };
        if (url.startsWith("/api/shop/manage/orders/")) {
            return orders.map((order) => ({ ...order, user_name: "Nina Muster" }));
        }
        return { first_name: "Nina", last_name: "Muster", permissions: ["shop.add_order"] };
    });
}

beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    answer();
    (api.post as Mock).mockResolvedValue({ data: {} });
});

const show = (ui: React.ReactNode) =>
    renderWithProviders(
        <main>
            <h1>Shop</h1>
            {ui}
        </main>,
        { user: 5, toasts: true },
    );

const stored = () => JSON.parse(localStorage.getItem("shopBasket.5") ?? "null");

describe("ordering", () => {
    it("puts a chosen size with the user's name into the basket", async () => {
        const user = userEvent.setup();
        const { container } = show(<ItemDetail pk={1} />);
        const add = await screen.findByRole("button", { name: "Add to basket" });
        await waitFor(() => expect(screen.getByLabelText(/^Your name/)).toHaveValue("Nina Muster"));
        await user.click(add);
        expect(screen.getByText("Choose a size.")).toBeVisible();
        expect(stored()).toBeNull();
        await user.selectOptions(screen.getByLabelText(/^Size/), "12");
        await user.click(add);
        await user.click(add);
        expect(stored().lines).toEqual([{ variant: 12, quantity: 2, personalisation: "Nina Muster" }]);
        await expectNoAxeViolations(container);
    });

    it("places the basket as an order, with the price shown", async () => {
        const user = userEvent.setup();
        saveBasket([]);
        localStorage.setItem(
            "shopBasket.5",
            JSON.stringify({ key: "k1", lines: [{ variant: 12, quantity: 2, personalisation: "Nina" }] }),
        );
        (api.post as Mock).mockRejectedValueOnce({
            isAxiosError: true,
            response: { status: 400, data: { lines: ["The price of Shirt (M) has changed."] } },
        });
        const { container } = show(<BasketView />);
        const place = await screen.findByRole("button", { name: "Place order" });
        expect(screen.getByText(/Total: CHF.80\.00/)).toBeVisible();
        await expectNoAxeViolations(container);
        await user.click(place);
        expect(await screen.findByText("The price of Shirt (M) has changed.")).toBeVisible();
        await user.click(place);
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/orders/", {
            key: "k1",
            remark: "",
            event: null,
            lines: [{ variant: 12, quantity: 2, personalisation: "Nina", price: "40.00" }],
        });
        await waitFor(() => expect(stored()).toBeNull());
    });

    it("says nothing of VAT for prices without it", async () => {
        localStorage.setItem(
            "shopBasket.5",
            JSON.stringify({ key: "k1", lines: [{ variant: 12, quantity: 1, personalisation: "Nina" }] }),
        );
        answer({ items: [{ ...SHIRT, with_vat: false }] });
        show(
            <>
                <ItemDetail pk={1} />
                <BasketView />
            </>,
        );
        await screen.findByRole("button", { name: "Place order" });
        await screen.findByRole("button", { name: "Add to basket" });
        expect(screen.queryByText("incl. VAT")).not.toBeInTheDocument();
    });

    it("asks where to collect before placing, which may be left for later", async () => {
        const user = userEvent.setup();
        localStorage.setItem(
            "shopBasket.5",
            JSON.stringify({ key: "k1", lines: [{ variant: 12, quantity: 1, personalisation: "Nina" }] }),
        );
        answer({ events: [CUP] });
        const { container } = show(<BasketView />);
        const where = await screen.findByRole("combobox", { name: "Where do you collect your order?" });
        const place = screen.getByRole("button", { name: "Place order" });
        await user.click(place);
        expect(api.post).not.toHaveBeenCalled();
        expect(screen.getAllByText("Choose where to collect, or “Choose later”.")[0]).toBeVisible();
        await expectNoAxeViolations(container);
        await user.selectOptions(where, "4");
        await user.click(place);
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/orders/", expect.objectContaining({ event: 4 }));
    });

    it("does not place what is not offered any more", async () => {
        const user = userEvent.setup();
        localStorage.setItem(
            "shopBasket.5",
            JSON.stringify({ key: "k1", lines: [{ variant: 99, quantity: 1, personalisation: "" }] }),
        );
        show(<BasketView />);
        expect(await screen.findByRole("button", { name: "Place order" })).toBeDisabled();
        await user.click(screen.getByRole("button", { name: /^Remove/ }));
        expect(screen.getByText("Your basket is empty.")).toBeVisible();
    });

    it("cancels some pieces or the whole order", async () => {
        const user = userEvent.setup();
        const { container } = show(<OrderList />);
        await screen.findByRole("heading", { name: "Order 7 of 30 Dec 2026" });
        expect(screen.getByText("1 of 3 in stock for you")).toBeVisible();
        await expectNoAxeViolations(container);

        await user.click(screen.getByRole("button", { name: "Cancel Shirt (M)" }));
        let dialog = screen.getByRole("dialog");
        await user.clear(within(dialog).getByLabelText("How many to cancel"));
        await user.type(within(dialog).getByLabelText("How many to cancel"), "2");
        await user.click(within(dialog).getByRole("button", { name: "Cancel item" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/orders/7/cancel/", {
            lines: [{ id: 71, quantity: 2 }],
        });

        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        await user.click(screen.getByRole("button", { name: "Cancel order" }));
        dialog = screen.getByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Cancel order" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/orders/7/cancel/", {});
    });

    it("offers no cancelling once the order is in progress", async () => {
        answer({ orders: [{ ...ORDER, status: "in_progress" }] });
        show(<OrderList />);
        await screen.findByText("In progress");
        expect(screen.queryByRole("button")).not.toBeInTheDocument();
    });

    it("starts, hands over and cancels orders with a reason", async () => {
        const user = userEvent.setup();
        const { container } = show(<ProcessOrders />);
        await user.click(await screen.findByRole("button", { name: "Start" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/manage/orders/7/start/", {});
        expect(screen.getByText("Nina Muster")).toBeVisible();
        expect(screen.getByText("1 of 3 ready")).toBeVisible();
        await expectNoAxeViolations(container);

        await user.click(screen.getByRole("button", { name: "Cancel order" }));
        const dialog = screen.getByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Cancel pieces" }));
        expect(within(dialog).getByText("Give a reason.")).toBeVisible();
        await user.type(within(dialog).getByLabelText(/^Reason/), "Sold out");
        await user.click(within(dialog).getByRole("button", { name: "Cancel pieces" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/manage/orders/7/cancel/", {
            reason: "Sold out",
            lines: [{ id: 71, quantity: 3 }],
        });
    });

    it("hands over what is ready of an order in progress", async () => {
        const user = userEvent.setup();
        answer({ orders: [{ ...ORDER, status: "in_progress" }] });
        show(<ProcessOrders />);
        await user.click(await screen.findByRole("button", { name: "Hand over Shirt (M)" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/manage/orders/7/handover/", {
            lines: [{ id: 71, quantity: 1 }],
        });
    });

    it("loads older orders when asked", async () => {
        const user = userEvent.setup();
        answer({ older: [{ ...ORDER, id: 3 }] });
        show(<OrderList />);
        await user.click(await screen.findByRole("button", { name: "Load older orders" }));
        expect(await screen.findByRole("heading", { name: /^Order 3 of/ })).toBeVisible();
        expect(screen.queryByRole("button", { name: "Load older orders" })).toBeNull();
    });

    it("chooses where to collect, and asks again when that is gone", async () => {
        const user = userEvent.setup();
        const gone = { id: 9, name: "Old Cup", start: "2027-01-02T09:00:00Z", available: false };
        answer({ orders: [{ ...ORDER, event: gone }], events: [CUP] });
        const { container } = show(<OrderList />);
        expect(await screen.findByText("Old Cup is no longer a collection event. Choose another.")).toBeVisible();
        await expectNoAxeViolations(container);
        const pencil = screen.getByRole("button", { name: "Change the collection event of order 7" });
        const choose = async () => {
            await user.click(pencil);
            const dialog = screen.getByRole("dialog");
            await user.selectOptions(within(dialog).getByLabelText("Collection event"), "4");
            return dialog;
        };
        // Closing the dialog changes nothing.
        await user.click(within(await choose()).getByRole("button", { name: "Cancel" }));
        expect(api.post).not.toHaveBeenCalled();
        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
        await user.click(within(await choose()).getByRole("button", { name: "Save" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/orders/7/event/", { event: 4 });
    });

    it("marks an event for collecting", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockResolvedValue({ data: {} });
        const { container } = show(<EventCollection event={4} />);
        await user.click(await screen.findByRole("checkbox", { name: "Orders can be collected at this event" }));
        expect(api.put).toHaveBeenCalledWith("/api/shop/events/4/collection/", { order_until: null });
        await expectNoAxeViolations(container);
    });

    it("marks what was invoiced or is to be credited", async () => {
        const user = userEvent.setup();
        const invoice = {
            id: 2,
            number: 7,
            user_name: "Lea",
            ordered: "2026-12-31T10:00:00Z",
            total: "40.00",
            amount: "80.00",
            reference: "17",
            lines: [{ ...ORDER.lines[0], quantity: 1 }],
        };
        const answers = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/shop/invoices/") return [invoice];
            const answered = await answers(url);
            return "permissions" in answered ? { ...answered, permissions: ["shop.change_invoice"] } : answered;
        });
        const { container } = show(<Invoices />);
        expect(await screen.findByText(/To credit: CHF/)).toBeVisible();
        await expectNoAxeViolations(container);
        await user.click(screen.getByRole("button", { name: "Mark credited" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/invoices/mark/", {
            invoices: [{ id: 2, total: "40.00", reference: "" }],
        });
    });

    it("approves a draft of Cycle Invoice and shows what went wrong", async () => {
        const user = userEvent.setup();
        const invoice = {
            id: 2,
            number: 7,
            user_name: "Lea",
            ordered: "2026-12-31T10:00:00Z",
            total: "40.00",
            amount: "0.00",
            reference: "INV-1",
            lines: [{ ...ORDER.lines[0], quantity: 1 }],
            step: "draft",
            send_error: "refused",
            send_status: 400,
            can_send: true,
        };
        const answers = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/shop/invoices/") return [invoice];
            const answered = await answers(url);
            return "permissions" in answered ? { ...answered, permissions: ["shop.change_invoice"] } : answered;
        });
        const { container } = show(<Invoices />);
        expect(await screen.findByText(/Draft in Cycle Invoice/)).toBeVisible();
        expect(screen.getByText(/refused the request\. \(HTTP 400\)/)).toBeVisible();
        await expectNoAxeViolations(container);
        await user.click(screen.getByRole("button", { name: "Approve and send" }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/invoices/2/send/");
    });

    it("lets the shop choose the contact where it is not certain", async () => {
        const user = userEvent.setup();
        const invoice = {
            id: 2,
            number: 7,
            user_name: "Lea",
            ordered: "2026-12-31T10:00:00Z",
            total: "40.00",
            amount: "0.00",
            reference: "",
            lines: [{ ...ORDER.lines[0], quantity: 1 }],
            step: "",
            send_error: "contacts",
            send_status: null,
            can_send: true,
            new_contact: false,
        };
        const contact = { id: "c1", first_name: "Lea", last_name: "Koch", email: "lea@example.ch", city: "Bern" };
        const answers = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/shop/invoices/") return [invoice];
            if (url === "/api/shop/invoices/2/contact/") return { contacts: [contact] };
            const answered = await answers(url);
            return "permissions" in answered ? { ...answered, permissions: ["shop.change_invoice"] } : answered;
        });
        const { container } = show(<Invoices />);
        await user.click(await screen.findByRole("button", { name: "Choose contact" }));
        await screen.findByRole("button", { name: /Lea Koch/ });
        await expectNoAxeViolations(container);
        await user.click(screen.getByRole("button", { name: /Lea Koch/ }));
        expect(api.post).toHaveBeenLastCalledWith("/api/shop/invoices/2/contact/", { contact: "c1" });
    });

    it("sets and clears the saved contact of Cycle Invoice", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockResolvedValue({ data: {} });
        const invoice = {
            id: 2,
            number: 7,
            user_name: "Lea",
            ordered: "2026-12-31T10:00:00Z",
            total: "40.00",
            amount: "40.00",
            reference: "INV-1",
            lines: [{ ...ORDER.lines[0], quantity: 1 }],
            step: "sent",
            send_error: "",
            can_send: false,
            contact_id: "c0",
            keeps_contact: true,
        };
        const contact = { id: "c1", first_name: "Lea", last_name: "Koch", email: "lea@example.ch", city: "Bern" };
        const answers = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith("/api/shop/invoices/")) return [invoice];
            if (url.startsWith("/api/shop/cycle-invoice/contacts/")) return { connected: true, results: [contact] };
            const answered = await answers(url);
            return "permissions" in answered ? { ...answered, permissions: ["shop.change_invoice"] } : answered;
        });
        const { container } = show(<Invoices />);
        expect(await screen.findByText("Cycle Invoice contact ID: c0")).toBeVisible();
        expect(screen.getByText(/keeps the contact it was made with/)).toBeVisible();
        const change = () => user.click(screen.getByRole("button", { name: "Change the contact of order 7" }));
        await change();
        await user.type(await screen.findByLabelText("Search by last name"), "Koch{Enter}");
        await user.click(await screen.findByRole("button", { name: /Lea Koch/ }));
        expect(screen.getByLabelText("Contact ID")).toHaveValue("c1");
        await expectNoAxeViolations(container);
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(api.put).toHaveBeenLastCalledWith("/api/shop/invoices/2/contact/", { contact: "c1" });
        await change();
        await user.click(screen.getByRole("button", { name: "Clear" }));
        expect(api.put).toHaveBeenLastCalledWith("/api/shop/invoices/2/contact/", { contact: null });
    });
});
