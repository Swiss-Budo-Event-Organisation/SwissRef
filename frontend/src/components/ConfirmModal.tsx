import ModalHeader from "./ModalHeader";
import { ReactNode, useId, useRef } from "react";
import { Button, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import SubmitButton from "./SubmitButton";

export type ConfirmOptions = {
    title: string;
    /** What will happen, e.g. "The old codes stop working." */
    body?: ReactNode;
    /** The label of the button that goes ahead, naming the action, e.g. "Delete". */
    confirmLabel: string;
    /** The colour of that button; danger by default. */
    variant?: string;
    /** A further action offered beside it, e.g. "Save and leave"; see onExtra. */
    extraLabel?: string;
    /** The label of the button that goes back, "Cancel" by default. */
    cancelLabel?: string;
};

type ConfirmModalProps = ConfirmOptions & {
    show: boolean;
    onConfirm: () => void;
    onCancel: () => void;
    /** Runs the further action of extraLabel. */
    onExtra?: () => void;
    /** While the action runs: the button that confirmed shows it, the others are disabled. */
    busy?: boolean;
    /** Shown on that button while busy, e.g. "Deleting…". */
    busyLabel?: string;
};

/** Asks before an action that is hard to undo. Cancel has the focus, so Enter does not go ahead by mistake. */
export function ConfirmModal({
    show,
    title,
    body,
    confirmLabel,
    variant = "danger",
    extraLabel,
    cancelLabel,
    busy = false,
    busyLabel,
    onConfirm,
    onCancel,
    onExtra,
}: ConfirmModalProps) {
    const { t } = useTranslation();
    const titleId = useId();
    const cancel = useRef<HTMLButtonElement>(null);
    return (
        <Modal show={show} onHide={onCancel} aria-labelledby={titleId} onEntered={() => cancel.current?.focus()}>
            <ModalHeader closeButton>
                <Modal.Title id={titleId}>{title}</Modal.Title>
            </ModalHeader>
            {body && <Modal.Body className="text-start">{body}</Modal.Body>}
            <Modal.Footer>
                <Button ref={cancel} variant="secondary" onClick={onCancel} disabled={busy}>
                    {cancelLabel ?? t("actions.cancel")}
                </Button>
                <SubmitButton
                    type="button"
                    variant={extraLabel ? `outline-${variant}` : variant}
                    busy={busy}
                    busyLabel={busyLabel}
                    onClick={onConfirm}
                >
                    {confirmLabel}
                </SubmitButton>
                {extraLabel && onExtra && (
                    <Button variant="primary" onClick={onExtra} disabled={busy}>
                        {extraLabel}
                    </Button>
                )}
            </Modal.Footer>
        </Modal>
    );
}

export default ConfirmModal;
