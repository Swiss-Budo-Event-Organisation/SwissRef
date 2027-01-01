import i18n, { locale } from "../i18n";
import { LicenseType } from "./types";

/** A day (YYYY-MM-DD) as the calendar day it names, the same in every time zone. */
function calendarDay(value: string): Date {
    const [year, month, day] = value.split("-").map(Number);
    return new Date(year, month - 1, day);
}

/** A date as the language writes it, e.g. "1 Dec 2024" or "01.12.2024"; a day without time is taken as written. */
export function formatDate(date: Date | string): string {
    const value =
        typeof date === "string" ? (/^\d{4}-\d{2}-\d{2}$/.test(date) ? calendarDay(date) : new Date(date)) : date;
    return value.toLocaleDateString(locale(), { dateStyle: "medium" });
}

/** A day (YYYY-MM-DD) in digits, as the language types it, e.g. "31/12/2026" or "31.12.2026". */
export function formatNumericDate(value: string): string {
    return new Intl.DateTimeFormat(locale(), { day: "2-digit", month: "2-digit", year: "numeric" }).format(
        calendarDay(value),
    );
}

/**
 * The day (YYYY-MM-DD) typed as day, month and year, e.g. "31.12.2026" or
 * "1/2/2027"; null if it names no day.
 */
export function parseDate(text: string): string | null {
    const match = /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/.exec(text.trim());
    if (!match) return null;
    const [day, month, year] = match.slice(1).map(Number);
    const date = new Date(year, month - 1, day);
    if (date.getMonth() !== month - 1 || date.getDate() !== day) return null;
    return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/** Whether the value is a day written as YYYY-MM-DD. */
export function isDay(value: string): boolean {
    return /^\d{4}-\d{2}-\d{2}$/.test(value);
}

/** Whether the value is a day and time written as YYYY-MM-DDTHH:MM. */
export function isDateTime(value: string): boolean {
    return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value);
}

/** The value of a typed date: the day as YYYY-MM-DD, "" for no text, or else the text itself. */
export function readDate(text: string): string {
    const trimmed = text.trim();
    return parseDate(trimmed) ?? trimmed;
}

/** The message for a text that names no day. */
export function invalidDateMessage(): string {
    return i18n.t("common:date.invalid", { example: formatNumericDate(today()) });
}

/** The message for a date and time of which a part is missing or unreadable. */
export function invalidDateTimeMessage(): string {
    return i18n.t("common:date.invalidDateTime", { example: formatNumericDate(today()) });
}

/** The day of the browser as YYYY-MM-DD, as date fields want it. */
export function today(): string {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, "0");
    return `${now.getFullYear()}-${month}-${String(now.getDate()).padStart(2, "0")}`;
}

/** A date and time, e.g. "1 Dec 2024, 09:05" or "01.12.2024, 09:05". */
export function formatDateTime(date: Date | string): string {
    return new Intl.DateTimeFormat(locale(), { dateStyle: "medium", timeStyle: "short" }).format(new Date(date));
}

/** The time from start to end on one day, e.g. "09:00–17:30", as the language writes a range. */
export function formatTimeRange(start: Date | string, end: Date | string): string {
    return new Intl.DateTimeFormat(locale(), { hour: "2-digit", minute: "2-digit" }).formatRange(
        new Date(start),
        new Date(end),
    );
}

/**
 * The days from the first date to the second, shortened as the language does
 * it ("1–2 Dec 2024"); a single day if both fall on the same calendar day.
 */
export function formattedDateRange(d1: string, d2: string | null = null): string {
    const start = new Date(d1);
    if (d2 === null) return formatDate(start);
    const end = new Date(d2);
    if (start.toDateString() === end.toDateString()) return formatDate(start);
    return new Intl.DateTimeFormat(locale(), { dateStyle: "medium" }).formatRange(start, end);
}

/** A random UUID; crypto.randomUUID is only there on secure pages. */
export function uuid(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
}

export function extractDay(date: string): string {
    const dateObject = new Date(date);
    return `${dateObject.toLocaleString(locale(), { weekday: "long" })} (${dateObject.toLocaleString(locale(), { day: "numeric", month: "short" })})`;
}

export function extractTime(date: string): string {
    const dateObject = new Date(date);
    return `${dateObject.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" })}`;
}

/** The name of the license, or undefined while the licenses are unknown. */
export function license(id: number | null, licenses: LicenseType[] | undefined) {
    return licenses?.find((item) => item.id === id)?.name;
}

/** Text folded for searching: lower case, without accents, so "muller" finds "Müller". */
export function searchKey(text: string): string {
    return text
        .normalize("NFD")
        .replace(/\p{Diacritic}/gu, "")
        .toLowerCase();
}

/** Whether a label contains the search term, ignoring case, accents and the spaces around it. */
export function matchesSearch(label: string, term: string): boolean {
    return searchKey(label).includes(searchKey(term.trim()));
}
