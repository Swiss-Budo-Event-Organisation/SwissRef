import ModalHeader from "../../../components/ModalHeader";
import { useState } from "react";
import { Button, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { formatDate, license } from "../../../lib/helper";
import { AddressType, ExamType } from "../../../lib/types";
import { useAddressQuery, useLicenseQuery, useRefereesQuery } from "../../../hooks/useQueries";
import GradeSummary from "../../Grades/components/GradeSummary";
import NoteModal from "../../Grades/components/NoteModal";
import { NoteField } from "../../Grades/components/notes";
import { useOwnGradesQuery } from "../../Grades/hooks/useGradeQueries";
import { GradeType } from "../../Grades/utils/Grades";

function formatAddress(address: AddressType): string {
    const street = [address.street, address.house_number].filter(Boolean).join(" ");
    const city = [address.area_code, address.city].filter(Boolean).join(" ");
    return [street, city, address.country].filter(Boolean).join(", ");
}

function Unknown() {
    const { t } = useTranslation(["common", "accounts"]);
    return <>{t("unknown")}</>;
}

function ChiefExaminer({ id, enabled }: { id: number; enabled: boolean }) {
    const query = useRefereesQuery(enabled);
    if (query.isLoading) return <>…</>;
    const referee = query.data?.find((r) => r.id === id);
    return <>{referee?.name ?? <Unknown />}</>;
}

function ExamAddress({ id, enabled }: { id: number; enabled: boolean }) {
    const query = useAddressQuery(id, enabled);
    if (query.isLoading) return <>…</>;
    if (query.data == null) return <Unknown />;
    return <>{formatAddress(query.data)}</>;
}

/** The grade linked to the exam, with its event, who entered it and its notes. */
function LinkedGrade({
    grade,
    title,
    onEdit,
}: {
    grade: GradeType;
    /** What the grade is for; names the note buttons. */
    title: string;
    onEdit: (field: NoteField) => void;
}) {
    const { t } = useTranslation(["user"]);
    const headingId = `examination-grade-${grade.id}`;
    return (
        <section aria-labelledby={headingId} className="border-top mt-3 pt-3">
            <h3 id={headingId} className="h6 fw-bold">
                {t("exams.linkedGrade")}
            </h3>
            <GradeSummary
                grade={grade}
                title={title}
                showDate
                stacked
                onEdit={onEdit}
                heading={
                    grade.event !== null ? (
                        <Link to={`/events/${grade.event}`} className="fw-semibold">
                            {grade.event_name}
                        </Link>
                    ) : undefined
                }
            />
        </section>
    );
}

type Props = { exam: ExamType; show: boolean; onHide: () => void };

/**
 * What the candidate may see of one of their examinations, and the linked
 * grade in the same form as in their other grade lists. A note to edit
 * replaces it with the note's modal, which returns here when closed.
 */
function ExaminationModal({ exam, show, onHide }: Props) {
    const { t } = useTranslation(["user", "accounts", "common"]);
    const [editing, setEditing] = useState<NoteField | null>(null);
    const licenseQuery = useLicenseQuery();
    const gradesQuery = useOwnGradesQuery(show && exam.grade != null);
    const grade = exam.grade != null ? gradesQuery.data?.find((g) => g.id === exam.grade) : undefined;
    const licenseName = license(exam.license, licenseQuery.data ?? []) ?? t("exams.examinationTitle");
    const titleId = `examination-title-${exam.id}`;
    const gradeTitle = grade?.event_name ?? licenseName;
    if (show && grade && editing) {
        return <NoteModal grade={grade} field={editing} title={gradeTitle} onHide={() => setEditing(null)} />;
    }
    return (
        <Modal show={show} onHide={onHide} aria-labelledby={titleId}>
            <ModalHeader closeButton>
                <Modal.Title id={titleId}>{licenseName}</Modal.Title>
            </ModalHeader>
            <Modal.Body>
                <dl className="row mb-0">
                    <dt className="col-4 fw-normal text-body-secondary">{t("accounts:exams.license")}</dt>
                    <dd className="col-8 mb-1">{licenseName}</dd>
                    <dt className="col-4 fw-normal text-body-secondary">{t("accounts:exams.date")}</dt>
                    <dd className="col-8 mb-1">{exam.date ? formatDate(new Date(exam.date)) : "–"}</dd>
                    <dt className="col-4 fw-normal text-body-secondary">{t("exams.chiefExaminer")}</dt>
                    <dd className="col-8 mb-1">
                        {exam.chief_examiner != null ? <ChiefExaminer id={exam.chief_examiner} enabled={show} /> : "–"}
                    </dd>
                    <dt className="col-4 fw-normal text-body-secondary">{t("common:fields.address")}</dt>
                    <dd className="col-8 mb-1">
                        {exam.address != null ? <ExamAddress id={exam.address} enabled={show} /> : "–"}
                    </dd>
                    {!grade && (
                        <>
                            <dt className="col-4 fw-normal text-body-secondary">{t("exams.grade")}</dt>
                            <dd className="col-8 mb-1">{exam.grade_value ?? "–"}</dd>
                        </>
                    )}
                    <dt className="col-4 fw-normal text-body-secondary">{t("exams.result")}</dt>
                    <dd className="col-8 mb-1">
                        {exam.passed ? (
                            <>
                                <i className="bi bi-check text-success" aria-hidden="true" /> {t("exams.passed")}
                            </>
                        ) : (
                            <>
                                <i className="bi bi-x text-danger" aria-hidden="true" /> {t("exams.failed")}
                            </>
                        )}
                    </dd>
                    {!grade && exam.feedback_note && (
                        <>
                            <dt className="col-4 fw-normal text-body-secondary">{t("exams.note")}</dt>
                            <dd className="col-8 mb-1 text-pre-line">{exam.feedback_note}</dd>
                        </>
                    )}
                </dl>
                {grade && <LinkedGrade grade={grade} title={gradeTitle} onEdit={setEditing} />}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide}>
                    {t("common:actions.close")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

export default ExaminationModal;
