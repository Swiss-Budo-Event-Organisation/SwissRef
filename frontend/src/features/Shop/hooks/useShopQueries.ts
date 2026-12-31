import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { affected, outdate } from "../../../lib/affected";
import { REFETCH_ON_MOUNT } from "../../../lib/queryClient";
import { queryKeys } from "../../../lib/queryKeys";
import {
    CategoryData,
    deleteCategory,
    deleteItem,
    getCategories,
    getItems,
    getVatRates,
    ItemData,
    saveCategory,
    saveItem,
    getItemPage,
} from "../utils/Shop";
import {
    bookCorrection,
    bookDelivery,
    getCorrections,
    getDeliveries,
    getStock,
    saveStockSettings,
    StockSettings,
    saveStockBulk,
} from "../utils/Stock";
import { actOnOrder, getMadeToOrder, getManagedOrders, OrderAction, OrderFilter } from "../utils/Processing";
import { cancelOrder, getOrders, NewOrder, Pieces, placeOrder, setOrderEvent } from "../utils/Orders";
import {
    chooseContact,
    getContacts,
    getInvoices,
    InvoicedEntry,
    markInvoiced,
    searchContacts,
    sendInvoice,
    setContact,
} from "../utils/Invoices";
import { searchCycleProducts } from "../utils/CycleProducts";
import { CollectionPoint, getCollectionEvents, getCollectionPoint, saveCollectionPoint } from "../utils/Collection";

