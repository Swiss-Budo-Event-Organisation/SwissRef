import { useState } from "react";
import { Alert, Badge, Button, Card, Form, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import FormField from "../../../components/FormField";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import {
    useCollectionEventsQuery,
    useManagedOrdersQuery,
    useOrderActionMutation,
    useSetOrderEventMutation,
} from "../hooks/useShopQueries";
import { useSearchParam } from "../../../hooks/useUrlState";
import { CollectionEvent, eventLabel } from "../utils/Collection";
import { lineName, OrderLine, outstanding, Pieces, STATUS_COLOURS } from "../utils/Orders";
import { ManagedOrder, OrderAction, OrderFilter } from "../utils/Processing";
import BookingModal from "./BookingModal";
import CollectionSelect from "./CollectionSelect";
import NoCollectionEvents from "./NoCollectionEvents";
import { PackingListButtons } from "./EventCollection";

/** Cancels pieces of an order with the reason its user is told. */
function ShopCancelModal({ order, onClose }: { order: ManagedOrder; onClose: () => void }) {
    const { t } = useTranslation("shop");
    const act = useOrderActionMutation();
    const lines = order.lines.filter((line) => outstanding(line) > 0);
    const [reason, setReason] = useState("");
    const [quantities, setQuantities] = useState<Record<number, string>>(() =>
        Object.fromEntries(lines.map((line) => [line.id, String(outstanding(line))])),
    );
    const [errors, setErrors] = useState<FieldErrors>({});

    async function submit() {
        if (!reason.trim()) {
            setErrors({ reason: [t("process.reasonNeeded")] });
            return;
        }
        setErrors({});
        const pieces: Pieces = lines
            .map((line) => ({ id: line.id, quantity: Number(quantities[line.id]) }))
            .filter((entry) => entry.quantity > 0);
        try {
            await act.mutateAsync({ id: order.id, action: "cancel", reason: reason.trim(), lines: pieces });
            toast.success(t("orders.cancelled"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    return (
        <BookingModal
            title={t("orders.cancelOrderTitle", { number: order.id })}
            submitLabel={t("process.cancelPieces")}
            errors={errors}
            busy={act.isPending}
            onSubmit={submit}
            onClose={onClose}
        >
            {lines.map((line) => (
                <FormField
                    key={line.id}
                    id={`shop-cancel-${line.id}`}
                    label={t("process.howManyOf", { name: lineName(line) })}
                >
                    <Form.Control
                        type="number"
                        inputMode="numeric"
                        min={0}
                        max={outstanding(line)}
                        value={quantities[line.id]}
                        onChange={(e) => setQuantities({ ...quantities, [line.id]: e.target.value })}
                    />
                </FormField>
            ))}
            <FormField
                id="shop-cancel-reason"
                label={t("process.reason")}
                errors={errors.reason}
                help={t("process.reasonHelp")}
                required
            >
                <Form.Control
                    value={reason}
                    maxLength={200}
                    onChange={(e) => setReason(e.target.value)}
                    isInvalid={Boolean(errors.reason)}
                />
            </FormField>
        </BookingModal>
    );
}

function ProcessCard({ order, events }: { order: ManagedOrder; events: CollectionEvent[] }) {
    const { t } = useTranslation("shop");
    const act = useOrderActionMutation();
    const move = useSetOrderEventMutation(true);
    const [cancelling, setCancelling] = useState(false);
    const open = order.status === "placed" || order.status === "in_progress";
    const inProgress = order.status === "in_progress";
    const ready = order.lines.some((line) => line.reserved > 0);

    async function run(action: OrderAction, done: string) {
        try {
            await act.mutateAsync(action);
            toast.success(done);
        } catch (error) {
            toast.error(fieldErrors(error).general?.[0] ?? t("process.failed"));
        }
    }

    const changeEvent = (event: number | null) =>
        move.mutateAsync({ id: order.id, event }).then(
            () => toast.success(t("collection.saved")),
            (error: unknown) => toast.error(fieldErrors(error).event?.[0] ?? t("process.failed")),
        );

    const handOver = (line?: OrderLine) =>
        run(
            { id: order.id, action: "handover", lines: line && [{ id: line.id, quantity: line.reserved }] },
            t("process.handedOver"),
        );

    /** What of a line is where. */
    const state = (line: OrderLine) =>
        [
            line.handed_over > 0 && t("orders.handedOver", { count: line.handed_over }),
            line.cancelled > 0 && t("orders.cancelledPieces", { count: line.cancelled }),
            open && outstanding(line) > 0 && t("process.ready", { ready: line.reserved, count: outstanding(line) }),
        ]
            .filter(Boolean)
            .join(" · ");

    return (
        <Card className="mb-3">
            <Card.Header className="d-flex flex-wrap align-items-center gap-2">
                <h2 className="h5 mb-0 me-auto">
                    {t("orders.heading", { number: order.id, date: formatDate(order.created) })}
                    <span className="d-block fs-6 fw-normal">{order.user_name}</span>
                </h2>
                <Badge bg={STATUS_COLOURS[order.status]} text={inProgress ? "dark" : undefined}>
                    {t(`orders.status.${order.status}`)}
                </Badge>
            </Card.Header>
            <ListGroup variant="flush">
                {order.lines.map((line) => (
                    <ListGroup.Item key={line.id} className="d-flex flex-wrap align-items-center gap-2">
                        <span className="me-auto">
                            <span className="d-block fw-semibold">
                                {line.quantity} × {lineName(line)}
                            </span>
                            {line.personalisation && <span className="d-block small">“{line.personalisation}”</span>}
                            <span className="d-block small text-body-secondary">{state(line)}</span>
                        </span>
                        {inProgress && line.reserved > 0 && (
                            <Button
                                variant="outline-primary"
                                size="sm"
                                aria-label={t("process.handOverOf", { name: lineName(line) })}
                                onClick={() => void handOver(line)}
                                disabled={act.isPending}
                            >
                                {t("process.handOver")}
                            </Button>
                        )}
                    </ListGroup.Item>
                ))}
            </ListGroup>
            {(open || order.remark || order.cancel_reason || order.event) && (
                <Card.Body className="d-flex flex-wrap align-items-center gap-2">
                    {order.remark && <span className="w-100 text-pre-line">{order.remark}</span>}
                    {order.cancel_reason && (
                        <span className="w-100 small">{t("orders.reason", { reason: order.cancel_reason })}</span>
                    )}
                    {open && (events.length > 0 || order.event) && (
                        <CollectionSelect
                            id={`process-event-${order.id}`}
                            events={events}
                            current={order.event}
                            onChange={(event) => void changeEvent(event)}
                            disabled={move.isPending}
                        />
                    )}
                    {!open && order.event && (
                        <span className="w-100 small">{t("collection.at", { event: eventLabel(order.event) })}</span>
                    )}
                    {order.status === "placed" && (
                        <Button
                            onClick={() => void run({ id: order.id, action: "start" }, t("process.started"))}
                            disabled={act.isPending}
                        >
                            {t("process.start")}
                        </Button>
                    )}
                    {inProgress && ready && (
                        <Button onClick={() => void handOver()} disabled={act.isPending}>
                            {t("process.handOverReady")}
                        </Button>
                    )}
                    {open && (
                        <Button variant="outline-danger" className="ms-auto" onClick={() => setCancelling(true)}>
                            {t("orders.cancelOrder")}
                        </Button>
                    )}
                </Card.Body>
            )}
            {cancelling && <ShopCancelModal order={order} onClose={() => setCancelling(false)} />}
        </Card>
    );
}

/** Everyone's orders, to start, hand over and cancel them. */
function ProcessOrders() {
    const { t } = useTranslation("shop");
    const [filter, setFilter] = useState<OrderFilter>("open");
    const [event, setEvent] = useSearchParam("event");
    const orders = useManagedOrdersQuery(filter, event);
    // Every marked event to filter by; those still to come to move orders to.
    const marked = useCollectionEventsQuery(true);
    const upcoming = useCollectionEventsQuery();

    let content;
    if (orders.isError) content = <LoadError message={t("loadError")} onRetry={() => void orders.refetch()} />;
    else if (orders.isPending) content = <LoadingIndicator />;
    else if (orders.data.length === 0) content = <Alert variant="secondary">{t("process.none")}</Alert>;
    else
        content = orders.data.map((order) => <ProcessCard key={order.id} order={order} events={upcoming.data ?? []} />);

    return (
        <>
            <Form.Group controlId="process-filter" className="mb-3 col-md-6 col-lg-4">
                <Form.Label>{t("process.show")}</Form.Label>
                <Form.Select value={filter} onChange={(e) => setFilter(e.target.value as OrderFilter)}>
                    <option value="open">{t("process.open")}</option>
                    <option value="completed">{t("orders.status.completed")}</option>
                    <option value="cancelled">{t("orders.status.cancelled")}</option>
                </Form.Select>
            </Form.Group>
            {(marked.data?.length || event) && (
                <Form.Group controlId="process-event" className="mb-3 col-md-6 col-lg-4">
                    <Form.Label>{t("collection.label")}</Form.Label>
                    <Form.Select value={event} onChange={(e) => setEvent(e.target.value)}>
                        <option value="">{t("collection.any")}</option>
                        {marked.data?.map((entry) => (
                            <option key={entry.id} value={entry.id}>
                                {eventLabel(entry)}
                            </option>
                        ))}
                    </Form.Select>
                </Form.Group>
            )}
            {upcoming.data?.length === 0 && <NoCollectionEvents />}
            {event && (
                <div className="d-flex flex-wrap gap-2 mb-3">
                    <PackingListButtons event={Number(event)} />
                </div>
            )}
            {content}
        </>
    );
}

export default ProcessOrders;
