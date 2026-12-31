import api, { getRequest } from "../../../lib/api";
import { fieldErrors, httpStatus } from "../../../lib/errors";
import { formatDate, invalidDateMessage, isDay } from "../../../lib/helper";
import {
    AccommodationOfferType,
    AccommodationRequestInput,
    AccommodationRequestType,
    EventType,
} from "../../../lib/types";
import { INVITED, NO_SHOW, PARTICIPATED } from "./Application";
import { addDays } from "./EventForm";

/** A request on the booking list of an event. */
export type BookingRequestType = {
    id: number;
    referee: number;
    name: string;
    accommodation: number;
    accommodation_name: string;
    type_display: string;
    arrival: string | null;
    departure: string | null;
    remark: string;
};

/** The request form: the offer as a string ("" for none), so it fits a radio group. */
export type RequestForm = {
    accommodation: string;
    arrival: string;
    departure: string;
    remark: string;
};

/** The stay of a request, e.g. "3 May 2026 – 5 May 2026", or nothing without dates. */
export function stay(request: { arrival: string | null; departure: string | null }): string {
    const days = [request.arrival, request.departure].filter((d): d is string => Boolean(d)).map(formatDate);
    return days.join(" – ");
}

/** The calendar day (YYYY-MM-DD) of a day or date time from the server, which sends it in local time. */
export function localDay(value: string | null): string {
    return value ? value.slice(0, 10) : "";
}

/**
 * A time from the server as the event's local wall-clock time, e.g.
 * "30 Nov 2030, 15:00". The server sends it in the local time of the
 * events; it is read as written, not moved into the browser's time zone.
 */
export function formatWallTime(value: string): string {
    return `${formatDate(localDay(value))}, ${value.slice(11, 16)}`;
}

/** The first and last day a stay may ask for: the days of check-in and check-out. */
export function offerDays(offer: AccommodationOfferType | undefined): { first?: string; last?: string } {
    return { first: localDay(offer?.start ?? null) || undefined, last: localDay(offer?.end ?? null) || undefined };
}

/** Whether the day lies outside the days the offer is available. */
function outside(day: string, offer: AccommodationOfferType | undefined): boolean {
    if (!isDay(day) || !offer) return false;
    const { first, last } = offerDays(offer);
    return Boolean((first && day < first) || (last && day > last));
}

/**
 * The form to start from: the saved request, or else no offer chosen, with
 * the stay from the evening before the first day until the last day.
 */
export function requestForm(
    request: AccommodationRequestType | null | undefined,
    event: { start: string; end: string | null },
): RequestForm {
    if (request) {
        return {
            accommodation: request.accommodation === null ? "none" : String(request.accommodation),
            arrival: request.arrival ?? "",
            departure: request.departure ?? "",
            remark: request.remark,
        };
    }
    return {
        accommodation: "",
        arrival: addDays(localDay(event.start), -1),
        departure: localDay(event.end ?? event.start),
        remark: "",
    };
}

/**
 * The stay moved into the times of the chosen offer, when it lies outside
 * them; the backend refuses such a stay.
 */
export function fitToOffer(form: RequestForm, offer: AccommodationOfferType | undefined): RequestForm {
    if (!offer) return form;
    const first = localDay(offer.start);
    const last = localDay(offer.end);
    let { arrival, departure } = form;
    if (first && isDay(arrival) && arrival < first) arrival = first;
    if (last && isDay(departure) && departure > last) departure = last;
    return { ...form, arrival, departure };
}

/** The request body; without an offer there are no dates. */
export function requestInput(form: RequestForm): AccommodationRequestInput {
    if (form.accommodation === "none" || form.accommodation === "") {
        return { accommodation: null, arrival: null, departure: null, remark: form.remark };
    }
    return {
        accommodation: Number(form.accommodation),
        arrival: form.arrival || null,
        departure: form.departure || null,
        remark: form.remark,
    };
}

/**
 * What is wrong with the form before asking the server, by field: the
 * backend checks the same (see competition.accommodation).
 */
