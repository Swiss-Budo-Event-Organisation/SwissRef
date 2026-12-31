import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { Category, Item, VatRate } from "../utils/Shop";
import ItemDetail from "./ItemDetail";
import ItemEditor from "./ItemEditor";
import ItemList from "./ItemList";
import ManageCatalogue from "./ManageCatalogue";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const CATEGORIES: Category[] = [
    { id: 1, name: "Clothing", name_de: "Kleidung", name_fr: "", parent: null },
    { id: 2, name: "Shirts", name_de: "", name_fr: "", parent: 1 },
    { id: 3, name: "Badges", name_de: "", name_fr: "", parent: null },
];

const VAT_RATES: VatRate[] = [
    { id: 1, name: "No VAT", rate: "0.00", is_default: false },
    { id: 4, name: "Normal rate", rate: "8.10", is_default: true },
];

function item(id: number, extra: Partial<Item> = {}): Item {
    return {
        id,
        category: 1,
        name: `Item ${id}`,
        name_de: "",
        name_fr: "",
        description: "A thing.",
        description_de: "",
        description_fr: "",
        info: "",
        info_de: "",
        info_fr: "",
        price: "25.00",
        vat_rate: 4,
        with_vat: true,
        state: "available",
        personalised: false,
        personalisation_label: "",
        personalisation_label_de: "",
        personalisation_label_fr: "",
        personalisation_max_length: 30,
        made_to_order: false,
        variants: [{ id: 100 + id, size: "", active: true, in_stock: true }],
        ...extra,
    };
}

const ITEMS = [
    item(1, { name: "Tie" }),
    item(2, {
        name: "Shirt",
        category: 2,
        state: "unavailable",
        info: "Order one size larger.",
        personalised: true,
        made_to_order: true,
        personalisation_label: "Your name",
        variants: [
            { id: 1, size: "S", active: true },
            { id: 2, size: "M", active: false, in_stock: true },
            { id: 3, size: "L", active: true },
        ],
    }),
    item(3, { name: "Secret", category: 3, state: "hidden" }),
];

function answer(items: Item[] = ITEMS, categories: Category[] = CATEGORIES) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/shop/items/") return items;
        // The shop gets those that are not hidden, twenty at a time.
        const page = Number(/^\/api\/shop\/items\/\?page=(\d+)$/.exec(url)?.[1]);
        if (page) {
            const offered = items.filter((item) => item.state !== "hidden");
            return {
                next: offered.length > page * 20 ? "more" : null,
                results: offered.slice(page * 20 - 20, page * 20),
            };
        }
        if (url === "/api/shop/categories/") return categories;
        if (url === "/api/shop/vat-rates/") return VAT_RATES;
        if (url.startsWith("/api/shop/cycle-invoice/")) return { connected: false, results: [] };
        throw new Error(url);
    });
}

beforeEach(() => {
    vi.clearAllMocks();
    answer();
});

const titles = () => screen.queryAllByRole("heading", { level: 2 }).map((heading) => heading.textContent);

describe("ItemList", () => {
    it("shows the items that are not hidden, and narrows them down by category", async () => {
        const user = userEvent.setup();
        const { container, router } = renderWithProviders(
            <main>
                <h1>Shop</h1>
                <ItemList />
            </main>,
        );
        await screen.findByRole("link", { name: "Open item: Tie" });
        expect(titles()).toEqual(["Tie", "Shirt"]);
        expect(screen.getByText("Currently unavailable")).toBeVisible();
        await expectNoAxeViolations(container);

        const category = screen.getByLabelText("Category");
        await user.selectOptions(category, "2");
        expect(titles()).toEqual(["Shirt"]);
        expect(router.state.location.search).toBe("?category=2");
        // A category includes those below it.
        await user.selectOptions(category, "1");
        expect(titles()).toEqual(["Tie", "Shirt"]);
        await user.selectOptions(category, "3");
        expect(screen.getByText("There are no items in this category.")).toBeVisible();
    });

    it("searches names, descriptions and categories, within the chosen one", async () => {
        const user = userEvent.setup();
        const { router } = renderWithProviders(<ItemList />);
        await screen.findByRole("link", { name: "Open item: Tie" });
        const search = screen.getByRole("searchbox", { name: "Search items" });
        await user.type(search, "shi");
        expect(titles()).toEqual(["Shirt"]);
        // The category above those of the items.
        await user.clear(search);
        await user.type(search, "cloth");
        expect(titles()).toEqual(["Tie", "Shirt"]);
        await user.selectOptions(screen.getByLabelText("Category"), "2");
        expect(titles()).toEqual(["Shirt"]);
        expect(router.state.location.search).toBe("?q=cloth&category=2");
        await user.clear(search);
        await user.type(search, "a thing");
        expect(titles()).toEqual(["Shirt"]);
        await user.type(search, "zzz");
        expect(screen.getByText("Nothing matches.")).toBeVisible();
    });

    it("loads more when asked, and by itself while the filter shows next to nothing", async () => {
        const user = userEvent.setup();
        answer(
            Array.from({ length: 65 }, (_, n) => ({ ...ITEMS[0], id: n + 1, name: n === 64 ? "Scarf" : `Tie ${n}` })),
        );
        renderWithProviders(<ItemList />);
        await screen.findByRole("link", { name: "Open item: Tie 0" });
        expect(titles()).toHaveLength(20);
        await user.click(screen.getByRole("button", { name: "Load more items" }));
        await waitFor(() => expect(titles()).toHaveLength(40));
        await user.type(screen.getByRole("searchbox", { name: "Search items" }), "scarf");
        // The last page holds the only match.
        expect(await screen.findByText("Scarf", {}, { timeout: 5000 })).toBeVisible();
        await waitFor(() => expect(screen.queryByRole("button", { name: "Load more items" })).toBeNull());
        const asked = (getRequest as Mock).mock.calls.filter(([url]) => String(url).includes("page="));
        expect(asked).toHaveLength(4);
    }, 20_000);

    it("says that there are no items", async () => {
        answer([]);
        renderWithProviders(<ItemList />);
        expect(await screen.findByText("There are no items yet.")).toBeVisible();
    });
});

