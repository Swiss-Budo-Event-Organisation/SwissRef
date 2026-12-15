import ModalHeader from "../../../components/ModalHeader";
import { Button, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { extractDay, formatTimeRange } from "../../../lib/helper";
import { AssignmentCompetition, RowWarning } from "../utils/Assignment";

type Props = {
    name: string;
    warning: RowWarning;
    onClose: () => void;
};

function label(c: AssignmentCompetition) {
    return [c.event_name, ...c.categories].join(", ");
}

/** The details of a row's warning: where the referee is picked, and which of these overlap. */
function WarningDialog({ name, warning, onClose }: Props) {
    const { t } = useTranslation("assignment");
    return (
        <Modal show onHide={onClose} aria-labelledby="assignment-warning-title">
            <ModalHeader closeButton>
                <Modal.Title as="h2" id="assignment-warning-title" className="h5">
                    <i className="bi bi-exclamation-triangle text-warning me-2" aria-hidden="true" />
                    {t("warning.title", { name })}
                </Modal.Title>
            </ModalHeader>
            <Modal.Body>
                <p>{t("warning.picked", { count: warning.picked.length + warning.outside.length })}</p>
                <ul>
                    {warning.picked.map((c) => (
                        <li key={c.id}>
                            <strong>{label(c)}</strong>, {c.location}, {extractDay(c.start)}{" "}
                            {formatTimeRange(c.start, c.end)}
                            {c.sent && <span className="text-body-secondary"> ({t("warning.sent")})</span>}
                        </li>
                    ))}
                    {warning.outside.map((a) => (
                        <li key={a.competition}>
                            <strong>{a.event_name}</strong>, {extractDay(a.start)} {formatTimeRange(a.start, a.end)}{" "}
                            <span className="text-body-secondary">
                                ({a.status_display}, {t("warning.outside")})
                            </span>
                        </li>
                    ))}
                </ul>
                {warning.overlapping.length > 0 && (
                    <>
                        <p className="fw-semibold mb-1">{t("warning.overlap")}</p>
                        <ul>
                            {warning.overlapping.map(([a, b]) => (
                                <li key={`${a.id}-${b.id}`}>
                                    {t("warning.pair", { first: label(a), second: label(b) })}
                                </li>
                            ))}
                        </ul>
                    </>
                )}
                <p className="text-body-secondary mb-0">{t("warning.note")}</p>
            </Modal.Body>
            <Modal.Footer>
                <Button variant="primary" onClick={onClose}>
                    {t("warning.close")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

export default WarningDialog;
