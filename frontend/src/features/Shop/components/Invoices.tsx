import { useState } from "react";
import { Alert, Badge, Button, Card, Form, InputGroup, ListGroup } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useConfirm } from "../../../hooks/useConfirm";
import { MARK_INVOICED, useHasPermission } from "../../../hooks/usePermissions";
import { fieldErrors } from "../../../lib/errors";
import { formatDate } from "../../../lib/helper";
import { useInvoicesQuery, useMarkInvoicedMutation, useSendInvoiceMutation } from "../hooks/useShopQueries";
import { downloadInvoices, due, Invoice, InvoicedEntry } from "../utils/Invoices";
import { formatPrice, localized } from "../utils/Shop";
import ContactChoice from "./ContactChoice";
import ContactId from "./ContactId";

function useMark() {
    const { t } = useTranslation("shop");
    const mark = useMarkInvoicedMutation();
    async function run(invoices: InvoicedEntry[]) {
        try {
            await mark.mutateAsync(invoices);
            toast.success(t("invoices.marked"));
        } catch (error) {
            toast.error(fieldErrors(error).general?.[0] ?? t("process.failed"));
        }
    }
    return { run, busy: mark.isPending };
}

/** How far the invoice is in Cycle Invoice, what went wrong, and the button to go on. */
function CycleStatus({ invoice, marks }: { invoice: Invoice; marks: boolean }) {
    const { t } = useTranslation("shop");
    const send = useSendInvoiceMutation();

    async function approve() {
        try {
            await send.mutateAsync(invoice.id);
            toast.success(t("invoices.cycle.queued"));
        } catch (error) {
            toast.error(fieldErrors(error).general?.[0] ?? t("process.failed"));
        }
    }

    let label = t("invoices.cycle.retry");
    if (invoice.step === "draft") label = t("invoices.cycle.approve");
    else if (invoice.step === "confirmed") label = t("invoices.cycle.send");
    // Items were cancelled since it was confirmed.
    const changed = ["confirmed", "sent"].includes(invoice.step) && due(invoice) !== 0;
    if (changed) label = t("invoices.cycle.update");
    // Without a certain contact, choosing one is the way on.
    const choosing = invoice.send_error === "contacts" && !invoice.step;
    return (
        <>
            {invoice.step && <p className="mb-2">{t(`invoices.cycle.step.${invoice.step}`)}</p>}
            {invoice.send_error && (
                <Alert variant="danger" className="py-2">
                    {t(`invoices.cycle.error.${invoice.send_error}`)}
                    {invoice.send_status && ` (HTTP ${invoice.send_status})`}
                </Alert>
            )}
            {invoice.new_contact && <p className="mb-2">{t("invoices.cycle.contact.new")}</p>}
            {choosing && invoice.can_send && marks && <ContactChoice invoice={invoice.id} />}
            {!choosing && invoice.can_send && marks && (
                <Button variant="outline-primary" className="mb-2" onClick={approve} disabled={send.isPending}>
                    {label}
                </Button>
            )}
        </>
    );
}

