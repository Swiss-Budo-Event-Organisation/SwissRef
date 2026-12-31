import { useState } from "react";
import { Alert, Badge, Button, Card, Form, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useConfirm } from "../../../hooks/useConfirm";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { useCancelOrderMutation, useCollectionEventsQuery, useOrdersQuery } from "../hooks/useShopQueries";
import { eventLabel } from "../utils/Collection";
import { lineName, Order, OrderLine, outstanding, STATUS_COLOURS } from "../utils/Orders";
import { formatPrice } from "../utils/Shop";
import BookingModal from "./BookingModal";
import CollectionChoice from "./CollectionChoice";

/** Asks how many of several pieces to cancel. */
function CancelPiecesModal({ order, line, onClose }: { order: number; line: OrderLine; onClose: () => void }) {
    const { t } = useTranslation("shop");
    const cancel = useCancelOrderMutation();
    const [quantity, setQuantity] = useState(String(outstanding(line)));
    const [errors, setErrors] = useState<FieldErrors>({});

    async function submit() {
        setErrors({});
        try {
            await cancel.mutateAsync({ id: order, lines: [{ id: line.id, quantity: Number(quantity) }] });
            toast.success(t("orders.cancelled"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    return (
        <BookingModal
            title={t("orders.cancelItemTitle", { name: lineName(line) })}
            submitLabel={t("orders.cancelItem")}
            errors={errors}
            busy={cancel.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            <FormField id="cancel-quantity" label={t("orders.howMany")} errors={errors.lines}>
                <Form.Control
                    type="number"
                    inputMode="numeric"
                    min={1}
                    max={outstanding(line)}
                    value={quantity}
                    onChange={(e) => setQuantity(e.target.value)}
                />
            </FormField>
        </BookingModal>
    );
}

function OrderCard({ order }: { order: Order }) {
    const { t } = useTranslation("shop");
    const cancel = useCancelOrderMutation();
    const events = useCollectionEventsQuery();
    const { confirm, dialog } = useConfirm();
    const [pieces, setPieces] = useState<OrderLine>();
    const placed = order.status === "placed";
    const open = placed || order.status === "in_progress";

    async function cancelNow(line?: OrderLine) {
        const agreed = await confirm({
            title: line
                ? t("orders.cancelItemTitle", { name: lineName(line) })
                : t("orders.cancelOrderTitle", { number: order.id }),
            confirmLabel: line ? t("orders.cancelItem") : t("orders.cancelOrder"),
            cancelLabel: t("orders.keep"),
        });
        if (!agreed) return;
        try {
            await cancel.mutateAsync({ id: order.id, lines: line && [{ id: line.id, quantity: 1 }] });
            toast.success(t("orders.cancelled"));
        } catch (error) {
            toast.error(fieldErrors(error).general?.[0] ?? t("orders.cancelFailed"));
        }
    }

    /** How far the goods of an open order are. */
    const progress = (line: OrderLine) => {
        const left = outstanding(line);
        if (!open || left === 0) return undefined;
        if (line.reserved >= left) return t("orders.ready");
        return line.reserved > 0 ? t("orders.partly", { ready: line.reserved, count: left }) : t("orders.waiting");
    };

    return (
        <Card className="mb-3">
            <Card.Header className="d-flex flex-wrap align-items-center gap-2">
                <h2 className="h5 mb-0 me-auto">
                    {t("orders.heading", { number: order.id, date: formatDate(order.created) })}
                </h2>
                <Badge bg={STATUS_COLOURS[order.status]} text={order.status === "in_progress" ? "dark" : undefined}>
                    {t(`orders.status.${order.status}`)}
                </Badge>
            </Card.Header>
            <ListGroup variant="flush">
                {order.lines.map((line) => (
                    <ListGroup.Item key={line.id} className="d-flex flex-wrap align-items-center gap-2">
                        <span className="me-auto">
                            <span className="d-block fw-semibold">
                                {line.quantity - line.cancelled || line.quantity} × {lineName(line)}
                            </span>
                            {line.personalisation && <span className="d-block small">“{line.personalisation}”</span>}
                            <span className="d-block small">{formatPrice(line.price)}</span>
                            {line.handed_over > 0 && (
                                <span className="d-block small text-body-secondary">
                                    {t("orders.handedOver", { count: line.handed_over })}
                                </span>
                            )}
                            {progress(line) && (
                                <span className="d-block small text-body-secondary">{progress(line)}</span>
                            )}
                            {line.cancelled > 0 && (
                                <span className="d-block small text-body-secondary">
                                    {t("orders.cancelledPieces", { count: line.cancelled })}
                                </span>
                            )}
                        </span>
                        {placed && line.quantity > line.cancelled && (
                            <Button
                                variant="outline-danger"
                                size="sm"
                                aria-label={t("orders.cancelItemTitle", { name: lineName(line) })}
                                onClick={() =>
                                    line.quantity - line.cancelled > 1 ? setPieces(line) : void cancelNow(line)
                                }
                            >
                                {t("orders.cancelItem")}
                            </Button>
                        )}
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <Card.Body className="d-flex flex-wrap align-items-center gap-2">
                {placed && (events.data?.length || order.event) ? (
                    <CollectionChoice order={order} events={events.data ?? []} />
                ) : (
                    order.event && (
                        <span className="w-100 small">
                            {order.event.available
                                ? t("collection.at", { event: eventLabel(order.event) })
                                : t("collection.lost", { event: order.event.name })}
                        </span>
                    )
                )}
                <span className="me-auto">{t("order.total", { total: formatPrice(order.total) })}</span>
                {placed && (
                    <Button variant="outline-danger" onClick={() => void cancelNow()}>
                        {t("orders.cancelOrder")}
                    </Button>
                )}
                {order.cancel_reason && (
                    <span className="w-100 small">{t("orders.reason", { reason: order.cancel_reason })}</span>
                )}
                {order.remark && <span className="w-100 small text-pre-line">{order.remark}</span>}
            </Card.Body>
            {pieces && <CancelPiecesModal order={order.id} line={pieces} onClose={() => setPieces(undefined)} />}
            {dialog}
        </Card>
    );
}

/** The orders of the user, the latest first. */
function OrderList() {
    const { t } = useTranslation(["shop", "common"]);
    const orders = useOrdersQuery();

    if (orders.isError && !orders.data)
        return <LoadError message={t("loadError")} onRetry={() => void orders.refetch()} />;
    if (orders.isPending) return <LoadingIndicator />;
    // An order placed meanwhile moves one to the next page: show it once.
    const all = [...new Map(orders.data.pages.flatMap((page) => page.results).map((o) => [o.id, o])).values()];
    if (all.length === 0) return <Alert variant="secondary">{t("orders.none")}</Alert>;
    return (
        <>
            {all.map((order) => (
                <OrderCard key={order.id} order={order} />
            ))}
            {orders.hasNextPage && (
                <div className="text-center">
                    <Button
                        variant="outline-primary"
                        onClick={() => void orders.fetchNextPage()}
                        disabled={orders.isFetchingNextPage}
                    >
                        {orders.isFetchingNextPage ? t("common:loading") : t("orders.loadOlder")}
                    </Button>
                </div>
            )}
        </>
    );
}

export default OrderList;
