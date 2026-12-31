import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../../lib/api";
import { renderWithProviders } from "../../../test/utils";
import { Item } from "../utils/Shop";
import ItemForm from "./ItemForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const item: Item = {
    id: 3,
    category: 1,
    name: "Tie",
    name_de: "",
    name_fr: "",
    description: "A tie.",
    description_de: "",
    description_fr: "",
    info: "",
    info_de: "",
    info_fr: "",
    price: "25.00",
    vat_rate: 1,
    with_vat: true,
    state: "available",
    personalised: false,
    personalisation_label: "",
    personalisation_label_de: "",
    personalisation_label_fr: "",
    personalisation_max_length: 30,
    made_to_order: false,
    variants: [],
};

beforeEach(() => vi.clearAllMocks());

function show() {
    const view = renderWithProviders(<ItemForm item={item} categories={[]} vatRates={[]} />, {
        path: "/shop/manage/items/3",
        routes: [{ path: "/shop/manage", element: <h1>Catalogue</h1> }],
        toasts: true,
    });
    return { ...view, user: userEvent.setup() };
}

async function deleteItem(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "Delete item" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Delete" }));
}

describe("deleting an item", () => {
    it("deletes it after asking and leads back to the catalogue", async () => {
        (api.delete as Mock).mockResolvedValue({});
        const { user } = show();
        await user.click(screen.getByRole("button", { name: "Delete item" }));
        await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.delete).not.toHaveBeenCalled();

        await deleteItem(user);
        expect(api.delete).toHaveBeenCalledWith("/api/shop/items/3/");
        expect(await screen.findByRole("heading", { name: "Catalogue" })).toBeInTheDocument();
    });

    it("stays and says why an item cannot be deleted", async () => {
        (api.delete as Mock).mockRejectedValue({
            isAxiosError: true,
            response: { status: 400, data: { detail: "It was ordered before." } },
        });
        const { user, router } = show();
        await deleteItem(user);
        expect(await screen.findByText("It was ordered before.")).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/shop/manage/items/3");
    });
});