function InvoiceCard({ invoice, marks }: { invoice: Invoice; marks: boolean }) {
    const { t } = useTranslation("shop");
    const { run, busy } = useMark();
    const [reference, setReference] = useState("");
    const open = due(invoice);
    let badge = { colour: "success", text: t("invoices.done") };
    if (open > 0) badge = { colour: "primary", text: t("invoices.toInvoice", { amount: formatPrice(String(open)) }) };
    if (open < 0) badge = { colour: "danger", text: t("invoices.toCredit", { amount: formatPrice(String(-open)) }) };
    return (
        <Card className="mb-3">
            <Card.Header className="d-flex justify-content-between align-items-start gap-2">
                <div>
                    <h2 className="h5 mb-0">
                        {t("orders.heading", { number: invoice.number, date: formatDate(invoice.ordered) })}
                    </h2>
                    {invoice.user_name}
                </div>
                <Badge bg={badge.colour} className="text-wrap">
                    {badge.text}
                </Badge>
            </Card.Header>
            <ListGroup variant="flush">
                {invoice.lines.map((line) => (
                    <ListGroup.Item key={line.id} className="d-flex justify-content-between gap-2">
                        <span>
                            {line.quantity} × {localized(line, "name")}
                            {line.size && ` (${line.size})`}
                            {line.personalisation && <span className="d-block small">{line.personalisation}</span>}
                        </span>
                        <span className="text-nowrap">{formatPrice(String(Number(line.price) * line.quantity))}</span>
                    </ListGroup.Item>
                ))}
            </ListGroup>
            <Card.Body>
                <p className={open && marks ? "mb-2" : "mb-0"}>
                    {t("invoices.amounts", {
                        total: formatPrice(invoice.total),
                        invoiced: formatPrice(invoice.amount),
                    })}
                    {invoice.reference && ` (${invoice.reference})`}
                </p>
                <CycleStatus invoice={invoice} marks={marks} />
                {invoice.contact_id !== undefined && <ContactId invoice={invoice} />}
                {open !== 0 && marks && (
                    <Form
                        onSubmit={(event) => {
                            event.preventDefault();
                            void run([{ id: invoice.id, total: invoice.total, reference: reference.trim() }]);
                        }}
                        className="col-md-8 col-lg-6"
                    >
                        <Form.Label htmlFor={`invoice-reference-${invoice.id}`}>{t("invoices.reference")}</Form.Label>
                        <InputGroup>
                            <Form.Control
                                id={`invoice-reference-${invoice.id}`}
                                value={reference}
                                maxLength={50}
                                onChange={(e) => setReference(e.target.value)}
                            />
                            <Button type="submit" disabled={busy}>
                                {open > 0 ? t("invoices.markInvoiced") : t("invoices.markCredited")}
                            </Button>
                        </InputGroup>
                    </Form>
                )}
            </Card.Body>
        </Card>
    );
}

/** What is to be invoiced or credited, to make by hand and mark here. */
function Invoices() {
    const { t } = useTranslation("shop");
    const [all, setAll] = useState(false);
    const invoices = useInvoicesQuery(all);
    const marks = useHasPermission(MARK_INVOICED) === true;
    const { run, busy } = useMark();
    const { confirm, dialog } = useConfirm();
    const open = (invoices.data ?? []).filter((invoice) => due(invoice) !== 0);

    async function markAll() {
        const agreed = await confirm({
            title: t("invoices.markAll"),
            body: t("invoices.markAllBody", { count: open.length }),
            confirmLabel: t("invoices.markAll"),
        });
        if (agreed) await run(open.map((invoice) => ({ id: invoice.id, total: invoice.total })));
    }

    let content;
    if (invoices.isError) content = <LoadError message={t("loadError")} onRetry={() => void invoices.refetch()} />;
    else if (invoices.isPending) content = <LoadingIndicator />;
    else if (invoices.data.length === 0) content = <Alert variant="secondary">{t("invoices.none")}</Alert>;
    else content = invoices.data.map((invoice) => <InvoiceCard key={invoice.id} invoice={invoice} marks={marks} />);

    return (
        <>
            <div className="d-flex flex-wrap gap-2 align-items-center mb-3">
                <Form.Check
                    type="switch"
                    id="invoices-all"
                    label={t("invoices.all")}
                    checked={all}
                    onChange={(e) => setAll(e.target.checked)}
                    className="me-auto"
                />
                <Button
                    variant="outline-secondary"
                    disabled={open.length === 0}
                    onClick={() => downloadInvoices().catch(() => toast.error(t("loadError")))}
                >
                    <i className="bi bi-download me-1" aria-hidden="true" />
                    {t("invoices.export")}
                </Button>
                {marks && open.length > 1 && (
                    <Button variant="outline-primary" onClick={() => void markAll()} disabled={busy}>
                        {t("invoices.markAll")}
                    </Button>
                )}
            </div>
            {content}
            {dialog}
        </>
    );
}

export default Invoices;
