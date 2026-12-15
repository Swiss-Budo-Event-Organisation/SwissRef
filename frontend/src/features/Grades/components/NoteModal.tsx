import ModalHeader from "../../../components/ModalHeader";
import { FormEvent, useState } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import SubmitButton from "../../../components/SubmitButton";
import { errorMessages } from "../../../lib/errors";
import { useUpdateGradeMutation } from "../hooks/useGradeQueries";
import { GradeType } from "../utils/Grades";
import { NOTES, NoteField } from "./notes";

type Props = {
    grade: GradeType;
    field: NoteField;
    /** What the grade is for, e.g. the event's or the referee's name. */
    title: string;
    onHide: () => void;
};

/** A modal to write or change a note of a grade: the personal or the administrative note. */
function NoteModal({ grade, field, title, onHide }: Props) {
    const { t } = useTranslation(["grades", "common"]);
    const note = NOTES[field];
    const id = `${field}-${grade.id}`;
    const saved = grade[field] ?? "";
    const [value, setValue] = useState(saved);
    const [errors, setErrors] = useState<string[]>([]);
    const mutation = useUpdateGradeMutation();
    const label = t(note.label);

    function save(e: FormEvent) {
        e.preventDefault();
        mutation.mutate(
            { id: grade.id, data: { [field]: value } },
            {
                onSuccess: () => {
                    toast.success(t("note.saved", { label }));
                    onHide();
                },
                onError: (error) => setErrors(errorMessages(error, t("note.saveFailed", { label }))),
            },
        );
    }

    return (
        <Modal show onHide={onHide} aria-labelledby={`${id}-title`}>
            <Form onSubmit={save}>
                <ModalHeader closeButton>
                    <Modal.Title id={`${id}-title`} as="h2" className="h5">
                        {t(note.modalTitle, { title })}
                    </Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    <Form.Group controlId={`${id}-text`}>
                        <Form.Label>{label}</Form.Label>
                        <Form.Control
                            as="textarea"
                            rows={4}
                            value={value}
                            aria-describedby={`${id}-help`}
                            onChange={(e) => setValue(e.target.value)}
                        />
                        <Form.Text id={`${id}-help`}>{t(note.help)}</Form.Text>
                    </Form.Group>
                    {errors.length > 0 && (
                        <Alert variant="danger" role="alert" className="py-2 mt-3 mb-0">
                            {errors.join(" ")}
                        </Alert>
                    )}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={onHide}>
                        {t("common:actions.cancel")}
                    </Button>
                    <SubmitButton
                        busy={mutation.isPending}
                        busyLabel={t("common:saving")}
                        disabled={value === saved && !mutation.isPending}
                    >
                        {t("common:actions.save")}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default NoteModal;
