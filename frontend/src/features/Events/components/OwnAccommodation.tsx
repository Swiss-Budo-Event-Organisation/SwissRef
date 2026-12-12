import { useState } from "react";
import { Alert, Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { EventType } from "../../../lib/types";
import { useUpdateRequestMutation } from "../hooks/useEventsQueries";
import { requestServerErrors, RequestServerErrors, stay } from "../utils/Accommodation";
import AccommodationRequestModal from "./AccommodationRequestModal";

/**
 * The accommodation of an event as a referee sees it: that there is some
 * to apply for, or the accommodation they asked for, with a button to
 * change it until they are invited.
 */
function OwnAccommodation({ event }: { event: EventType }) {
    const { t } = useTranslation(["events", "common"]);
    const [editing, setEditing] = useState(false);
    const [serverErrors, setServerErrors] = useState<RequestServerErrors>({ fields: {}, general: [] });
    const request = event.own_accommodation_request;
    const update = useUpdateRequestMutation(event.id, {
        onSuccess: () => {
            setEditing(false);
            toast.success(t("request.saved"));
        },
        onError: (error) => setServerErrors(requestServerErrors(error, [t("request.saveFailed")])),
    });

    if (!event.accommodations?.length) return null;
    if (!request) {
        return (
            <Alert variant="info" className="d-flex align-items-center gap-2">
                <i className="bi bi-house-door" aria-hidden="true" />
                {t("request.available")}
            </Alert>
        );
    }
    const dates = stay(request);
    return (
        <Alert variant="secondary" className="d-flex flex-wrap align-items-center gap-2">
            <i className="bi bi-house-door" aria-hidden="true" />
            <span className="me-auto">
                {request.accommodation_name
                    ? t("request.yours", { name: request.accommodation_name })
                    : t("request.yoursNone")}
                {request.accommodation_name && dates && <span className="text-body-secondary"> · {dates}</span>}
            </span>
            {request.can_edit && (
                <Button
                    size="sm"
                    variant="outline-primary"
                    onClick={() => {
                        setServerErrors({ fields: {}, general: [] });
                        setEditing(true);
                    }}
                >
                    {t("request.change")}
                </Button>
            )}
            {editing && (
                <AccommodationRequestModal
                    show
                    event={event}
                    request={request}
                    submitLabel={t("common:actions.save")}
                    busy={update.isPending}
                    serverErrors={serverErrors}
                    onSubmit={(input) => update.mutate({ id: request.id, input })}
                    onHide={() => setEditing(false)}
                />
            )}
        </Alert>
    );
}

export default OwnAccommodation;