describe("ItemDetail", () => {
    it("shows the notice, the sizes that can be ordered and the personalisation", async () => {
        const { container } = renderWithProviders(
            <main>
                <ItemDetail pk={2} />
            </main>,
        );
        expect(await screen.findByRole("heading", { level: 1, name: "Shirt" })).toBeVisible();
        expect(screen.getByText("Order one size larger.")).toBeVisible();
        expect(screen.getAllByRole("listitem").map((entry) => entry.textContent)).toEqual(["S", "L"]);
        expect(screen.getByText(/Your name \(at most 30 characters\)/)).toBeVisible();
        expect(screen.getByText("Clothing › Shirts")).toBeVisible();
        await expectNoAxeViolations(container);
    });

    it("tells which sizes are out of stock and when more is expected", async () => {
        answer([
            item(4, {
                variants: [
                    { id: 1, size: "S", active: true, in_stock: false, expected_on: "2027-01-12" },
                    { id: 2, size: "M", active: true, in_stock: false, expected_on: null },
                ],
            }),
        ]);
        renderWithProviders(<ItemDetail pk={4} />);
        const [small, medium] = await screen.findAllByRole("listitem");
        expect(small).toHaveTextContent("Out of stock. Expected on 12 Jan 2027");
        expect(medium).toHaveTextContent("MOut of stock");
    });

    it("does not show a hidden item", async () => {
        renderWithProviders(<ItemDetail pk={3} />);
        expect(await screen.findByText("This item does not exist.")).toBeVisible();
    });
});

describe("ManageCatalogue", () => {
    it("lists every item with its state, and the categories", async () => {
        const { container } = renderWithProviders(
            <main>
                <h1>Manage catalogue</h1>
                <ManageCatalogue />
            </main>,
        );
        expect(await screen.findByRole("link", { name: "Edit Secret" })).toBeVisible();
        expect(screen.getByRole("link", { name: "New item" })).toBeVisible();
        await expectNoAxeViolations(container);
        await userEvent.click(screen.getByRole("tab", { name: "Categories" }));
        expect(screen.getByRole("button", { name: "Edit Shirts" })).toHaveTextContent("ShirtsClothing");
        await expectNoAxeViolations(container);
    });

    it("narrows the items down, and lists them in pages", async () => {
        const user = userEvent.setup();
        answer(Array.from({ length: 25 }, (_, n) => ({ ...ITEMS[0], id: n + 1, name: `Tie ${n + 1}` })));
        renderWithProviders(<ManageCatalogue />);
        const rows = () => screen.queryAllByRole("link", { name: /^Edit / });
        await screen.findByRole("link", { name: "Edit Tie 1" });
        expect(rows()).toHaveLength(20);
        await user.click(screen.getByRole("button", { name: "Next page" }));
        expect(rows()).toHaveLength(5);
        // A filter starts at the first page again.
        await user.type(screen.getByRole("searchbox", { name: "Search items" }), "tie 2");
        expect(rows()).toHaveLength(7);
        await user.selectOptions(screen.getByLabelText("State"), "hidden");
        expect(screen.getByText("Nothing matches.")).toBeVisible();
    });

    it("adds a category and shows why one cannot be deleted", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockResolvedValue({ data: {} });
        (api.delete as Mock).mockRejectedValue({
            response: { status: 400, data: { detail: "Items are still in this category." } },
        });
        renderWithProviders(<ManageCatalogue />, { toasts: true });

        await user.click(await screen.findByRole("tab", { name: "Categories" }));
        await user.click(screen.getByRole("button", { name: "New category" }));
        let dialog = screen.getByRole("dialog");
        await user.type(within(dialog).getByLabelText(/^Name\b(?!.*\()/), "Socks");
        await user.selectOptions(within(dialog).getByLabelText("Next higher category"), "1");
        await user.click(within(dialog).getByRole("button", { name: "Save" }));
        expect(api.post).toHaveBeenCalledWith("/api/shop/categories/", {
            name: "Socks",
            name_de: "",
            name_fr: "",
            parent: 1,
        });
        await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

        await user.click(screen.getByRole("button", { name: "Edit Clothing" }));
        dialog = screen.getByRole("dialog");
        // Neither itself nor a category below it can be above it.
        const parent = within(dialog).getByLabelText("Next higher category");
        expect(
            within(parent)
                .getAllByRole("option")
                .map((option) => option.textContent),
        ).toEqual(["None (top level)", "Badges"]);
        await user.click(within(dialog).getByRole("button", { name: "Delete category" }));
        await user.click(await screen.findByRole("button", { name: "Delete" }));
        expect(await screen.findByText("Items are still in this category.")).toBeVisible();
    });
});

