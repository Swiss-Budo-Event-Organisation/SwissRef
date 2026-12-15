import ModalHeader from "./ModalHeader";
import { FormEvent, ReactNode, useId, useState } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import SubmitButton from "./SubmitButton";

type Props = {
    show: boolean;
    onHide: () => void;
    /** The name the account is shown by, which has to be typed to confirm. */
    name: string;
    title: string;
    /** What deleting means, above the field. */
    body: ReactNode;
    /** Offers to leave out the e-mail to the user, when deleting someone else. */
    withNotify?: boolean;
    busy: boolean;
    errors: string[];
    onDelete: (confirm: string, notify: boolean) => void;
};

/**
 * Asks before deleting an account: the button only works once the account's
 * name is typed, as the backend checks too.
 */
function DeleteAccountModal({ show, onHide, name, title, body, withNotify = false, busy, errors, onDelete }: Props) {
    const { t } = useTranslation();
    const titleId = useId();
    const fieldId = useId();
    const [typed, setTyped] = useState("");
    const [notify, setNotify] = useState(true);
    const matches = typed.trim() === name;

    function hide() {
        setTyped("");
        setNotify(true);
        onHide();
    }

    function submit(event: FormEvent) {
        event.preventDefault();
        if (matches && !busy) onDelete(typed.trim(), notify);
    }

    return (
        <Modal show={show} onHide={hide} aria-labelledby={titleId}>
            <Form onSubmit={submit} noValidate>
                <ModalHeader closeButton>
                    <Modal.Title id={titleId}>{title}</Modal.Title>
                </ModalHeader>
                <Modal.Body className="text-break">
                    {body}
                    <Form.Group controlId={fieldId} className="mb-3">
                        <Form.Label>{t("deleteAccount.confirmLabel", { name })}</Form.Label>
                        <Form.Control
                            value={typed}
                            autoComplete="off"
                            spellCheck={false}
                            onChange={(e) => setTyped(e.target.value)}
                        />
                    </Form.Group>
                    {withNotify && (
                        <Form.Check
                            type="switch"
                            id={`${fieldId}-notify`}
                            label={t("deleteAccount.notify")}
                            checked={notify}
                            onChange={(e) => setNotify(e.target.checked)}
                            className="mb-3"
                        />
                    )}
                    {errors.length > 0 && (
                        <Alert variant="danger" className="mb-0" role="alert">
                            {errors.join(" ")}
                        </Alert>
                    )}
                </Modal.Body>
                <Modal.Footer>
                    <Button variant="secondary" onClick={hide}>
                        {t("actions.cancel")}
                    </Button>
                    <SubmitButton
                        variant="danger"
                        busy={busy}
                        busyLabel={t("deleteAccount.deleting")}
                        disabled={!matches}
                    >
                        {t("actions.delete")}
                    </SubmitButton>
                </Modal.Footer>
            </Form>
        </Modal>
    );
}

export default DeleteAccountModal;
