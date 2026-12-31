import { useState } from "react";
import { ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import CollapsibleCard from "../../../components/CollapsibleCard";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { formatDate } from "../../../lib/helper";
import { useCorrectionsQuery, useDeliveriesQuery } from "../hooks/useShopQueries";
import { sizeName, StockRow } from "../utils/Stock";

/** The latest deliveries and corrections; loaded once the card is opened. */
function Bookings({ rows }: { rows: StockRow[] }) {
    const { t } = useTranslation("shop");
    const deliveries = useDeliveriesQuery();
    const corrections = useCorrectionsQuery();
    const name = (id: number) => {
        const row = rows.find((entry) => entry.id === id);
        return row ? sizeName(row) : t("history.unknown");
    };

    if (deliveries.isError || corrections.isError) {
        const retry = () => {
            void deliveries.refetch();
            void corrections.refetch();
        };
        return <LoadError message={t("loadError")} onRetry={retry} />;
    }
    if (deliveries.isPending || corrections.isPending) return <LoadingIndicator />;

    return (
        <>
            <h3 className="h6">{t("history.deliveries")}</h3>
            {deliveries.data.length === 0 && <p className="text-body-secondary">{t("history.none")}</p>}
            <ListGroup variant="flush" className="mb-3">
                {deliveries.data.map((delivery) => (
                    <ListGroup.Item key={delivery.id} className="px-0">
                        <span className="fw-semibold">{formatDate(delivery.received_on)}</span>
                        {delivery.note && <span className="ms-2 text-body-secondary">{delivery.note}</span>}
                        <div className="small">
                            {delivery.lines.map((line) => `${line.quantity} × ${name(line.variant)}`).join(", ")}
                        </div>
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <h3 className="h6">{t("history.corrections")}</h3>
            {corrections.data.length === 0 && <p className="text-body-secondary mb-0">{t("history.none")}</p>}
            <ListGroup variant="flush">
                {corrections.data.map((correction) => (
                    <ListGroup.Item key={correction.id} className="px-0">
                        <span className="fw-semibold">
                            {correction.quantity > 0 ? "+" : ""}
                            {correction.quantity} × {name(correction.variant)}
                        </span>
                        <div className="small text-body-secondary">
                            {formatDate(correction.created)} · {correction.reason}
                        </div>
                    </ListGroup.Item>
                ))}
            </ListGroup>
        </>
    );
}

function RecentBookings({ rows }: { rows: StockRow[] }) {
    const { t } = useTranslation("shop");
    const [open, setOpen] = useState(false);
    return (
        <CollapsibleCard title={t("history.title")} open={open} onToggle={setOpen}>
            {open && <Bookings rows={rows} />}
        </CollapsibleCard>
    );
}

export default RecentBookings;
