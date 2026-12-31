import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { useCategoriesQuery, useItemsQuery, useVatRatesQuery } from "../hooks/useShopQueries";
import { localized } from "../utils/Shop";
import ItemForm from "./ItemForm";

/** Loads what the form of an item needs; without `pk` it is for a new item. */
function ItemEditor({ pk }: { pk: number | undefined }) {
    const { t } = useTranslation("shop");
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    const vatRates = useVatRatesQuery();
    const item = items.data?.find((entry) => entry.id === pk);
    useRecordTitle(item && localized(item, "name"));

    if (items.isError || categories.isError || vatRates.isError) {
        const retry = () => {
            void items.refetch();
            void categories.refetch();
            void vatRates.refetch();
        };
        return <LoadError message={t("loadError")} onRetry={retry} />;
    }
    if (items.isPending || categories.isPending || vatRates.isPending) return <LoadingIndicator />;
    if (pk !== undefined && !item) return <Alert variant="warning">{t("notFound")}</Alert>;
    if (categories.data.length === 0) return <Alert variant="warning">{t("form.noCategory")}</Alert>;
    // Keyed, so that another item starts with its own values.
    return <ItemForm key={pk ?? "new"} item={item} categories={categories.data} vatRates={vatRates.data} />;
}

export default ItemEditor;
