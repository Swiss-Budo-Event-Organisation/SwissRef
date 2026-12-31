import { Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { CollectionEvent, eventLabel } from "../utils/Collection";
import { Order } from "../utils/Orders";

type CollectionSelectProps = {
    id: string;
    events: CollectionEvent[];
    /** The event chosen, if one is. */
    current: Order["event"];
    onChange: (event: number | null) => void;
    disabled?: boolean;
};

/** Where an order is collected; asks to choose again when the event no longer is one. */
function CollectionSelect({ id, events, current, onChange, disabled }: CollectionSelectProps) {
    const { t } = useTranslation("shop");
    const lost = current !== null && !current.available;
    // The one chosen stays in the list, also once it can no longer be chosen.
    const listed = current?.available && !events.some((event) => event.id === current.id);
    return (
        <Form.Group controlId={id} className="w-100">
            <Form.Label>{t("collection.label")}</Form.Label>
            <Form.Select
                value={current?.available ? current.id : ""}
                onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
                disabled={disabled}
                isInvalid={lost}
            >
                <option value="">{t("collection.none")}</option>
                {listed && <option value={current.id}>{eventLabel(current)}</option>}
                {events.map((event) => (
                    <option key={event.id} value={event.id}>
                        {eventLabel(event)}
                    </option>
                ))}
            </Form.Select>
            {lost && <Form.Text className="text-danger">{t("collection.lost", { event: current.name })}</Form.Text>}
        </Form.Group>
    );
}

export default CollectionSelect;
