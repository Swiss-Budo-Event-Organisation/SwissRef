import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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
} from "../utils/Shop";
import {
    bookCorrection,
    bookDelivery,
    getCorrections,
    getDeliveries,
    getStock,
    saveStockSettings,
    StockSettings,
} from "../utils/Stock";
import { actOnOrder, getMadeToOrder, getManagedOrders, OrderAction, OrderFilter } from "../utils/Processing";
import { cancelOrder, getOrders, NewOrder, Pieces, placeOrder } from "../utils/Orders";

/** The items the user may see; hidden ones only come to those who keep the catalogue. */
export function useItemsQuery() {
    return useQuery({
        queryKey: queryKeys.shopItems(),
        queryFn: (obj) => getItems(obj.signal),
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

/** The orders of the user. */
export function useOrdersQuery() {
    return useQuery({
        queryKey: queryKeys.shopOrders(),
        queryFn: (obj) => getOrders(obj.signal),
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
export function useManagedOrdersQuery(filter: OrderFilter) {
    return useQuery({
        queryKey: queryKeys.shopManagedOrders(filter),
        queryFn: (obj) => getManagedOrders(filter, obj.signal),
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