describe("ItemEditor", () => {
    it("creates an item with its sizes, starting with the default VAT rate", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockResolvedValue({ data: {} });
        const { container, router } = renderWithProviders(
            <main>
                <h1>New item</h1>
                <ItemEditor pk={undefined} />
            </main>,
            { routes: [{ path: "/shop/manage", element: <p>catalogue</p> }] },
        );
        await user.type(await screen.findByRole("textbox", { name: /^Name\s*\*?$/ }), "Socks");
        await user.type(screen.getByRole("textbox", { name: /^Description\s*\*?$/ }), "Warm.");
        await user.selectOptions(screen.getByLabelText(/^Category/), "1");
        await user.type(screen.getByLabelText(/^Price/), "12.5");
        await user.click(screen.getByLabelText("Personalised with a text of the orderer"));
        expect(screen.getByLabelText("Made to order: no stock is kept")).toBeChecked();
        await user.click(screen.getByRole("button", { name: "Add size" }));
        await user.type(screen.getByLabelText("Size 1"), "M");
        await user.click(screen.getByRole("button", { name: "Add size" }));
        await user.type(screen.getByLabelText("Size 2"), "S");
        await user.click(screen.getByRole("button", { name: "Move size 2 up" }));
        await expectNoAxeViolations(container);
        await user.click(screen.getByRole("button", { name: "Create item" }));

        expect(api.post).toHaveBeenCalledWith(
            "/api/shop/items/",
            expect.objectContaining({
                name: "Socks",
                category: 1,
                price: "12.5",
                vat_rate: 4,
                state: "hidden",
                personalised: true,
                made_to_order: true,
                variants: [
                    { id: undefined, size: "S", active: true },
                    { id: undefined, size: "M", active: true },
                ],
            }),
        );
        await waitFor(() => expect(router.state.location.pathname).toBe("/shop/manage"));
    });

    it("keeps the ids of the sizes and shows why a change is refused", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockRejectedValue({
            response: { status: 400, data: { variants: ["The item already has this size."] } },
        });
        renderWithProviders(<ItemEditor pk={2} />);
        await user.click(await screen.findByRole("button", { name: "Remove size 2" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(api.put).toHaveBeenCalledWith(
            "/api/shop/items/2/",
            expect.objectContaining({
                variants: [
                    { id: 1, size: "S", active: true },
                    { id: 3, size: "L", active: true },
                ],
            }),
        );
        expect(await screen.findByText("The item already has this size.")).toHaveFocus();
    });
});

describe("Cycle Invoice products", () => {
    const PRODUCT = { id: "2b909225", name: "D - Headset", description: "For radios.", price: "20.00" };

    it("fills a new item from the product chosen", async () => {
        const user = userEvent.setup();
        const answers = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith("/api/shop/cycle-invoice/")) {
                return { connected: true, results: url.endsWith("=head") ? [PRODUCT] : [] };
            }
            return answers(url);
        });
        const { container } = renderWithProviders(<ItemEditor pk={undefined} />);
        await user.type(await screen.findByRole("searchbox", { name: "Search term for Product ID (English)" }), "head");
        await user.click(screen.getByRole("button", { name: "Search for Product ID (English)" }));
        await user.click(await screen.findByRole("button", { name: "D - Headset" }));

        expect(screen.getByLabelText("Product ID (English)")).toHaveValue("2b909225");
        expect(screen.getByRole("textbox", { name: /^Name\s*\*?$/ })).toHaveValue("D - Headset");
        expect(screen.getByLabelText(/^Price/)).toHaveValue(20);
        await expectNoAxeViolations(container);
    });

    it("offers no search while it is not connected", async () => {
        renderWithProviders(<ItemEditor pk={undefined} />);
        expect(await screen.findByLabelText("Product ID (English)")).toBeVisible();
        expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
    });
});
