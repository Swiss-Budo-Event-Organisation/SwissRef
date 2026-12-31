import { FormEvent, useState } from "react";
import { Button, Form, InputGroup, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import { fieldErrors } from "../../../lib/errors";
import { useContactSearchQuery, useSetContactMutation } from "../hooks/useShopQueries";
import { Invoice } from "../utils/Invoices";

/** Search Cycle Invoice by last name; shows nothing while it is not connected. */
function ContactSearch({ onChoose }: { onChoose: (id: string) => void }) {
    const { t } = useTranslation("shop");
    const [query, setQuery] = useState("");
    const [term, setTerm] = useState("");
    const connected = useContactSearchQuery("").data?.connected === true;
    const found = useContactSearchQuery(term);

    if (!connected) return null;

    function search() {
        setTerm(query.trim());
    }

    return (
        <>
            <InputGroup className="mb-2">
                <Form.Control
                    type="search"
                    aria-label={t("invoices.cycle.contact.lastName")}
                    placeholder={t("invoices.cycle.contact.lastName")}
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    onKeyDown={(e) => {
                        // Enter would save the ID.
                        if (e.key === "Enter") {
                            e.preventDefault();
                            search();
                        }
                    }}
                />
                <Button variant="outline-secondary" onClick={search} disabled={!query.trim()}>
                    {t("invoices.cycle.contact.search")}
                </Button>
            </InputGroup>
            <div aria-live="polite">
                {term && found.isError && <p className="text-danger">{t("invoices.cycle.contact.failed")}</p>}
                {term && found.data?.results.length === 0 && <p>{t("invoices.cycle.contact.noneFound")}</p>}
            </div>
            {term && Boolean(found.data?.results.length) && (
                <ListGroup className="mb-2">
                    {found.data?.results.map((contact) => (
                        <ListGroup.Item
                            key={contact.id}
                            action
                            type="button"
                            onClick={() => {
                                onChoose(contact.id);
                                setTerm("");
                            }}
                        >
                            {contact.first_name} {contact.last_name}
                            <span className="d-block small">
                                {[contact.email, contact.city].filter(Boolean).join(", ")}
                            </span>
                        </ListGroup.Item>
                    ))}
                </ListGroup>
            )}
        </>
    );
}

function ContactForm({ invoice, onClose }: { invoice: Invoice; onClose: () => void }) {
    const { t } = useTranslation(["shop", "common"]);
    const save = useSetContactMutation();
    const [id, setId] = useState(invoice.contact_id ?? "");
    const [error, setError] = useState("");

    async function store(contact: string | null) {
        setError("");
        try {
            await save.mutateAsync({ id: invoice.id, contact });
            toast.success(t("invoices.cycle.contact.saved"));
            onClose();
        } catch (failure) {
            const errors = fieldErrors(failure);
            setError(errors.contact?.[0] ?? errors.general?.[0] ?? t("process.failed"));
        }
    }

    function submit(event: FormEvent) {
        event.preventDefault();
        void store(id.trim());
    }

    return (
        <Form onSubmit={submit}>
            <ContactSearch onChoose={setId} />
            <Form.Group controlId={`contact-${invoice.id}`} className="mb-2">
                <Form.Label>{t("invoices.cycle.contact.id")}</Form.Label>
                <Form.Control value={id} onChange={(e) => setId(e.target.value)} isInvalid={Boolean(error)} />
                <Form.Control.Feedback type="invalid">{error}</Form.Control.Feedback>
            </Form.Group>
            <Button type="submit" className="me-2" disabled={!id.trim() || save.isPending}>
                {t("common:actions.save")}
            </Button>
            {invoice.contact_id && (
                <Button
                    variant="outline-danger"
                    className="me-2"
                    onClick={() => void store(null)}
                    disabled={save.isPending}
                >
                    {t("invoices.cycle.contact.clear")}
                </Button>
            )}
            <Button variant="outline-secondary" onClick={onClose}>
                {t("common:actions.cancel")}
            </Button>
        </Form>
    );
}

/** The saved contact of an invoice's user in Cycle Invoice, to view, set or clear. */
function ContactId({ invoice }: { invoice: Invoice }) {
    const { t } = useTranslation("shop");
    const [open, setOpen] = useState(false);
    return (
        <div className="small mb-2">
            <p className="mb-1 text-break">
                {invoice.contact_id
                    ? t("invoices.cycle.contact.current", { id: invoice.contact_id })
                    : t("invoices.cycle.contact.unset")}
                {!open && (
                    <Button
                        variant="link"
                        size="sm"
                        className="py-0 align-baseline"
                        aria-label={t("invoices.cycle.contact.editFor", { number: invoice.number })}
                        onClick={() => setOpen(true)}
                    >
                        {t("invoices.cycle.contact.edit")}
                    </Button>
                )}
            </p>
            {invoice.keeps_contact && <p className="mb-1">{t("invoices.cycle.contact.keeps")}</p>}
            {open && <ContactForm invoice={invoice} onClose={() => setOpen(false)} />}
        </div>
    );
}

export default ContactId;
