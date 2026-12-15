import { ComponentProps } from "react";
import { Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";

/**
 * The header of a modal. React-Bootstrap labels the close button "Close" in
 * English; this one uses the language of the interface.
 */
function ModalHeader(props: ComponentProps<typeof Modal.Header>) {
    const { t } = useTranslation();
    return <Modal.Header closeLabel={t("actions.close")} {...props} />;
}

export default ModalHeader;
