import { useState } from "react";
import { Button, CardText } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { ExamType } from "../../../lib/types";
import { formatDate, license } from "../../../lib/helper";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useLicenseQuery } from "../../../hooks/useQueries";
import ExaminationModal from "../../Profile/components/ExaminationModal";

/** One of the user's examinations, with a button for its details. */
function ExaminationItem({ exam }: { exam: ExamType }) {
    const { t } = useTranslation(["user", "common"]);
    const licenseQuery = useLicenseQuery();
    if (licenseQuery.isLoading) return <LoadingIndicator center={false}></LoadingIndicator>;
    const name = license(exam.license, licenseQuery.data);
    const date = exam.date ? formatDate(exam.date) : "–";
    const dateInBrackets = <span className="text-nowrap">({date})</span>;
    const summary = exam.passed ? (
        <>
            {name} {dateInBrackets} <i className="bi bi-check text-success" aria-hidden="true" />
            <span className="visually-hidden">{t("exams.passedSuffix")}</span>
        </>
    ) : (
        <>
            <span className="text-body-secondary">
                {name} {dateInBrackets}
            </span>{" "}
            <i className="bi bi-x text-danger" aria-hidden="true" />
            <span className="visually-hidden">{t("exams.failedSuffix")}</span>
        </>
    );
    return (
        <CardText className="d-flex align-items-center column-gap-2">
            <span className="me-auto">{summary}</span>
            <ShowExamination exam={exam} name={`${name ?? t("exams.examination")} (${date})`} />
        </CardText>
    );
}

/** A button opening the details of one of the user's examinations. */
function ShowExamination({ exam, name }: { exam: ExamType; name: string }) {
    const { t } = useTranslation(["user", "common"]);
    const [show, setShow] = useState(false);
    return (
        <>
            <Button
                variant="outline-primary"
                size="sm"
                onClick={() => setShow(true)}
                aria-label={t("exams.detailsOf", { name })}
            >
                <i className="bi bi-eye me-1" aria-hidden="true" /> {t("exams.details")}
            </Button>
            <ExaminationModal exam={exam} show={show} onHide={() => setShow(false)} />
        </>
    );
}

export default ExaminationItem;
