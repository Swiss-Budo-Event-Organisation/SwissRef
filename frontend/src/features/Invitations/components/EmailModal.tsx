import ModalHeader from "../../../components/ModalHeader";
import { FocusEvent, useId, useRef } from "react";
import { Alert, Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import CopyButton from "../../../components/CopyButton";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { InvitationEmailType } from "../utils/Invitation";

/** The e-mail, or why it could not be made, or null while it loads. */
export type EmailState = { email: InvitationEmailType } | { errors: string[] } | { loading: true };

type FieldProps = {
    id: string;
    label: string;
    value: string;
    what: string;
    rows?: number;
    hint?: string;
};

function CopyField({ id, label, value, what, rows, hint }: FieldProps) {
    const input = useRef<HTMLInputElement>(null);
    const textarea = useRef<HTMLTextAreaElement>(null);
    const hintId = `${id}-hint`;
    const props = {
        readOnly: true,
        value,
        "aria-describedby": hint ? hintId : undefined,
        onFocus: (e: FocusEvent<HTMLInputElement | HTMLTextAreaElement>) => e.currentTarget.select(),
    };
    return (
        <Form.Group className="mb-3" controlId={id}>
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-1">
                <Form.Label className="mb-0">{label}</Form.Label>
                <CopyButton text={value} what={what} target={rows ? textarea : input} />
            </div>
            {rows ? (
                <Form.Control ref={textarea} as="textarea" rows={rows} {...props} />
            ) : (
                <Form.Control ref={input} {...props} />
            )}
            {hint && <Form.Text id={hintId}>{hint}</Form.Text>}
        </Form.Group>
    );
}

type Props = { state: EmailState | null; onHide: () => void };

/** The e-mail of an invitation with buttons to copy it into your own mail program. */
function EmailModal({ state, onHide }: Props) {
    const { t } = useTranslation(["invitations", "common"]);
    const titleId = useId();
    const id = useId();
    return (
        <Modal show={state !== null} onHide={onHide} aria-labelledby={titleId} size="lg">
            <ModalHeader closeButton>
                <Modal.Title id={titleId}>{t("email.title")}</Modal.Title>
            </ModalHeader>
            <Modal.Body>
                {state && "loading" in state && <LoadingIndicator delay={0} />}
                {state && "errors" in state && (
                    <Alert variant="danger" className="mb-0">
                        {state.errors.map((m) => (
                            <div key={m}>{m}</div>
                        ))}
                    </Alert>
                )}
                {state && "email" in state && (
                    <>
                        <CopyField
                            id={`${id}-subject`}
                            label={t("email.subject")}
                            what={t("email.subjectWhat")}
                            value={state.email.subject}
                        />
                        <CopyField
                            id={`${id}-recipients`}
                            label={t("email.recipients")}
                            what={t("email.recipientsWhat")}
                            rows={2}
                            value={state.email.recipients.join(", ")}
                            hint={t("email.recipientsHint")}
                        />
                        {state.email.missing_email.length > 0 && (
                            <Alert variant="warning" className="small py-2">
                                <i className="bi bi-exclamation-triangle" aria-hidden="true" />{" "}
                                {t("email.missing", { names: state.email.missing_email.join(", ") })}
                            </Alert>
                        )}
                        <CopyField
                            id={`${id}-body`}
                            label={t("email.text")}
                            what={t("email.textWhat")}
                            rows={14}
                            value={state.email.body}
                        />
                    </>
                )}
            </Modal.Body>
            <Modal.Footer>
                <Button variant="secondary" onClick={onHide}>
                    {t("common:actions.close")}
                </Button>
            </Modal.Footer>
        </Modal>
    );
}

export default EmailModal;
