import { useState } from "react";
import { Alert, Badge, Button, Col, Form, ListGroup, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import SearchInput from "../../../components/SearchInput";
import { useSearchParam } from "../../../hooks/useUrlState";
import { formatDate, matchesSearch } from "../../../lib/helper";
import { useCategoriesQuery } from "../hooks/useShopQueries";
import { categoryPath, withDescendants } from "../utils/Shop";
import { free, sizeName, StockRow, toRestock } from "../utils/Stock";
import BulkStockModal from "./BulkStockModal";
import CategoryOptions from "./CategoryOptions";
import SizeStockModal from "./SizeStockModal";

const PAGE_SIZES = [10, 20, 50, 100];
const DEFAULT_SIZE = 20;

/** Every size with its amounts, narrowed down and in pages; several can be changed at once. */
function StockList({ rows }: { rows: StockRow[] }) {
    const { t } = useTranslation(["shop", "common"]);
    const categories = useCategoriesQuery();
    const [search, setSearch] = useSearchParam("q");
    const [chosen, setCategory] = useSearchParam("category");
    const [show, setShow] = useSearchParam("show");
    const [sizeChosen, setSize] = useSearchParam("size");
    const [pageChosen, setPage] = useState(1);
    const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
    const [editing, setEditing] = useState<StockRow>();
    const [changing, setChanging] = useState(false);

    const all = categories.data ?? [];
    const category = all.find((entry) => String(entry.id) === chosen);
    const ids = category && withDescendants(all, category.id);
    const low = new Set(toRestock(rows).map((row) => row.id));
    const matching = rows.filter(
        (row) =>
            (!ids || ids.has(row.category)) &&
            (show !== "restock" || low.has(row.id)) &&
            (show !== "none" || free(row) <= 0) &&
            matchesSearch([sizeName(row), ...categoryPath(all, row.category)].join("\n"), search),
    );
    const size = PAGE_SIZES.find((entry) => String(entry) === sizeChosen) ?? DEFAULT_SIZE;
    const pages = Math.max(Math.ceil(matching.length / size), 1);
    const page = Math.min(pageChosen, pages);
    // Only those still there count, such as after a size was removed.
    const picked = rows.filter((row) => selected.has(row.id)).map((row) => row.id);

    /** A new filter starts at its first page. */
    const filter = (set: (value: string) => void) => (value: string) => {
        setPage(1);
        set(value);
    };

    function toggle(id: number, on: boolean) {
        const next = new Set(selected);
        if (on) next.add(id);
        else next.delete(id);
        setSelected(next);
    }

    return (
        <>
            <Row className="g-2 mb-3 align-items-end">
                <Col xs={12} md={4}>
                    <SearchInput
                        value={search}
                        onChange={filter(setSearch)}
                        label={t("bulk.search")}
                        placeholder={t("bulk.searchPlaceholder")}
                    />
                </Col>
                <Form.Group as={Col} xs={12} md={4} controlId="stock-category">
                    <Form.Label>{t("category")}</Form.Label>
                    <Form.Select value={category?.id ?? ""} onChange={(e) => filter(setCategory)(e.target.value)}>
                        <option value="">{t("allCategories")}</option>
                        <CategoryOptions categories={all} />
                    </Form.Select>
                </Form.Group>
                <Form.Group as={Col} xs={12} md={4} controlId="stock-show">
                    <Form.Label>{t("process.show")}</Form.Label>
                    <Form.Select value={show} onChange={(e) => filter(setShow)(e.target.value)}>
                        <option value="">{t("bulk.all")}</option>
                        <option value="restock">{t("bulk.restock", { count: low.size })}</option>
                        <option value="none">{t("bulk.noneFree")}</option>
                    </Form.Select>
                </Form.Group>
            </Row>

            <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
                <span className="me-auto" role="status">
                    {t("bulk.selected", { count: picked.length })}
                </span>
                <Button
                    variant="outline-secondary"
                    size="sm"
                    disabled={matching.length === 0}
                    onClick={() => setSelected(new Set([...picked, ...matching.map((row) => row.id)]))}
                >
                    {t("bulk.selectAll", { count: matching.length })}
                </Button>
                {picked.length > 0 && (
                    <>
                        <Button variant="outline-secondary" size="sm" onClick={() => setSelected(new Set())}>
                            {t("bulk.clear")}
                        </Button>
                        <Button size="sm" onClick={() => setChanging(true)}>
                            {t("bulk.change")}
                        </Button>
                    </>
                )}
            </div>

            {matching.length === 0 && <Alert variant="secondary">{t("search.none")}</Alert>}
            <ListGroup className="mb-3">
                {matching.slice((page - 1) * size, page * size).map((row) => (
                    <ListGroup.Item key={row.id} className="d-flex align-items-center gap-3">
                        <Form.Check
                            type="checkbox"
                            id={`stock-select-${row.id}`}
                            aria-label={t("bulk.select", { name: sizeName(row) })}
                            checked={selected.has(row.id)}
                            onChange={(e) => toggle(row.id, e.target.checked)}
                        />
                        <span className="me-auto">
                            <span className="d-block fw-semibold">{sizeName(row)}</span>
                            <span className="d-block small">
                                {t("stock.amounts", {
                                    onHand: row.on_hand,
                                    reserved: row.reserved,
                                    free: Math.max(free(row), 0),
                                    minimum: row.minimum,
                                })}
                            </span>
                            {row.expected_on && (
                                <span className="d-block small text-body-secondary">
                                    {t("expected", { date: formatDate(row.expected_on) })}
                                </span>
                            )}
                            {low.has(row.id) && (
                                <Badge bg="warning" text="dark">
                                    {t("stock.missing", { count: row.minimum - free(row) })}
                                </Badge>
                            )}
                            {!row.active && <Badge bg="secondary">{t("stock.inactive")}</Badge>}
                        </span>
                        <Button
                            variant="outline-secondary"
                            size="sm"
                            aria-label={t("stock.edit", { name: sizeName(row) })}
                            onClick={() => setEditing(row)}
                        >
                            <i className="bi bi-pencil" aria-hidden="true" />
                        </Button>
                    </ListGroup.Item>
                ))}
            </ListGroup>

            <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-4">
                <Form.Group controlId="stock-size" className="d-flex align-items-center gap-2">
                    <Form.Label className="mb-0">{t("bulk.pageSize")}</Form.Label>
                    <Form.Select
                        size="sm"
                        className="w-auto"
                        value={size}
                        onChange={(e) => filter(setSize)(e.target.value)}
                    >
                        {PAGE_SIZES.map((entry) => (
                            <option key={entry} value={entry}>
                                {entry}
                            </option>
                        ))}
                    </Form.Select>
                </Form.Group>
                {pages > 1 && (
                    <div className="d-flex align-items-center gap-2">
                        <Button
                            variant="outline-secondary"
                            size="sm"
                            aria-label={t("bulk.previous")}
                            disabled={page === 1}
                            onClick={() => setPage(page - 1)}
                        >
                            <i className="bi bi-chevron-left" aria-hidden="true" />
                        </Button>
                        <span>{t("bulk.page", { page, pages })}</span>
                        <Button
                            variant="outline-secondary"
                            size="sm"
                            aria-label={t("bulk.next")}
                            disabled={page === pages}
                            onClick={() => setPage(page + 1)}
                        >
                            <i className="bi bi-chevron-right" aria-hidden="true" />
                        </Button>
                    </div>
                )}
            </div>

            {editing && <SizeStockModal row={editing} onClose={() => setEditing(undefined)} />}
            {changing && (
                <BulkStockModal
                    ids={picked}
                    onClose={() => setChanging(false)}
                    onDone={() => {
                        setChanging(false);
                        setSelected(new Set());
                    }}
                />
            )}
        </>
    );
}

export default StockList;
