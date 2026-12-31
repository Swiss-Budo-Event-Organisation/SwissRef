import { useState } from "react";
import { Alert, Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useMadeToOrderQuery, useStockQuery } from "../hooks/useShopQueries";
import { downloadMadeToOrder } from "../utils/Processing";
import CorrectionModal from "./CorrectionModal";
import DeliveryModal from "./DeliveryModal";
import RecentBookings from "./RecentBookings";
import StockList from "./StockList";

/** The stock of every size, what to restock and the bookings. */
function StockOverview() {
    const { t } = useTranslation("shop");
    const stock = useStockQuery();
    const madeToOrder = useMadeToOrderQuery();
    const [booking, setBooking] = useState<"delivery" | "correction">();

    if (stock.isError) return <LoadError message={t("loadError")} onRetry={() => void stock.refetch()} />;
    if (stock.isPending) return <LoadingIndicator />;
    const ordered = madeToOrder.data?.length ?? 0;
    if (stock.data.length === 0 && ordered === 0) return <Alert variant="secondary">{t("stock.empty")}</Alert>;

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

            <h2 className="h4">{t("stock.all")}</h2>
            <StockList rows={stock.data} />

            <RecentBookings rows={stock.data} />

            {booking === "delivery" && <DeliveryModal rows={stock.data} onClose={close} />}
            {booking === "correction" && <CorrectionModal rows={stock.data} onClose={close} />}
        </>
    );
}

export default StockOverview;
