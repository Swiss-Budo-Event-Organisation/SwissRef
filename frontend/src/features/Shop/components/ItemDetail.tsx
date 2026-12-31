import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useRecordTitle } from "../../../layouts/usePageTitle";
import { useCategoriesQuery, useItemsQuery } from "../hooks/useShopQueries";
import { activeSizes, categoryPath, formatPrice, localized } from "../utils/Shop";

/** One item of the shop with its heading; hidden items are not shown here. */
function ItemDetail({ pk }: { pk: number | undefined }) {
    const { t } = useTranslation(["shop", "common"]);
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    const item = items.data?.find((entry) => entry.id === pk && entry.state !== "hidden");
    useRecordTitle(item && localized(item, "name"));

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
        const sizes = activeSizes(item);
        const info = localized(item, "info");
        content = (
            <>
                <p className="small text-body-secondary mb-2">
                    {categoryPath(categories.data, item.category).join(" › ")}
                </p>
                <p className="fs-4 mb-3">
                    {formatPrice(item.price)} <span className="fs-6 text-body-secondary">{t("inclVat")}</span>
                </p>
                {item.state === "unavailable" && <Alert variant="warning">{t("state.unavailable")}</Alert>}
                {info && (
                    <Alert variant="info" className="text-pre-line">
                        <i className="bi bi-info-circle me-2" aria-hidden="true" />
                        {info}
                    </Alert>
                )}
                <p className="text-pre-line">{localized(item, "description")}</p>
                {sizes.length > 0 && (
                    <>
                        <h2 className="h5">{t("sizes")}</h2>
                        <ul className="list-inline">
                            {sizes.map((size) => (
                                <li key={size} className="list-inline-item border rounded px-3 py-1">
                                    {size}
                                </li>
                            ))}
                        </ul>
                    </>
                )}
                {item.personalised && (
                    <p>
                        {t("personalisation", {
                            label: localized(item, "personalisation_label") || t("personalisationText"),
                            count: item.personalisation_max_length,
                        })}
                    </p>
                )}
                {item.made_to_order && <p className="text-body-secondary">{t("madeToOrder")}</p>}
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
