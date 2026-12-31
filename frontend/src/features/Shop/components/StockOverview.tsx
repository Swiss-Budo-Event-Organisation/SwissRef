import { useState } from "react";
import { Alert, Badge, Button, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { formatDate } from "../../../lib/helper";
import { useMadeToOrderQuery, useStockQuery } from "../hooks/useShopQueries";
import { downloadMadeToOrder } from "../utils/Processing";
import { free, sizeName, StockRow, toRestock } from "../utils/Stock";
import CorrectionModal from "./CorrectionModal";
import DeliveryModal from "./DeliveryModal";
import RecentBookings from "./RecentBookings";
import SizeStockModal from "./SizeStockModal";

/** The stock of every size, what to restock and the bookings. */
function StockOverview() {
    const { t } = useTranslation("shop");
    const stock = useStockQuery();
    const madeToOrder = useMadeToOrderQuery();
    const [booking, setBooking] = useState<"delivery" | "correction">();
    const [editing, setEditing] = useState<StockRow>();

    if (stock.isError) return <LoadError message={t("loadError")} onRetry={() => void stock.refetch()} />;
    if (stock.isPending) return <LoadingIndicator />;
    const ordered = madeToOrder.data?.length ?? 0;
    if (stock.data.length === 0 && ordered === 0) return <Alert variant="secondary">{t("stock.empty")}</Alert>;

    const missing = toRestock(stock.data);
    const expected = (row: StockRow) =>
        row.expected_on && (
            <span className="d-block small text-body-secondary">
                {t("expected", { date: formatDate(row.expected_on) })}
            </span>
        );
    const close = () => setBooking(undefined);

    return (
        <>
            <div className="d-flex flex-wrap gap-2 mb-4">
                <Button onClick={() => setBooking("delivery")}>{t("stock.delivery")}</Button>
                <Button variant="outline-primary" onClick={() => setBooking("correction")}>
                    {t("stock.correction")}
                </Button>
                {ordered > 0 && (
                    <Button
                        variant="outline-secondary"
                        onClick={() => downloadMadeToOrder().catch(() => toast.error(t("loadError")))}
                    >
                        <i className="bi bi-download me-1" aria-hidden="true" />
                        {t("stock.export", { count: ordered })}
                    </Button>
                )}
            </div>

            <h2 className="h4">{t("stock.restock")}</h2>
            {missing.length === 0 ? (
                <p className="text-body-secondary mb-4">{t("stock.nothingToRestock")}</p>
            ) : (
                <ListGroup className="mb-4" aria-label={t("stock.restock")}>
                    {missing.map((row) => (
                        <ListGroup.Item key={row.id} className="d-flex flex-wrap align-items-center gap-2">
                            <span className="me-auto">
                                {sizeName(row)}
                                {expected(row)}
                            </span>
                            <Badge bg="warning" text="dark">
                                {t("stock.missing", { count: row.minimum - free(row) })}
                            </Badge>
                        </ListGroup.Item>
                    ))}
                </ListGroup>
            )}

            <h2 className="h4">{t("stock.all")}</h2>
            <ListGroup className="mb-4">
                {stock.data.map((row) => (
                    <ListGroup.Item
                        key={row.id}
                        action
                        as="button"
                        type="button"
                        aria-label={t("stock.edit", { name: sizeName(row) })}
                        onClick={() => setEditing(row)}
                        className="d-flex flex-wrap align-items-center gap-2"
                    >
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
                            {expected(row)}
                        </span>
                        {!row.active && <Badge bg="secondary">{t("stock.inactive")}</Badge>}
                    </ListGroup.Item>
                ))}
            </ListGroup>

            <RecentBookings rows={stock.data} />

            {booking === "delivery" && <DeliveryModal rows={stock.data} onClose={close} />}
            {booking === "correction" && <CorrectionModal rows={stock.data} onClose={close} />}
            {editing && <SizeStockModal row={editing} onClose={() => setEditing(undefined)} />}
        </>
    );
}

export default StockOverview;
