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
                            <Card.Body>
                                <Card.Subtitle className="small text-body-secondary mb-1">
                                    {categoryPath(categories.data, item.category).join(" › ")}
                                </Card.Subtitle>
                                <Card.Title as="h2" className="h5">
                                    <Link to={`/shop/items/${item.id}`} className="stretched-link">
                                        {localized(item, "name")}
                                    </Link>
                                </Card.Title>
                                <p className="mb-0">{formatPrice(item.price)}</p>
                                {item.state === "unavailable" && (
                                    <Badge bg="warning" text="dark" className="mt-2">
                                        {t("state.unavailable")}
                                    </Badge>
                                )}
                            </Card.Body>
                        </Card>
                    </Col>
                ))}
            </Row>
        </>
    );
}

export default ItemList;
