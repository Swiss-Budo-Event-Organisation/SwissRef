import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { formatDate } from "../../../lib/helper";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { ORDER_ITEMS, useHasPermission } from "../../../hooks/usePermissions";
import { useCategoriesQuery, useItemsQuery } from "../hooks/useShopQueries";
import AddToBasket from "./AddToBasket";
import { activeVariants, categoryPath, formatPrice, localized, Variant, orderable } from "../utils/Shop";

/** One item of the shop with its heading; hidden items are not shown here. */
function ItemDetail({ pk }: { pk: number | undefined }) {
    const { t } = useTranslation(["shop", "common"]);
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    const canOrder = useHasPermission(ORDER_ITEMS) === true;
    const item = items.data?.find((entry) => entry.id === pk && entry.state !== "hidden");
    useRecordTitle(item && localized(item, "name"));

    /** Why a size has to be waited for; nothing for one that is there. */
    const wait = (variant: Variant) => {
        if (variant.in_stock) return undefined;
        return variant.expected_on
            ? `${t("outOfStock")}. ${t("expected", { date: formatDate(variant.expected_on) })}`
            : t("outOfStock");
    };

    const heading = <h1 className="mb-3">{item ? localized(item, "name") : t("common:titles.shopItem")}</h1>;
    let content;
    if (items.isError || categories.isError) {
        const retry = () => {
            void items.refetch();
            void categories.refetch();
        };
        content = <LoadError message={t("loadError")} onRetry={retry} />;
    } else if (items.isPending || categories.isPending) {
        content = <LoadingIndicator />;
    } else if (!item) {
        content = <Alert variant="warning">{t("notFound")}</Alert>;
    } else {
        const variants = activeVariants(item);
        const sizes = variants.filter((variant) => variant.size);
        // An item without sizes has a single variant; hidden items never get here.
        const single = orderable(item) ? variants.find((variant) => !variant.size) : undefined;
        const info = localized(item, "info");
        // The order form names the sizes and the text itself.
        const ordering = canOrder && orderable(item) && variants.length > 0;
        content = (
            <>
                <p className="small text-body-secondary mb-2">
                    {categoryPath(categories.data, item.category).join(" › ")}
                </p>
                <p className="fs-4 mb-3">
                    {formatPrice(item.price)}
                    {item.with_vat && <span className="fs-6 text-body-secondary"> {t("inclVat")}</span>}
                </p>
                {item.state === "out_of_stock" && !single && (
                    <Alert variant="secondary">{t("state.out_of_stock")}</Alert>
                )}
                {item.state === "unavailable" && <Alert variant="warning">{t("state.unavailable")}</Alert>}
                {info && (
                    <Alert variant="info" className="text-pre-line">
                        <i className="bi bi-info-circle me-2" aria-hidden="true" />
                        {info}
                    </Alert>
                )}
                <p className="text-pre-line">{localized(item, "description")}</p>
                {single && wait(single) && <Alert variant="secondary">{wait(single)}</Alert>}
                {!ordering && sizes.length > 0 && (
                    <>
                        <h2 className="h5">{t("sizes")}</h2>
                        <ul className="list-inline">
                            {sizes.map((variant) => (
                                <li key={variant.id} className="list-inline-item border rounded px-3 py-1 mb-2">
                                    {variant.size}
                                    {orderable(item) && wait(variant) && (
                                        <span className="d-block small text-body-secondary">{wait(variant)}</span>
                                    )}
                                </li>
                            ))}
                        </ul>
                    </>
                )}
                {!ordering && item.personalised && (
                    <p>
                        {t("personalisation", {
                            label: localized(item, "personalisation_label") || t("personalisationText"),
                            count: item.personalisation_max_length,
                        })}
                    </p>
                )}
                {item.made_to_order && <p className="text-body-secondary">{t("madeToOrder")}</p>}
                {ordering && <AddToBasket key={item.id} item={item} wait={wait} />}
            </>
        );
    }
    return (
        <>
            {heading}
            {content}
        </>
    );
}

export default ItemDetail;
