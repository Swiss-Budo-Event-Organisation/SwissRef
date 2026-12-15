import ModalHeader from "../../../components/ModalHeader";
import { useState } from "react";
import { Button, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { GradeType } from "../utils/Grades";
import GradeSummary from "./GradeSummary";
import NoteModal from "./NoteModal";
import { NoteField } from "./notes";

type Props = {
    grade: GradeType;
    /** What the grade is for, e.g. the event's name. */
    title: string;
    show: boolean;
    onHide: () => void;
};

/**
 * The user's grade with the notes they may read. A note to edit replaces
 * it with the note's modal, which returns to the grade when closed.
 */
export function GradeModal({ grade, title, show, onHide }: Props) {
    const { t } = useTranslation(["grades", "common"]);
    const [editing, setEditing] = useState<NoteField | null>(null);
    if (show && editing) {
        return <NoteModal grade={grade} field={editing} title={title} onHide={() => setEditing(null)} />;
    }
    return (
        <Modal show={show} onHide={onHide} aria-labelledby={`grade-${grade.id}-title`}>
            <ModalHeader closeButton>
                <Modal.Title id={`grade-${grade.id}-title`} as="h2" className="h5">
                    {t("grade.title", { title })}
                </Modal.Title>
            </ModalHeader>
            <Modal.Body>
                <GradeSummary grade={grade} title={title} stacked onEdit={setEditing} />
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide}>
                    {t("common:actions.close")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

/** A button opening the user's grade. */
function ShowGrade({ grade, title }: { grade: GradeType; title: string }) {
    const { t } = useTranslation(["grades", "common"]);
    const [show, setShow] = useState(false);
    return (
        <>
            <Button variant="outline-primary" onClick={() => setShow(true)}>
                <i className="bi bi-award me-1" aria-hidden="true" /> {t("grade.show")}
            </Button>
            <GradeModal grade={grade} title={title} show={show} onHide={() => setShow(false)} />
        </>
    );
}

export default ShowGrade;
