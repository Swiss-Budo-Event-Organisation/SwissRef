import { FormEvent, ReactNode, useId, useRef } from "react";
import { Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import ErrorSummary from "../../../components/ErrorSummary";
import ModalHeader from "../../../components/ModalHeader";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { FieldErrors } from "../../../lib/errors";

type BookingModalProps = {
    title: string;
    submitLabel: string;
    errors: FieldErrors;
    busy: boolean;
    onSubmit: () => void;
    onClose: () => void;
    children: ReactNode;
};

/** A dialog with a form of the stock page. */
function BookingModal({ title, submitLabel, errors, busy, onSubmit, onClose, children }: BookingModalProps) {
    const { t } = useTranslation("common");
    const titleId = useId();
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);

    function handleSubmit(event: FormEvent) {
        event.preventDefault();
        onSubmit();
    }

    return (
        <Modal show onHide={onClose} aria-labelledby={titleId}>
            <Form ref={formRef} onSubmit={handleSubmit} noValidate>
                <ModalHeader closeButton>
                    <Modal.Title id={titleId}>{title}</Modal.Title>
                </ModalHeader>
                <Modal.Body>
                    <ErrorSummary messages={errors.general} />
                    {children}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={onClose} disabled={busy}>
                        {t("actions.cancel")}
                    </Button>
                    <SubmitButton busy={busy} busyLabel={t("saving")}>
                        {submitLabel}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default BookingModal;
