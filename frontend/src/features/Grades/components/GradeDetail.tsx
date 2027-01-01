import { useRecordTitle } from "../../../layouts/usePageTitle";
import { Alert, Card } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { useGradeQuery } from "../hooks/useGradeQueries";
import FeedbackList from "../../Feedback/components/FeedbackList";
import DeleteGradeButton from "./DeleteGradeButton";
import GradeSummary from "./GradeSummary";
import LoadError from "../../../components/LoadError";

/**
 * One grade as the user may read it, with the notes they may change. Grades
 * that do not exist get the same notice as those the user may not see.
 */
function GradeDetail({ pk }: { pk: number }) {
    const { t } = useTranslation(["grades", "common"]);
    const query = useGradeQuery(pk);
    useRecordTitle(query.data?.referee_name);
    if (query.isPending) return <LoadingIndicator />;
    if (query.isError) {
        const gone = httpStatus(query.error) === 404 || httpStatus(query.error) === 403;
        if (gone) return <Alert variant="warning">{t("list.notFound")}</Alert>;
        return (
            <LoadError
                message={errorMessages(query.error, t("list.loadOneFailed")).join(" ")}
                onRetry={() => query.refetch()}
            />
        );
    }
    const grade = query.data;
    const title = grade.event_name ?? grade.examinations.map((exam) => exam.license_name).join(", ");
    return (
        <>
            <Card as="section" className="shadow-sm" aria-labelledby="grade-title">
                <Card.Header>
                    <Card.Title as="h2" id="grade-title" className="fs-6 mb-0">
                        {t("list.detailTitle", { referee: grade.referee_name })}
                    </Card.Title>
                </Card.Header>
                <Card.Body>
                    <GradeSummary
                        grade={grade}
                        title={title}
                        showDate
                        actions={grade.can_delete && <DeleteGradeButton grade={grade} />}
                        heading={
                            grade.event != null ? (
                                <Link to={`/events/${grade.event}`}>{grade.event_name}</Link>
                            ) : (
                                <span>{title || t("list.exam")}</span>
                            )
                        }
                    />
                </Card.Body>
            </Card>
            {grade.event != null && <FeedbackList filter={{ event: grade.event, referee: grade.referee }} />}
        </>
    );
}

export default GradeDetail;
