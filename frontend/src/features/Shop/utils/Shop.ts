import api, { getRequest } from "../../../lib/api";
import { currentLanguage, locale } from "../../../i18n";

export type Category = {
    id: number;
    name: string;
    name_de: string;
    name_fr: string;
    parent: number | null;
};

export type CategoryData = Omit<Category, "id">;

export type VatRate = { id: number; name: string; rate: string; is_default: boolean };

export type Variant = {
    id?: number;
    size: string;
    active: boolean;
    /** Made to order or some left; read only. */
    in_stock?: boolean;
    /** When more is expected; set on the stock page. */
    expected_on?: string | null;
};

export type ItemState = "available" | "out_of_stock" | "unavailable" | "hidden";

/** Whether the item can be ordered; what is out of stock is waited for. */
export function orderable(item: { state: ItemState }): boolean {
    return item.state === "available" || item.state === "out_of_stock";
}

export type Item = {
    id: number;
    category: number;
    name: string;
    name_de: string;
    name_fr: string;
    description: string;
    description_de: string;
    description_fr: string;
    info: string;
    info_de: string;
    info_fr: string;
    price: string;
    vat_rate: number;
    /** Whether the price includes VAT: not at a rate of 0 %. */
    with_vat: boolean;
    state: ItemState;
    personalised: boolean;
    personalisation_label: string;
    personalisation_label_de: string;
    personalisation_label_fr: string;
    personalisation_max_length: number;
    made_to_order: boolean;
    variants: Variant[];
    /** The products in Cycle Invoice; only those who keep the catalogue get them. */
    cycle_product?: string | null;
    cycle_product_de?: string | null;
    cycle_product_fr?: string | null;
};

export type ItemData = Omit<Item, "id" | "with_vat">;

type Translated<F extends string> = Record<F | `${F}_de` | `${F}_fr`, string>;

/** The text of a record in the language shown, or the English one where it is missing. */
export function localized<F extends string>(record: Translated<F>, field: F): string {
    const language = currentLanguage();
    const translated = language === "en" ? "" : record[`${field}_${language}`];
    return translated || record[field];
}

export function formatPrice(price: string): string {
    return new Intl.NumberFormat(locale(), { style: "currency", currency: "CHF" }).format(Number(price));
}

export type CategoryNode = { category: Category; depth: number };

/** The categories as a tree read from top to bottom: each followed by those below it, by name. */
export function categoryTree(categories: Category[]): CategoryNode[] {
    const sorted = [...categories].sort((a, b) => localized(a, "name").localeCompare(localized(b, "name"), locale()));
    const below = (parent: number | null, depth: number): CategoryNode[] =>
        sorted
            .filter((category) => category.parent === parent)
            .flatMap((category) => [{ category, depth }, ...below(category.id, depth + 1)]);
    return below(null, 0);
}

/** The id of the category and of every one below it. */
export function withDescendants(categories: Category[], id: number): Set<number> {
    const ids = new Set([id]);
    const add = (parent: number) => {
        for (const category of categories) {
            if (category.parent === parent && !ids.has(category.id)) {
                ids.add(category.id);
                add(category.id);
            }
        }
    };
    add(id);
    return ids;
}

/** The names from the top category down to this one, e.g. ["Clothing", "Shirts"]. */
export function categoryPath(categories: Category[], id: number): string[] {
    const path: string[] = [];
    const seen = new Set<number>();
    let category = categories.find((entry) => entry.id === id);
    while (category && !seen.has(category.id)) {
        seen.add(category.id);
        path.unshift(localized(category, "name"));
        const parent: number | null = category.parent;
        category = categories.find((entry) => entry.id === parent);
    }
    return path;
}

/** The variants that can be ordered; an item without sizes has one without a size. */
export function activeVariants(item: Item): Variant[] {
    return item.variants.filter((variant) => variant.active);
}

export function getItems(signal: AbortSignal) {
    return getRequest<Item[]>("/api/shop/items/", signal);
}

/** A page of the items the shop offers, by name. */
export function getItemPage(page: number, signal: AbortSignal) {
    return getRequest<{ next: string | null; results: Item[] }>(`/api/shop/items/?page=${page}`, signal);
}

export function getCategories(signal: AbortSignal) {
    return getRequest<Category[]>("/api/shop/categories/", signal);
}

export function getVatRates(signal: AbortSignal) {
    return getRequest<VatRate[]>("/api/shop/vat-rates/", signal);
}

export async function saveItem(id: number | undefined, data: ItemData) {
    const response =
        id === undefined
            ? await api.post<Item>("/api/shop/items/", data)
            : await api.put<Item>(`/api/shop/items/${id}/`, data);
    return response.data;
}

export async function deleteItem(id: number) {
    await api.delete(`/api/shop/items/${id}/`);
}

export async function saveCategory(id: number | undefined, data: CategoryData) {
    const response =
        id === undefined
            ? await api.post<Category>("/api/shop/categories/", data)
            : await api.put<Category>(`/api/shop/categories/${id}/`, data);
    return response.data;
}

export async function deleteCategory(id: number) {
    await api.delete(`/api/shop/categories/${id}/`);
}
