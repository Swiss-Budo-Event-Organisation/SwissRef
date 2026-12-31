import { useState } from "react";
import { Alert, Col, ListGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import SearchInput from "../../../components/SearchInput";
import { useSearchParam } from "../../../hooks/useUrlState";
import { matchesSearch } from "../../../lib/helper";
import { usePaging } from "../hooks/usePaging";
import { Category, categoryPath, categoryTree, localized } from "../utils/Shop";
import CategoryModal from "./CategoryModal";
import PageControls from "./PageControls";

/** The categories as a tree, narrowed down and in pages, each opening to be edited. */
function ManageCategories({ categories }: { categories: Category[] }) {
    const { t } = useTranslation("shop");
    const [search, setSearch] = useSearchParam("cq");
    const [editing, setEditing] = useState<Category>();
    // The names above a category find it too.
    const matching = categoryTree(categories).filter(({ category }) =>
        matchesSearch(categoryPath(categories, category.id).join("\n"), search),
    );
    const paging = usePaging(matching, "csize");

    if (categories.length === 0) return <Alert variant="secondary">{t("manage.noCategories")}</Alert>;
    return (
        <>
            <Row className="g-2 mb-3">
                <Col xs={12} md={4}>
                    <SearchInput
                        value={search}
                        onChange={(value) => {
                            paging.toFirst();
                            setSearch(value);
                        }}
                        label={t("manage.searchCategories")}
                        placeholder={t("manage.categoryName")}
                    />
                </Col>
            </Row>
            {matching.length === 0 && <Alert variant="secondary">{t("search.none")}</Alert>}
            <ListGroup className="mb-3">
                {paging.shown.map(({ category, depth }) => (
                    <ListGroup.Item
                        key={category.id}
                        action
                        as="button"
                        type="button"
                        aria-label={t("manage.editCategory", { name: localized(category, "name") })}
                        onClick={() => setEditing(category)}
                        style={{ paddingLeft: `${1 + depth * 1.5}rem` }}
                    >
                        <span className="d-block">{localized(category, "name")}</span>
                        {/* Also said on a page or a search result that lacks the category above. */}
                        {depth > 0 && (
                            <span className="d-block small text-body-secondary">
                                {categoryPath(categories, category.id).slice(0, -1).join(" › ")}
                            </span>
                        )}
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <PageControls {...paging.controls} />
            {editing && (
                <CategoryModal category={editing} categories={categories} onClose={() => setEditing(undefined)} />
            )}
        </>
    );
}

export default ManageCategories;
