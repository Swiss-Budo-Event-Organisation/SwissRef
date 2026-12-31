import { useState } from "react";
import { Button, Nav } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useSearchParam } from "../../../hooks/useUrlState";
import { useCategoriesQuery, useItemsQuery } from "../hooks/useShopQueries";
import CategoryModal from "./CategoryModal";
import ManageCategories from "./ManageCategories";
import ManageItems from "./ManageItems";

const TABS = ["items", "categories"] as const;

/** All items and categories, in a tab each, for those who keep the catalogue. */
function ManageCatalogue() {
    const { t } = useTranslation("shop");
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    const [chosenTab, setTab] = useSearchParam("tab");
    const tab = TABS.find((entry) => entry === chosenTab) ?? "items";
    const [adding, setAdding] = useState(false);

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
            <Nav variant="tabs" activeKey={tab} onSelect={(key) => key && setTab(key)} className="mb-3" role="tablist">
                {TABS.map((key) => (
                    <Nav.Item key={key} role="presentation">
                        <Nav.Link eventKey={key} id={`manage-tab-${key}`} aria-controls="manage-panel">
                            {t(`manage.${key}`)}
                        </Nav.Link>
                    </Nav.Item>
                ))}
            </Nav>
            <div role="tabpanel" id="manage-panel" aria-labelledby={`manage-tab-${tab}`}>
                <div className="d-flex justify-content-end mb-3">
                    {tab === "items" && categories.data.length > 0 && (
                        <Link to="/shop/manage/items/new" className="btn btn-primary">
                            {t("manage.newItem")}
                        </Link>
                    )}
                    {(tab === "categories" || categories.data.length === 0) && (
                        <Button onClick={() => setAdding(true)}>{t("manage.newCategory")}</Button>
                    )}
                </div>
                {tab === "items" ? (
                    <ManageItems items={items.data} categories={categories.data} />
                ) : (
                    <ManageCategories categories={categories.data} />
                )}
            </div>
            {adding && <CategoryModal categories={categories.data} onClose={() => setAdding(false)} />}
        </>
    );
}

export default ManageCatalogue;
