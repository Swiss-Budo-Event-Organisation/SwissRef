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
