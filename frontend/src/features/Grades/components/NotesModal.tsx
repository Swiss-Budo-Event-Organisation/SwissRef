import ModalHeader from "../../../components/ModalHeader";
import { useState } from "react";
import { Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { LicenseType } from "../../../lib/types";
import { GradeFormRow, isExamCandidate } from "../utils/Attendance";
import { AttendanceRowType } from "../utils/Grades";

type Props = {
    row: AttendanceRowType;
    entry: GradeFormRow;
    canEditAdminNote: boolean;
    licenses: LicenseType[];
    /** The licenses whose exams the user may record. */
    examinable: number[];
    onApply: (entry: GradeFormRow) => void;
    onHide: () => void;
};

/**
 * The optional notes of one referee: the note from the head referee and
 * the administrative note, which also serve the exam of exam candidates,
 * and for those the exam's license. They are saved with the grades.
 */
function NotesModal({ row, entry, canEditAdminNote, licenses, examinable, onApply, onHide }: Props) {
    const { t } = useTranslation(["grades", "accounts", "common"]);
    const [draft, setDraft] = useState(entry);
    const id = (field: string) => `notes-${row.application}-${field}`;
    const titleId = id("title");
    // Examiners of any license may choose among the licenses they examine.
    const exam = isExamCandidate(row) && row.can_grade && examinable.length > 0;
    const examiner = examinable.includes(draft.exam.license);
    const choices = licenses.filter((l) => examinable.includes(l.id) || l.id === draft.exam.license);
    const setExam = (patch: Partial<GradeFormRow["exam"]>) => setDraft({ ...draft, exam: { ...draft.exam, ...patch } });

    return (
        <Modal show onHide={onHide} aria-labelledby={titleId}>
            <Form
                onSubmit={(e) => {
                    e.preventDefault();
                    onApply(draft);
                }}
            >
                <ModalHeader closeButton>
                    <Modal.Title id={titleId}>{t("step.notesFor", { name: row.name })}</Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    {row.grade?.entered_by_name && (
                        <p className="small text-body-secondary">
                            {t("notes.enteredBy", { name: row.grade.entered_by_name })}
                        </p>
                    )}
                    {row.can_grade && (
                        <Form.Group controlId={id("feedback")} className="mb-3">
                            <Form.Label>{t("notes.noteTo", { name: row.name })}</Form.Label>
                            <Form.Control
                                as="textarea"
                                rows={3}
                                value={draft.feedbackNote}
                                aria-describedby={id("feedback-help")}
                                onChange={(e) => setDraft({ ...draft, feedbackNote: e.target.value })}
                            />
                            <Form.Text id={id("feedback-help")}>{t("notes.feedbackHelp")}</Form.Text>
                        </Form.Group>
                    )}
                    {canEditAdminNote && (
                        <Form.Group controlId={id("admin")} className="mb-3">
                            <Form.Label>{t("grade.adminNote")}</Form.Label>
                            <Form.Control
                                as="textarea"
                                rows={3}
                                value={draft.adminNote}
                                aria-describedby={id("admin-help")}
                                onChange={(e) => setDraft({ ...draft, adminNote: e.target.value })}
                            />
                            <Form.Text id={id("admin-help")}>{t("grade.adminNoteHelp")}</Form.Text>
                        </Form.Group>
                    )}
                    {exam && (
                        <fieldset>
                            <legend className="fs-6 fw-semibold">{t("notes.exam")}</legend>
                            <Form.Group controlId={id("license")} className="mb-3">
                                <Form.Label>{t("accounts:exams.license")}</Form.Label>
                                <Form.Select
                                    value={draft.exam.license}
                                    aria-describedby={id("license-help")}
                                    onChange={(e) => setExam({ license: Number(e.target.value) })}
                                >
                                    {choices.map((l) => (
                                        <option key={l.id} value={l.id} disabled={!examinable.includes(l.id)}>
                                            {l.name}
                                        </option>
                                    ))}
                                </Form.Select>
                                <Form.Text id={id("license-help")}>
                                    {examiner ? t("notes.licenseHelp") : t("notes.licenseOnlyExaminers")}
                                </Form.Text>
                            </Form.Group>
                        </fieldset>
                    )}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={onHide}>
                        {t("common:actions.cancel")}
                    </Button>
                    <Button type="submit">{t("notes.apply")}</Button>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default NotesModal;
