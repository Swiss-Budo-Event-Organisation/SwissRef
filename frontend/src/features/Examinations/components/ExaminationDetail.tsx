import { Alert, Button } from "react-bootstrap";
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
    const rows: [string, React.ReactNode][] = [
        [t("columns.candidate"), exam.candidate_name],
        [t("columns.license"), exam.license_name],
        [t("columns.date"), formatDate(exam.date)],
        [t("columns.result"), <ResultBadge key="result" passed={exam.passed} />],
        [t("columns.grade"), exam.grade_value ?? "–"],
        [t("columns.examiner"), exam.chief_examiner_name ?? "–"],
        [t("columns.event"), exam.event != null ? <Link to={`/events/${exam.event}`}>{exam.event_name}</Link> : "–"],
        [t("columns.address"), exam.address != null ? <Address id={exam.address} /> : "–"],
    ];
    if (exam.feedback_note)
        rows.push([t("columns.feedbackNote"), <span className="text-pre-line">{exam.feedback_note}</span>]);
    if (exam.admin_note) rows.push([t("columns.adminNote"), <span className="text-pre-line">{exam.admin_note}</span>]);
    return (
        <>
            <dl className="row">
                {rows.map(([label, value]) => (
                    <div key={label} className="d-contents">
                        <dt className="col-sm-3 fw-normal text-body-secondary">{label}</dt>
                        <dd className="col-sm-9">{value}</dd>
                    </div>
                ))}
            </dl>
            <Link to="/exams" className="btn btn-secondary">
                {t("back")}
            </Link>
            <AuditLog className="mt-4" target={`referee.examination:${exam.id}`} types={EXAMINATION_LOG_TYPES} />
        </>
    );
}

export default ExaminationDetail;
