import { Alert, Badge, Button, Card, Col, Form, Row, Spinner } from "react-bootstrap";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import SearchInput from "../../../components/SearchInput";
import { useSearchParam } from "../../../hooks/useUrlState";
import { matchesSearch } from "../../../lib/helper";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCategoriesQuery, useItemPagesQuery } from "../hooks/useShopQueries";
import { categoryPath, formatPrice, localized, withDescendants } from "../utils/Shop";
import CategoryOptions from "./CategoryOptions";

// Fewer matches than this make the next page load by itself.
const ENOUGH = 3;

/** The items of the shop, narrowed down by category; the choice is kept in the address. */
function ItemList() {
    const { t } = useTranslation("shop");
    const items = useItemPagesQuery();
    const categories = useCategoriesQuery();
    const [chosen, setChosen] = useSearchParam("category");
    const [search, setSearch] = useSearchParam("q");

    // Hooks come first: the items are narrowed down before anything may return.
    const all = categories.data ?? [];
    const offered = items.data?.pages.flatMap((page) => page.results) ?? [];
    const category = all.find((entry) => String(entry.id) === chosen);
    const ids = category && withDescendants(all, category.id);
    // The path names the categories above too, so their names find what is in them.
    const shown = offered.filter(
        (item) =>
            (!ids || ids.has(item.category)) &&
            matchesSearch(
                [...categoryPath(all, item.category), localized(item, "name"), localized(item, "description")].join(
                    "\n",
                ),
                search,
            ),
    );
    const more = items.hasNextPage;
    const loading = items.isFetchingNextPage;
    // With next to nothing to show, look further by itself; not again after a failure.
    const wanting = Boolean(categories.data) && shown.length < ENOUGH && more && !items.isFetching;
    const failed = items.isFetchNextPageError;
    const { fetchNextPage } = items;
    // Counted too: a page can arrive without a render in between that says it is being fetched.
    const loaded = items.data?.pages.length;
    useEffect(() => {
        if (wanting && !failed) void fetchNextPage();
    }, [wanting, failed, loaded, fetchNextPage]);

    if ((items.isError && !items.data) || categories.isError) {
        const retry = () => {
            void items.refetch();
            void categories.refetch();
        };
        return <LoadError message={t("loadError")} onRetry={retry} />;
    }
    if (items.isPending || categories.isPending) return <LoadingIndicator />;
    if (offered.length === 0 && !more) return <Alert variant="secondary">{t("empty")}</Alert>;

    return (
        <>
            <Row className="g-2 mb-3 align-items-end">
                <Form.Group as={Col} xs={12} md={6} lg={4} controlId="shop-category">
                    <Form.Label>{t("category")}</Form.Label>
                    <Form.Select value={category?.id ?? ""} onChange={(e) => setChosen(e.target.value)}>
                        <option value="">{t("allCategories")}</option>
                        <CategoryOptions categories={all} />
                    </Form.Select>
                </Form.Group>
                <Col xs={12} md={6} lg={4}>
                    <SearchInput
                        value={search}
                        onChange={setSearch}
                        label={t("search.label")}
                        placeholder={t("search.placeholder")}
                    />
                </Col>
            </Row>
            {shown.length === 0 && !more && (
                <Alert variant="secondary">{search ? t("search.none") : t("emptyCategory")}</Alert>
            )}
            <Row xs={1} sm={2} lg={3} className="g-3">
                {shown.map((item) => (
                    <Col key={item.id}>
                        <Card className="h-100">
                            <Card.Header className="text-bg-primary">
                                {categoryPath(all, item.category).join(" › ")}
                            </Card.Header>
                            <Card.Body className="d-flex flex-column align-items-start gap-2">
                                <Card.Title as="h2" className="h5 mb-0">
                                    {localized(item, "name")}
                                </Card.Title>
                                <span>{formatPrice(item.price)}</span>
                                {item.state === "out_of_stock" && (
                                    <Badge bg="secondary">{t("state.out_of_stock")}</Badge>
                                )}
                                {item.state === "unavailable" && (
                                    <Badge bg="warning" text="dark">
                                        {t("state.unavailable")}
                                    </Badge>
                                )}
                                {/* stretched-link makes the whole card open the item. */}
                                <Link
                                    to={`/shop/items/${item.id}`}
                                    className="btn btn-outline-primary stretched-link mt-auto align-self-end"
                                >
                                    {t("card.open")}
                                    <span className="visually-hidden">: {localized(item, "name")}</span>
                                </Link>
                            </Card.Body>
                        </Card>
                    </Col>
                ))}
            </Row>
            <div className="text-center mt-3">
                <p className="text-body-secondary small mb-2" role="status">
                    {loading && (
                        <>
                            <Spinner animation="border" size="sm" className="me-2" aria-hidden="true" />
                            {t("more.loading")}
                        </>
                    )}
                    {!loading && more && (search || category) && t("more.notAll")}
                </p>
                {failed && <Alert variant="danger">{t("loadError")}</Alert>}
                {more && (
                    <Button variant="outline-primary" onClick={() => void fetchNextPage()} disabled={items.isFetching}>
                        {t("more.load")}
                    </Button>
                )}
            </div>
        </>
    );
}

export default ItemList;
