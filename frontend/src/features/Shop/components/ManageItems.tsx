import { Alert, Badge, Col, Form, ListGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import SearchInput from "../../../components/SearchInput";
import { useSearchParam } from "../../../hooks/useUrlState";
import { matchesSearch } from "../../../lib/helper";
import { usePaging } from "../hooks/usePaging";
import { Category, categoryPath, formatPrice, Item, ItemState, localized, withDescendants } from "../utils/Shop";
import CategoryOptions from "./CategoryOptions";
import PageControls from "./PageControls";

const STATE_VARIANTS: Record<ItemState, string> = {
    available: "success",
    out_of_stock: "info",
    unavailable: "warning",
    hidden: "secondary",
};

/** Every item, narrowed down and in pages, each opening to be edited. */
function ManageItems({ items, categories }: { items: Item[]; categories: Category[] }) {
    const { t } = useTranslation("shop");
    const [search, setSearch] = useSearchParam("q");
    const [chosen, setCategory] = useSearchParam("category");
    const [state, setState] = useSearchParam("show");
    const category = categories.find((entry) => String(entry.id) === chosen);
    const ids = category && withDescendants(categories, category.id);
    const matching = items.filter(
        (item) =>
            (!ids || ids.has(item.category)) &&
            (!state || item.state === state) &&
            matchesSearch(
                [
                    ...categoryPath(categories, item.category),
                    localized(item, "name"),
                    localized(item, "description"),
                ].join("\n"),
                search,
            ),
    );
    const paging = usePaging(matching);

    /** A new filter starts at its first page. */
    const filter = (set: (value: string) => void) => (value: string) => {
        paging.toFirst();
        set(value);
    };

    if (items.length === 0) return <Alert variant="secondary">{t("empty")}</Alert>;
    return (
        <>
            <Row className="g-2 mb-3 align-items-end">
                <Col xs={12} md={4}>
                    <SearchInput
                        value={search}
                        onChange={filter(setSearch)}
                        label={t("search.label")}
                        placeholder={t("search.placeholder")}
                    />
                </Col>
                <Form.Group as={Col} xs={12} md={4} controlId="manage-category">
                    <Form.Label>{t("category")}</Form.Label>
                    <Form.Select value={category?.id ?? ""} onChange={(e) => filter(setCategory)(e.target.value)}>
                        <option value="">{t("allCategories")}</option>
                        <CategoryOptions categories={categories} />
                    </Form.Select>
                </Form.Group>
                <Form.Group as={Col} xs={12} md={4} controlId="manage-state">
                    <Form.Label>{t("form.state")}</Form.Label>
                    <Form.Select value={state} onChange={(e) => filter(setState)(e.target.value)}>
                        <option value="">{t("manage.anyState")}</option>
                        {(Object.keys(STATE_VARIANTS) as ItemState[]).map((entry) => (
                            <option key={entry} value={entry}>
                                {t(`state.${entry}`)}
                            </option>
                        ))}
                    </Form.Select>
                </Form.Group>
            </Row>
            {matching.length === 0 && <Alert variant="secondary">{t("search.none")}</Alert>}
            <ListGroup className="mb-3">
                {paging.shown.map((item) => (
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
                                {categoryPath(categories, item.category).join(" › ")}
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
            <PageControls {...paging.controls} />
        </>
    );
}

export default ManageItems;
