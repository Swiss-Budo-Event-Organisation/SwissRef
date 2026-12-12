import { useState } from "react";
import { Button } from "react-bootstrap";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import CollapsibleCard from "../../../components/CollapsibleCard";
import DeleteAccountModal from "../../../components/DeleteAccountModal";
import { fieldErrors } from "../../../lib/errors";
import { deleteOwnAccount } from "../../UserAdmin/utils/Users";

/**
 * Deletes the logged-in user's own account once they type its name, then
 * logs them out. Their name and personal details are removed a year later.
 */
function DeleteOwnAccount({ name }: { name: string }) {
    const { t } = useTranslation(["user", "common"]);
    const navigate = useNavigate();
    const [show, setShow] = useState(false);
    const mutation = useMutation({
        mutationFn: (confirm: string) => deleteOwnAccount(confirm),
        onSuccess: () => {
            toast.success(t("deleteAccount.done"));
            navigate("/logout", { replace: true });
        },
    });
    const errors = mutation.isError ? Object.values(fieldErrors(mutation.error)).flat() : [];

    function hide() {
        mutation.reset();
        setShow(false);
    }

    return (
        <CollapsibleCard title={t("deleteAccount.title")} defaultOpen>
            <p className="text-body-secondary">{t("deleteAccount.intro")}</p>
            <Button variant="outline-danger" onClick={() => setShow(true)}>
                <i className="bi bi-trash me-1" aria-hidden="true" /> {t("deleteAccount.button")}
            </Button>
            <DeleteAccountModal
                show={show}
                onHide={hide}
                name={name}
                title={t("deleteAccount.confirmTitle")}
                body={<p>{t("deleteAccount.confirmBody")}</p>}
                busy={mutation.isPending}
                errors={errors}
                onDelete={(confirm) => mutation.mutate(confirm)}
            />
        </CollapsibleCard>
    );
}

export default DeleteOwnAccount;
