import { ReactNode, useState } from "react";
import { Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { formatDate } from "../../../lib/helper";
import { GradeType } from "../utils/Grades";
import ExamsCounted from "./ExamsCounted";
import NoteModal from "./NoteModal";
import { NOTES, NoteField } from "./notes";

type Props = {
    grade: GradeType;
    /** What the grade is for, e.g. the event's or the referee's name; names the buttons and the modal. */
    title: string;
    /** Shown at the start of the first line, e.g. a link to the event. */
    heading?: ReactNode;
    /** Shows the date of the event in the first line. */
    showDate?: boolean;
    /** Buttons at the end of the first line, e.g. to delete the grade. */
    actions?: ReactNode;
    /** The notes one below the other, for narrow places such as a modal. */
    stacked?: boolean;
    /** Called to edit a note instead of opening the modal here, e.g. when already in a modal. */
    onEdit?: (field: NoteField) => void;
};

/**
 * A grade in a compact, read-only form: the grade if there is one, and the
 * notes the user may read side by side. The notes the user may edit open in
 * a modal.
 */
function GradeSummary({ grade, title, heading, showDate = false, actions, stacked = false, onEdit }: Props) {
    const { t } = useTranslation(["grades", "common"]);
    const [editing, setEditing] = useState<NoteField | null>(null);
    const edit = onEdit ?? setEditing;
    const date = showDate && grade.event_start ? formatDate(new Date(grade.event_start)) : null;
    const enteredBy = grade.entered_by_name ? t("grade.enteredBy", { name: grade.entered_by_name }) : null;
    const notes = (Object.keys(NOTES) as NoteField[]).filter(
        (field) => (grade[field] ?? "") !== "" || editable(grade, field),
    );
    const column = stacked ? "col-12" : "col-md";

    return (
        <>
            <div className="d-flex align-items-baseline column-gap-3">
                <div className="me-auto text-break">
                    {heading && <span className="me-1">{heading}</span>}{" "}
                    {(date || enteredBy) && (
                        <span className="text-body-secondary small">
                            {date && <span className="text-nowrap">{date}</span>}
                            {date && enteredBy && " · "}
                            {enteredBy}
                        </span>
                    )}
                </div>
                {grade.grade !== null && (
                    <span className="text-nowrap">
                        <span className="text-body-secondary small">{t("grade.label")}</span>{" "}
                        <strong className="fs-5">{grade.grade}</strong>
                    </span>
                )}
                {actions}
            </div>
            <ExamsCounted grade={grade} className="small text-body-secondary" />
            {(grade.feedback_note || notes.length > 0) && (
                <div className="row g-2 mt-0 small">
                    {grade.feedback_note && (
                        <div className={column}>
                            <i className="bi bi-chat-left-quote me-1 text-body-secondary" aria-hidden="true" />
                            <span className="fw-semibold">{t("grade.feedbackNote")}</span>{" "}
                            <span className="text-pre-line">{grade.feedback_note}</span>
                        </div>
                    )}
                    {notes.map((field) => (
                        <div className={column} key={field}>
                            <Note grade={grade} field={field} title={title} onEdit={() => edit(field)} />
                        </div>
                    ))}
                </div>
            )}
            {editing && <NoteModal grade={grade} field={editing} title={title} onHide={() => setEditing(null)} />}
        </>
    );
}

function editable(grade: GradeType, field: NoteField) {
    return field === "personal_note" ? grade.can_edit_personal_note : grade.can_edit_admin_note;
}

/** A note to read, with a button to edit it or to add it when it is empty. */
function Note({
    grade,
    field,
    title,
    onEdit,
}: {
    grade: GradeType;
    field: NoteField;
    title: string;
    onEdit: () => void;
}) {
    const { t } = useTranslation(["grades", "common"]);
    const note = NOTES[field];
    const text = grade[field] ?? "";
    return (
        <>
            {text !== "" && (
                <>
                    <i className={`bi ${note.icon} me-1 text-body-secondary`} aria-hidden="true" />
                    <span className="fw-semibold">{t(note.inline)}</span>{" "}
                    <span className="text-pre-line">{text}</span>{" "}
                </>
            )}
            {editable(grade, field) && (
                <Button
                    variant="link"
                    size="sm"
                    className={`p-0 align-baseline text-nowrap${text !== "" ? "" : " link-secondary"}`}
                    onClick={onEdit}
                    aria-label={t(text !== "" ? note.editFor : note.addFor, { title })}
                >
                    {text !== "" ? (
                        <>
                            <i className="bi bi-pencil me-1" aria-hidden="true" />
                            {t("common:actions.edit")}
                        </>
                    ) : (
                        <>
                            <i className="bi bi-plus-lg me-1" aria-hidden="true" />
                            {t(note.add)}
                        </>
                    )}
                </Button>
            )}
        </>
    );
}

export default GradeSummary;
