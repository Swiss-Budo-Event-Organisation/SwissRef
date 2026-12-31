import api, { getRequest } from "../../../lib/api";
import { downloadFile } from "../../../lib/download";

export type InvoiceLine = {
    id: number;
    name: string;
    name_de: string;
    name_fr: string;
    size: string;
    personalisation: string;
    quantity: number;
    price: string;
};

/** What is to be invoiced of an order, and what was. */
export type Invoice = {
    id: number;
    number: number;
    user_name: string;
    ordered: string;
    /** The order as it is now. */
    total: string;
    /** What was invoiced so far. */
    amount: string;
    reference: string;
    lines: InvoiceLine[];
    /** How far it got in Cycle Invoice; empty before it was passed on. */
    step: "" | "creating" | "draft" | "confirmed" | "sent" | "cancelled";
    /** Why it was not passed on, and the HTTP status if there was one. */
    send_error:
        | ""
        | "refused"
        | "unreachable"
        | "unknown"
        | "no_product"
        | "contacts"
        | "check_draft"
        | "vat"
        | "paid"
        | "login"
        | "mismatch";
    send_status: number | null;
    /** Whether Cycle Invoice is connected and can still do something with it. */
    can_send: boolean;
    /** Whether a contact was added to Cycle Invoice for it. */
    new_contact: boolean;
};

export type CycleContact = { id: string; first_name: string; last_name: string; email: string; city: string };

/** Approve an invoice: have Cycle Invoice confirm and send it. */
export async function sendInvoice(id: number) {
    await api.post(`/api/shop/invoices/${id}/send/`);
}

export type InvoicedEntry = { id: number; total: string; reference?: string };

/** What is open, or with `all` the latest orders. */
export function getInvoices(all: boolean, signal: AbortSignal) {
    return getRequest<Invoice[]>(`/api/shop/invoices/${all ? "?all=1" : ""}`, signal);
}

export async function markInvoiced(invoices: InvoicedEntry[]) {
    await api.post("/api/shop/invoices/mark/", { invoices });
}

export async function downloadInvoices() {
    await downloadFile("/api/shop/invoices/export/", "invoices.xlsx");
}

/** What is left to invoice; below zero it is to be credited. */
export function due(invoice: Invoice): number {
    return (Math.round(Number(invoice.total) * 100) - Math.round(Number(invoice.amount) * 100)) / 100;
}

/** The contacts of Cycle Invoice that could be the user of an invoice. */
export function getContacts(id: number, signal: AbortSignal) {
    return getRequest<{ contacts: CycleContact[] }>(`/api/shop/invoices/${id}/contact/`, signal);
}

/** Take one of those contacts, or with null a new one. */
export async function chooseContact({ id, contact }: { id: number; contact: string | null }) {
    await api.post(`/api/shop/invoices/${id}/contact/`, { contact });
}