export function requestErrors(
    form: RequestForm,
    offer: AccommodationOfferType | undefined,
    t: (key: string) => string,
): Record<string, string> {
    const errors: Record<string, string> = {};
    if (form.accommodation === "") errors.accommodation = t("events:request.choose");
    if (form.accommodation === "none" || form.accommodation === "") return errors;
    const unreadable = (day: string) => day !== "" && !isDay(day);
    if (unreadable(form.arrival)) errors.arrival = invalidDateMessage();
    else if (outside(form.arrival, offer)) errors.arrival = t("events:request.notAvailable");
    if (unreadable(form.departure)) errors.departure = invalidDateMessage();
    else if (outside(form.departure, offer)) errors.departure = t("events:request.notAvailable");
    else if (isDay(form.arrival) && form.departure && form.departure < form.arrival) {
        errors.departure = t("events:request.departureBeforeArrival");
    }
    return errors;
}

/** The server's errors of a request: by field of the dialog, and the others. */
export type RequestServerErrors = { fields: Record<string, string[]>; general: string[] };

const REQUEST_FIELDS = new Set(["accommodation", "arrival", "departure", "remark"]);

/**
 * The errors of a refused request, those of the dialog's fields apart so
 * they can be shown next to them; also when they are nested in the errors
 * of the application. Other failures show `otherwise`.
 */
export function requestServerErrors(error: unknown, otherwise: string[]): RequestServerErrors {
    const result: RequestServerErrors = { fields: {}, general: [] };
    if (httpStatus(error) !== 400) {
        result.general = otherwise;
        return result;
    }
    for (const [field, messages] of Object.entries(fieldErrors(error))) {
        if (REQUEST_FIELDS.has(field)) result.fields[field] = messages;
        else result.general.push(...messages);
    }
    return result;
}

export async function updateOwnRequest(id: number, input: AccommodationRequestInput) {
    return (await api.patch<AccommodationRequestType>(`/api/accommodation-requests/${id}/`, input)).data;
}

/** Makes the referee's request for an event they have an active application for, but no request. */
// Once one of these applications is invited the referee may no longer ask for accommodation.
const LOCKED = [INVITED, PARTICIPATED, NO_SHOW];

/** Whether one of the user's applications for the event is invited (see the backend). */
export function invitedTo(event: EventType): boolean {
    return (event.competitions ?? []).some(
        (competition) => competition.own_application && LOCKED.includes(competition.own_application.status),
    );
}

export async function createOwnRequest(event: number, input: AccommodationRequestInput) {
    return (await api.post<AccommodationRequestType>(`/api/events/${event}/accommodation-request/`, input)).data;
}

export async function getBookingRequests(event: number, signal: AbortSignal): Promise<BookingRequestType[]> {
    return getRequest(`/api/events/${event}/accommodation-requests/`, signal);
}

/** Saves a file response as a download, named as the server names it. */
async function downloadFile(url: string, fallback: string, params?: Record<string, string>) {
    const response = await api.get<Blob>(url, { responseType: "blob", params });
    const disposition = String(response.headers["content-disposition"] ?? "");
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallback;
    const objectUrl = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objectUrl);
}

/** Downloads the booking list as a CSV file, named as the server names it. */
export async function downloadBookingCsv(event: number) {
    await downloadFile(`/api/events/${event}/accommodation-requests/csv/`, "accommodation.csv");
}

/** Downloads the expense form of an event as PDF or XLSX; the bank details and addresses only if asked for. */
export async function downloadExpenseForm(
    event: number,
    format: "pdf" | "xlsx",
    includeIban: boolean,
    includeAddress: boolean = false,
) {
    const params = { ...(includeIban ? { iban: "1" } : {}), ...(includeAddress ? { address: "1" } : {}) };
    await downloadFile(
        `/api/events/${event}/expenses/${format}/`,
        `expenses.${format}`,
        Object.keys(params).length > 0 ? params : undefined,
    );
}

export type ForwardPayload = { users: number[]; emails: string[]; message: string };

/** E-mails the booking list; returns the addresses it went to. */
export async function forwardBookingList(event: number, payload: ForwardPayload): Promise<string[]> {
    return (await api.post<{ recipients: string[] }>(`/api/events/${event}/accommodation-requests/email/`, payload))
        .data.recipients;
}
