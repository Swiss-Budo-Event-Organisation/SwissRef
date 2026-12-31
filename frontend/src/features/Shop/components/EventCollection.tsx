import { useState } from "react";
import { Button, Card, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { toast } from "react-toastify";
import DateField from "../../../components/DateField";
import FormField from "../../../components/FormField";
import { PROCESS_ORDERS, useHasPermission } from "../../../hooks/usePermissions";
import { fieldErrors } from "../../../lib/errors";
import { invalidDateMessage, isDay } from "../../../lib/helper";
import { useCollectionPointQuery, useSaveCollectionPointMutation } from "../hooks/useShopQueries";
import { CollectionPoint, downloadPackingList } from "../utils/Collection";

/** Downloads of the packing list of an event. */
export function PackingListButtons({ event }: { event: number }) {
    const { t } = useTranslation("shop");
    return (
        <>
            {(["pdf", "xlsx"] as const).map((format) => (
                <Button
                    key={format}
                    variant="outline-secondary"
                    onClick={() => downloadPackingList(event, format).catch(() => toast.error(t("loadError")))}
                >
                    <i className="bi bi-download me-1" aria-hidden="true" />
                    {t("collection.packingList", { format: format.toUpperCase() })}
                </Button>
            ))}
        </>
    );
}

function Settings({ event, point }: { event: number; point: CollectionPoint | null }) {
    const { t } = useTranslation(["shop", "common"]);
    const save = useSaveCollectionPointMutation(event);
    const processes = useHasPermission(PROCESS_ORDERS) === true;
    const [until, setUntil] = useState(point?.order_until ?? "");
    const [error, setError] = useState<string[]>();

    async function store(next: CollectionPoint | null) {
        setError(undefined);
        try {
            await save.mutateAsync(next);
            toast.success(t("collection.saved"));
        } catch (failure) {
            setError(fieldErrors(failure).order_until ?? [t("process.failed")]);
        }
    }

    function saveUntil() {
        if (until && !isDay(until)) setError([invalidDateMessage()]);
        else void store({ order_until: until || null });
    }

    return (
        <>
            <Form.Check
                type="switch"
                id="collection-point"
                label={t("collection.mark")}
                checked={point !== null}
                disabled={save.isPending}
                onChange={(e) => void store(e.target.checked ? { order_until: null } : null)}
                className="mb-2"
            />
            {point && (
                <>
                    <div className="col-md-6 col-lg-4">
                        <FormField
                            id="collection-until"
                            label={t("collection.until")}
                            errors={error}
                            help={t("collection.untilHelp")}
                        >
                            <DateField value={until} onChange={setUntil} isInvalid={Boolean(error)} />
                        </FormField>
                    </div>
                    <div className="d-flex flex-wrap gap-2">
                        <Button variant="outline-primary" onClick={saveUntil} disabled={save.isPending}>
                            {t("common:actions.save")}
                        </Button>
                        {processes && (
                            <>
                                <Link to={`/shop/process?event=${event}`} className="btn btn-outline-primary">
                                    {t("collection.orders")}
                                </Link>
                                <PackingListButtons event={event} />
                            </>
                        )}
                    </div>
                </>
            )}
        </>
    );
}

/** On the page of an event, for those who mark collection events. */
function EventCollection({ event }: { event: number }) {
    const { t } = useTranslation("shop");
    const query = useCollectionPointQuery(event);
    if (!query.data) return null;
    return (
        <Card className="mt-4">
            <Card.Header as="h2" className="h5 mb-0">
                {t("collection.title")}
            </Card.Header>
            <Card.Body>
                <Settings event={event} point={query.data.point} />
            </Card.Body>
        </Card>
    );
}

export default EventCollection;
