import { useSyncExternalStore } from "react";
import { Alert, Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { discardFeedback, pendingFeedback, sendFeedback, subscribeFeedback } from "../utils/Outbox";

/** The entries kept on this device: those still to be sent and those the server refused. */
function OutboxNotice() {
    const { t } = useTranslation("feedback");
    const entries = useSyncExternalStore(subscribeFeedback, pendingFeedback);
    const waiting = entries.filter((entry) => !entry.error);
    const refused = entries.filter((entry) => entry.error);
    return (
        <>
            {waiting.length > 0 && (
                <Alert variant="warning" role="status">
                    <p className="mb-2">{t("waiting", { count: waiting.length })}</p>
                    <Button variant="outline-primary" size="sm" onClick={() => void sendFeedback()}>
                        {t("sendNow")}
                    </Button>
                </Alert>
            )}
            {refused.map((entry) => (
                <Alert key={entry.input.client_id} variant="danger">
                    <p className="mb-2">
                        {t("refused", { referee: entry.referee })} {entry.error}
                    </p>
                    {entry.input.comment && <p className="mb-2 text-break">{entry.input.comment}</p>}
                    <Button variant="outline-danger" size="sm" onClick={() => discardFeedback(entry.input.client_id)}>
                        {t("discard")}
                    </Button>
                </Alert>
            ))}
        </>
    );
}

export default OutboxNotice;
