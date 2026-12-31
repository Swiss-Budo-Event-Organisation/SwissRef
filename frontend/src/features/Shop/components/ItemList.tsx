import { Alert, Badge, Card, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCategoriesQuery, useItemsQuery } from "../hooks/useShopQueries";
import { categoryPath, formatPrice, localized, withDescendants } from "../utils/Shop";
import CategoryOptions from "./CategoryOptions";

/** The items of the shop, narrowed down by category; the choice is kept in the address. */
function ItemList() {
    const { t } = useTranslation("shop");
    const items = useItemsQuery();
    const categories = useCategoriesQuery();
    const [params, setParams] = useSearchParams();

    if (items.isError || categories.isError) {
        const retry = () => {
            void items.refetch();
            void categories.refetch();
        };
        return <LoadError message={t("loadError")} onRetry={retry} />;
    }
    if (items.isPending || categories.isPending) return <LoadingIndicator />;

    // Those who keep the catalogue also get the hidden items, which the shop does not show.
    const offered = items.data.filter((item) => item.state !== "hidden");
    if (offered.length === 0) return <Alert variant="secondary">{t("empty")}</Alert>;

    const category = categories.data.find((entry) => String(entry.id) === params.get("category"));
    const ids = category && withDescendants(categories.data, category.id);
    const shown = ids ? offered.filter((item) => ids.has(item.category)) : offered;

    return (
        <>
            <Form.Group controlId="shop-category" className="mb-3 col-md-6 col-lg-4">
                <Form.Label>{t("category")}</Form.Label>
                <Form.Select
                    value={category?.id ?? ""}
                    onChange={(e) => setParams(e.target.value ? { category: e.target.value } : {}, { replace: true })}
                >
                    <option value="">{t("allCategories")}</option>
                    <CategoryOptions categories={categories.data} />
                </Form.Select>
            </Form.Group>
            {shown.length === 0 && <Alert variant="secondary">{t("emptyCategory")}</Alert>}
            <Row xs={1} sm={2} lg={3} className="g-3">
                {shown.map((item) => (
                    <Col key={item.id}>
                        <Card className="h-100">
                            <Card.Header className="text-bg-primary">
                                {categoryPath(categories.data, item.category).join(" › ")}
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
        </>
    );
}

export default ItemList;
