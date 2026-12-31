import { useState } from "react";
import { Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useSetOrderEventMutation } from "../hooks/useShopQueries";
import { CollectionEvent, eventLabel } from "../utils/Collection";
import { Order } from "../utils/Orders";
import BookingModal from "./BookingModal";
import CollectionSelect from "./CollectionSelect";

type CollectionChoiceProps = {
    order: Pick<Order, "id" | "event">;
    events: CollectionEvent[];
    /** Changes anyone's order, as the shop does. */
    byShop?: boolean;
};

function CollectionDialog({ order, events, byShop, onClose }: CollectionChoiceProps & { onClose: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const move = useSetOrderEventMutation(byShop);
    const [event, setEvent] = useState(order.event?.id ?? null);
    const [errors, setErrors] = useState<FieldErrors>({});
    const chosen = events.find((entry) => entry.id === event);
    let current: Order["event"] = chosen ? { ...chosen, available: true } : null;
    if (order.event && order.event.id === event) current = order.event;

    async function save() {
        setErrors({});
        // An event that is no longer one cannot be chosen again.
        const value = current?.available ? current.id : null;
        if (value === (order.event?.id ?? null)) return onClose();
        try {
            await move.mutateAsync({ id: order.id, event: value });
            toast.success(t("collection.saved"));
            onClose();
        } catch (error) {
            const found = fieldErrors(error);
            setErrors({ general: found.event ?? found.general ?? [t("process.failed")] });
        }
    }

    return (
        <BookingModal
            title={t("collection.changeTitle", { number: order.id })}
            submitLabel={t("common:actions.save")}
            errors={errors}
            busy={move.isPending}
            onSubmit={() => void save()}
            onClose={onClose}
        >
            <CollectionSelect id={`order-event-${order.id}`} events={events} current={current} onChange={setEvent} />
        </BookingModal>
    );
}

/** Where an order is collected, changed only through the dialog behind the pencil. */
function CollectionChoice({ order, events, byShop }: CollectionChoiceProps) {
    const { t } = useTranslation("shop");
    const [editing, setEditing] = useState(false);
    let text = t("collection.notChosen");
    if (order.event)
        text = order.event.available
            ? t("collection.at", { event: eventLabel(order.event) })
            : t("collection.lost", { event: order.event.name });
    return (
        <div className="w-100 d-flex align-items-center gap-2">
            <span className={order.event && !order.event.available ? "text-danger" : undefined}>{text}</span>
            <Button
                variant="outline-secondary"
                size="sm"
                aria-label={t("collection.changeTitle", { number: order.id })}
                onClick={() => setEditing(true)}
            >
                <i className="bi bi-pencil" aria-hidden="true" />
            </Button>
            {editing && (
                <CollectionDialog order={order} events={events} byShop={byShop} onClose={() => setEditing(false)} />
            )}
        </div>
    );
}

export default CollectionChoice;
