import { useState } from "react";
import { Button, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { fieldErrors } from "../../../lib/errors";
import { useChooseContactMutation, useContactsQuery } from "../hooks/useShopQueries";

function Contacts({ invoice, onClose }: { invoice: number; onClose: () => void }) {
    const { t } = useTranslation("shop");
    const contacts = useContactsQuery(invoice);
    const choose = useChooseContactMutation();

    async function take(contact: string | null) {
        try {
            await choose.mutateAsync({ id: invoice, contact });
            toast.success(t("invoices.cycle.queued"));
            onClose();
        } catch (error) {
            toast.error(fieldErrors(error).general?.[0] ?? t("process.failed"));
        }
    }

    if (contacts.isError) {
        return <LoadError message={t("invoices.cycle.contact.failed")} onRetry={() => void contacts.refetch()} />;
    }
    if (contacts.isPending) return <LoadingIndicator />;
    return (
        <>
            {contacts.data.contacts.length === 0 && <p>{t("invoices.cycle.contact.none")}</p>}
            <ListGroup className="mb-2">
                {contacts.data.contacts.map((contact) => (
                    <ListGroup.Item
                        key={contact.id}
                        action
                        type="button"
                        disabled={choose.isPending}
                        onClick={() => void take(contact.id)}
                    >
                        {contact.first_name} {contact.last_name}
                        <span className="d-block small">
                            {[contact.email, contact.city].filter(Boolean).join(", ")}
                        </span>
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <Button
                variant="outline-primary"
                className="me-2"
                onClick={() => void take(null)}
                disabled={choose.isPending}
            >
                {t("invoices.cycle.contact.create")}
            </Button>
            <Button variant="outline-secondary" onClick={onClose}>
                {t("invoices.cycle.contact.cancel")}
            </Button>
        </>
    );
}

/** Lets the shop say who the user of an invoice is in Cycle Invoice. */
function ContactChoice({ invoice }: { invoice: number }) {
    const { t } = useTranslation("shop");
    const [open, setOpen] = useState(false);
    return (
        <div className="mb-2">
            {open ? (
                <Contacts invoice={invoice} onClose={() => setOpen(false)} />
            ) : (
                <Button variant="outline-primary" onClick={() => setOpen(true)}>
                    {t("invoices.cycle.contact.choose")}
                </Button>
            )}
        </div>
    );
}

export default ContactChoice;
