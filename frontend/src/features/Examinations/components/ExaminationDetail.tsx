import { useRecordTitle } from "../../../layouts/usePageTitle";
import { ReactNode } from "react";
import { Alert, Button, Card, Col, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { errorMessages, httpStatus } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { useAddressQuery } from "../../../hooks/useQueries";
import AuditLog from "../../AuditLog/components/AuditLog";
import { EXAMINATION_LOG_TYPES } from "../../AuditLog/utils/AuditLog";
import { useExaminationQuery } from "../hooks/useExaminationQueries";
import ResultBadge from "./ResultBadge";

function Address({ id }: { id: number }) {
    const { t } = useTranslation("exams");
    const query = useAddressQuery(id);
    if (query.isPending) return <>…</>;
    if (!query.data) return <>{t("unknown")}</>;
    const { street, house_number, area_code, city, country } = query.data;
    return (
        <>
            {[[street, house_number].filter(Boolean).join(" "), [area_code, city].filter(Boolean).join(" "), country]
                .filter(Boolean)
                .join(", ")}
        </>
    );
}

/**
 * One examination, read only, with its change log for staff members. Those
 * who may not see it, and examinations that do not exist, get the same notice.
 */
function ExaminationDetail({ pk }: { pk: number }) {
    const { t } = useTranslation(["exams", "common"]);
    const query = useExaminationQuery(pk, true);
    useRecordTitle(query.data?.candidate_name);
    if (query.isPending) return <LoadingIndicator />;
    if (query.isError) {
        const gone = httpStatus(query.error) === 404 || httpStatus(query.error) === 403;
        return (
            <Alert variant={gone ? "warning" : "danger"} className="d-flex flex-wrap align-items-center gap-2">
                <span className="me-auto">
                    {gone ? t("notFound") : errorMessages(query.error, t("loadFailed")).join(" ")}
                </span>
                {!gone && (
                    <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                        {t("common:actions.tryAgain")}
                    </Button>
                )}
            </Alert>
        );
    }
    const exam = query.data;
    const hasNotes = Boolean(exam.feedback_note || exam.admin_note);
    const hasPlace = exam.event != null || exam.address != null;
    return (
        <>
            <Row className="g-3 mb-3">
                <Col lg={hasPlace || exam.grade_value || hasNotes ? 7 : 12}>
                    <Card as="section" className="shadow-sm h-100" aria-labelledby="exam-summary-title">
                        <Card.Header className="d-flex flex-wrap justify-content-between align-items-center column-gap-3 row-gap-1">
                            <Card.Title as="h2" id="exam-summary-title" className="fs-6 mb-0">
                                {exam.license_name}
                            </Card.Title>
                            <ResultBadge passed={exam.passed} />
                        </Card.Header>
                        <Card.Body>
                            <Facts
                                rows={[
                                    [t("columns.candidate"), exam.candidate_name],
                                    [t("columns.date"), formatDate(exam.date)],
                                    [t("columns.examiner"), exam.chief_examiner_name ?? "–"],
                                ]}
                            />
                        </Card.Body>
                    </Card>
                </Col>
                {(exam.grade_value || hasNotes) && (
                    <Col lg={5}>
                        <Card as="section" className="shadow-sm h-100" aria-labelledby="exam-grade-title">
                            <Card.Header>
                                <Card.Title as="h2" id="exam-grade-title" className="fs-6 mb-0">
                                    {t("columns.grade")}
                                </Card.Title>
                            </Card.Header>
                            <Card.Body>
                                {exam.grade_value && <p className="display-6 mb-2">{exam.grade_value}</p>}
                                {exam.feedback_note && (
                                    <>
                                        <h3 className="h6 text-body-secondary">{t("columns.feedbackNote")}</h3>
                                        <p className="text-pre-line">{exam.feedback_note}</p>
                                    </>
                                )}
                                {exam.admin_note && (
                                    <>
                                        <h3 className="h6 text-body-secondary">{t("columns.adminNote")}</h3>
                                        <p className="text-pre-line mb-0">{exam.admin_note}</p>
                                    </>
                                )}
                            </Card.Body>
                        </Card>
                    </Col>
                )}
                {hasPlace && (
                    <Col xs={12}>
                        <Card as="section" className="shadow-sm" aria-labelledby="exam-place-title">
                            <Card.Header>
                                <Card.Title as="h2" id="exam-place-title" className="fs-6 mb-0">
                                    {t("place")}
                                </Card.Title>
                            </Card.Header>
                            <Card.Body>
                                <Facts
                                    rows={[
                                        [
                                            t("columns.event"),
                                            exam.event != null ? (
                                                <Link to={`/events/${exam.event}`}>{exam.event_name}</Link>
                                            ) : (
                                                "–"
                                            ),
                                        ],
                                        [
                                            t("columns.address"),
                                            exam.address != null ? <Address id={exam.address} /> : "–",
                                        ],
                                    ]}
                                />
                            </Card.Body>
                        </Card>
                    </Col>
                )}
            </Row>
            <AuditLog target={`referee.examination:${exam.id}`} types={EXAMINATION_LOG_TYPES} />
            <div className="mt-3 d-flex flex-wrap gap-2">
                <Link to="/exams" className="btn btn-secondary">
                    {t("back")}
                </Link>
                {exam.can_edit && (
                    <Link to={`/exams/${exam.id}/edit`} className="btn btn-primary">
                        <i className="bi bi-pencil me-2" aria-hidden="true" />
                        {t("common:actions.edit")}
                    </Link>
                )}
            </div>
        </>
    );
}

/** Label and value pairs, side by side from the small screens up. */
function Facts({ rows }: { rows: [string, ReactNode][] }) {
    return (
        <dl className="row mb-0">
            {rows.map(([label, value]) => (
                <div key={label} className="d-contents">
                    <dt className="col-sm-4 fw-normal text-body-secondary">{label}</dt>
                    <dd className="col-sm-8 mb-2">{value}</dd>
                </div>
            ))}
        </dl>
    );
}

export default ExaminationDetail;
