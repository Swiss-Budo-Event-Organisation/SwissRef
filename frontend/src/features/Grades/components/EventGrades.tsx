import { Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useEventGradesQuery } from "../hooks/useGradeQueries";

/** The grades given at an event, with who got them; shown once there are any. */
function EventGrades({ event }: { event: number }) {
    const { t } = useTranslation(["grades", "common"]);
    const query = useEventGradesQuery(event);
    if (query.isPending) return <LoadingIndicator size="md" />;
    if (query.isError) {
        return <LoadError className="mt-4" message={t("event.loadFailed")} onRetry={() => query.refetch()} />;
    }
    // Shown once there are grades; before the event there are none to show.
    if (query.data.length === 0) return null;
    return (
        <Card className="mt-4">
            <Card.Header as="h2" className="h6 mb-0 py-2">
                {t("common:titles.grades")}
            </Card.Header>
            <Card.Body className="py-1">
                <ul className="list-unstyled mb-0">
                    {query.data.map((grade) => (
                        <li key={grade.id} className="d-flex border-bottom py-2">
                            <span className="me-auto text-break fw-semibold">{grade.referee_name}</span>
                            <span className="text-nowrap">
                                <span className="text-body-secondary small">{t("grade.label")}</span>{" "}
                                <strong className="fs-5">{grade.grade}</strong>
                            </span>
                        </li>
                    ))}
                </ul>
            </Card.Body>
        </Card>
    );
}

export default EventGrades;
