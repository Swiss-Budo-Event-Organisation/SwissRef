import { Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useEventGradesQuery } from "../hooks/useGradeQueries";
import { GradeType } from "../utils/Grades";
import DeleteGradeButton from "./DeleteGradeButton";
import GradeSummary from "./GradeSummary";

/** A grade given at the event, with the notes the user may read or edit. */
function EventGrade({ grade }: { grade: GradeType }) {
    return (
        <li className="border-bottom py-2">
            <GradeSummary
                grade={grade}
                title={grade.referee_name}
                heading={<span className="fw-semibold">{grade.referee_name}</span>}
                actions={grade.can_delete && <DeleteGradeButton grade={grade} />}
            />
        </li>
    );
}

/** The grades given at an event; shown once there are any. */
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
                        <EventGrade key={grade.id} grade={grade} />
                    ))}
                </ul>
            </Card.Body>
        </Card>
    );
}

export default EventGrades;
