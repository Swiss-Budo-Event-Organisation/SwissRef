import { useState } from "react";
import { Alert, Badge, Button, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCategoriesQuery, useItemsQuery } from "../hooks/useShopQueries";
import { Category, categoryPath, categoryTree, formatPrice, ItemState, localized } from "../utils/Shop";
import CategoryModal from "./CategoryModal";

const STATE_VARIANTS: Record<ItemState, string> = {
    available: "success",
    out_of_stock: "info",
    unavailable: "warning",
    hidden: "secondary",
};

/** All items and categories, for those who keep the catalogue. */
function ManageCatalogue() {
    const { t } = useTranslation("shop");
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    // The category in the dialog; "new" for a new one, undefined while it is closed.
    const [editing, setEditing] = useState<Category | "new">();

    if (items.isError || categories.isError) {
        const retry = () => {
            void items.refetch();
            void categories.refetch();
        };
        return <LoadError message={t("loadError")} onRetry={retry} />;
    }
    if (items.isPending || categories.isPending) return <LoadingIndicator />;

    return (
        <>
            <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
                <h2 className="h4 me-auto mb-0">{t("manage.items")}</h2>
                {categories.data.length > 0 && (
                    <Link to="/shop/manage/items/new" className="btn btn-primary">
                        {t("manage.newItem")}
                    </Link>
                )}
            </div>
            {items.data.length === 0 && <Alert variant="secondary">{t("empty")}</Alert>}
            <ListGroup className="mb-4">
                {items.data.map((item) => (
                    <ListGroup.Item
                        key={item.id}
                        action
                        as={Link}
                        to={`/shop/manage/items/${item.id}`}
                        aria-label={t("manage.editItem", { name: localized(item, "name") })}
                        className="d-flex flex-wrap align-items-center gap-2"
                    >
                        <span className="me-auto">
                            <span className="d-block fw-semibold">{localized(item, "name")}</span>
                            <span className="d-block small text-body-secondary">
                                {categoryPath(categories.data, item.category).join(" › ")}
                            </span>
                        </span>
                        <span>{formatPrice(item.price)}</span>
                        <Badge
                            bg={STATE_VARIANTS[item.state]}
                            text={["out_of_stock", "unavailable"].includes(item.state) ? "dark" : undefined}
                        >
                            {t(`state.${item.state}`)}
                        </Badge>
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <div className="d-flex flex-wrap align-items-center gap-2 mb-2">
                <h2 className="h4 me-auto mb-0">{t("manage.categories")}</h2>
                <Button
                    variant={categories.data.length ? "outline-primary" : "primary"}
                    onClick={() => setEditing("new")}
                >
                    {t("manage.newCategory")}
                </Button>
            </div>
            {categories.data.length === 0 && <Alert variant="secondary">{t("manage.noCategories")}</Alert>}
            <ListGroup>
                {categoryTree(categories.data).map(({ category, depth }) => (
                    <ListGroup.Item
                        key={category.id}
                        action
                        as="button"
                        type="button"
                        aria-label={t("manage.editCategory", { name: localized(category, "name") })}
                        onClick={() => setEditing(category)}
                        style={{ paddingLeft: `${1 + depth * 1.5}rem` }}
                    >
                        {localized(category, "name")}
                    </ListGroup.Item>
                ))}
            </ListGroup>
            {editing && (
                <CategoryModal
                    category={editing === "new" ? undefined : editing}
                    categories={categories.data}
                    onClose={() => setEditing(undefined)}
                />
            )}
        </>
    );
}

export default ManageCatalogue;