/** The items the user may see; hidden ones only come to those who keep the catalogue. */
export function useItemsQuery() {
    return useQuery({
        queryKey: queryKeys.shopItems(),
        queryFn: (obj) => getItems(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** The items of the shop, a page at a time. */
export function useItemPagesQuery() {
    return useInfiniteQuery({
        queryKey: queryKeys.shopItemPages(),
        queryFn: (obj) => getItemPage(obj.pageParam, obj.signal),
        initialPageParam: 1,
        getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
        ...REFETCH_ON_MOUNT,
    });
}

export function useCategoriesQuery() {
    return useQuery({
        queryKey: queryKeys.shopCategories(),
        queryFn: (obj) => getCategories(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useVatRatesQuery() {
    return useQuery({
        queryKey: queryKeys.shopVatRates(),
        queryFn: (obj) => getVatRates(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** A change of the catalogue, after which it is loaded again. */
function useCatalogueMutation<T, R>(mutationFn: (value: T) => Promise<R>) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn,
        onSuccess: () => {
            outdate(queryClient, affected.shopCatalogue());
        },
    });
}

export function useSaveItemMutation(id: number | undefined) {
    return useCatalogueMutation((data: ItemData) => saveItem(id, data));
}

export function useDeleteItemMutation() {
    return useCatalogueMutation(deleteItem);
}

export function useSaveCategoryMutation() {
    return useCatalogueMutation(({ id, data }: { id?: number; data: CategoryData }) => saveCategory(id, data));
}

export function useDeleteCategoryMutation() {
    return useCatalogueMutation(deleteCategory);
}

export function useStockQuery() {
    return useQuery({
        queryKey: queryKeys.shopStock(),
        queryFn: (obj) => getStock(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** The latest deliveries. */
export function useDeliveriesQuery() {
    return useQuery({
        queryKey: queryKeys.shopDeliveries(),
        queryFn: (obj) => getDeliveries(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** The latest corrections. */
export function useCorrectionsQuery() {
    return useQuery({
        queryKey: queryKeys.shopCorrections(),
        queryFn: (obj) => getCorrections(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

/** A change of the stock, after which it is loaded again. */
function useStockMutation<T>(mutationFn: (value: T) => Promise<void>) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn,
        onSuccess: () => {
            outdate(queryClient, affected.shopStock());
        },
    });
}

export function useBookDeliveryMutation() {
    return useStockMutation(bookDelivery);
}

export function useBookCorrectionMutation() {
    return useStockMutation(bookCorrection);
}

export function useStockSettingsMutation(id: number) {
    return useStockMutation((data: StockSettings) => saveStockSettings(id, data));
}

export function useStockBulkMutation() {
    return useStockMutation(({ variants, ...settings }: { variants: number[] } & Partial<StockSettings>) =>
        saveStockBulk(variants, settings),
    );
}

/** The orders of the user. */
/** One's own orders, a page at a time, the latest first. */
export function useOrdersQuery() {
    return useInfiniteQuery({
        queryKey: queryKeys.shopOrders(),
        queryFn: (obj) => getOrders(obj.pageParam, obj.signal),
        initialPageParam: 1,
        getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
        ...REFETCH_ON_MOUNT,
    });
}

/** A change of an order, after which orders and stock are loaded again. */
function useOrderMutation<T>(mutationFn: (value: T) => Promise<void>) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn,
        onSuccess: () => {
            outdate(queryClient, affected.shopOrders());
        },
    });
}

export function usePlaceOrderMutation() {
    return useOrderMutation((data: NewOrder) => placeOrder(data));
}

export function useCancelOrderMutation() {
    return useOrderMutation(({ id, lines }: { id: number; lines?: Pieces }) => cancelOrder(id, lines));
}

/** Everyone's orders of the status, for those who process them. */
export function useManagedOrdersQuery(filter: OrderFilter, event = "") {
    return useQuery({
        queryKey: [...queryKeys.shopManagedOrders(filter), event],
        queryFn: (obj) => getManagedOrders(filter, event, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useOrderActionMutation() {
    return useOrderMutation((action: OrderAction) => actOnOrder(action));
}

/** The lines waiting for made-to-order goods. */
export function useMadeToOrderQuery() {
    return useQuery({
        queryKey: queryKeys.shopMadeToOrder(),
        queryFn: (obj) => getMadeToOrder(obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useSetOrderEventMutation(byShop = false) {
    return useOrderMutation(({ id, event }: { id: number; event: number | null }) => setOrderEvent(id, event, byShop));
}

export function useCollectionEventsQuery(all = false) {
    return useQuery({
        queryKey: queryKeys.shopCollectionEvents(all),
        queryFn: (obj) => getCollectionEvents(all, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useCollectionPointQuery(event: number) {
    return useQuery({
        queryKey: queryKeys.shopCollectionPoint(event),
        queryFn: (obj) => getCollectionPoint(event, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useSaveCollectionPointMutation(event: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (point: CollectionPoint | null) => saveCollectionPoint(event, point),
        onSuccess: () => {
            outdate(queryClient, affected.shopCollection(event));
        },
    });
}

export function useInvoicesQuery(all: boolean) {
    return useQuery({
        queryKey: queryKeys.shopInvoices(all),
        queryFn: (obj) => getInvoices(all, obj.signal),
        ...REFETCH_ON_MOUNT,
    });
}

export function useMarkInvoicedMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (invoices: InvoicedEntry[]) => markInvoiced(invoices),
        // Also after a refusal: an amount may have changed.
        onSettled: () => {
            outdate(queryClient, [queryKeys.shopInvoices()]);
        },
    });
}

export function useSendInvoiceMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: sendInvoice,
        onSettled: () => {
            outdate(queryClient, [queryKeys.shopInvoices()]);
        },
    });
}

/** The products of Cycle Invoice with the term in their name; without a term only whether it is connected. */
export function useCycleProductsQuery(term: string) {
    return useQuery({
        queryKey: queryKeys.shopCycleProducts(term),
        queryFn: (obj) => searchCycleProducts(term, obj.signal),
        retry: false,
    });
}

export function useContactsQuery(invoice: number) {
    return useQuery({
        queryKey: queryKeys.shopCycleContacts(invoice),
        queryFn: (obj) => getContacts(invoice, obj.signal),
        retry: false,
        ...REFETCH_ON_MOUNT,
    });
}

export function useChooseContactMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: chooseContact,
        onSettled: () => {
            outdate(queryClient, [queryKeys.shopInvoices()]);
        },
    });
}

/** The contacts of Cycle Invoice with the term in their last name; without one only whether it is connected. */
export function useContactSearchQuery(term: string) {
    return useQuery({
        queryKey: queryKeys.shopCycleSearch(term),
        queryFn: (obj) => searchContacts(term, obj.signal),
        retry: false,
    });
}

export function useSetContactMutation() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: setContact,
        onSettled: () => {
            outdate(queryClient, [queryKeys.shopInvoices()]);
        },
    });
}
