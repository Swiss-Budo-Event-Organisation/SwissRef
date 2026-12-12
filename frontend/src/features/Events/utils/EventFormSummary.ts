import i18n from "../../../i18n";
import { EventForm as EventFormState, EventFormErrors } from "./EventForm";

/** The label of a field, by its key in "events". */
const label = (key: string) => i18n.t(`events:${key}` as "events:form.name");

/** Ids and the keys of the labels of the fields, to link the error summary to them. */
const EVENT_FIELDS: Record<string, [string, string]> = {
    name: ["event-name", "form.name"],
    info: ["event-info", "day.info"],
    status: ["event-status", "form.status"],
};
const LOCATION_FIELDS: Record<string, [string, string]> = {
    name: ["location-name", "form.venueName"],
    description: ["location-description", "form.description"],
    street: ["location-street", "form.street"],
    houseNumber: ["location-house-number", "form.number"],
    areaCode: ["location-area-code", "form.areaCode"],
    city: ["location-city", "form.city"],
    country: ["location-country", "form.country"],
};
/** The field's id within a day (see CompetitionDayFields) and the key of its label. */
const DAY_FIELDS: Record<string, [string, string]> = {
    date: ["date", "day.date"],
    startTime: ["start", "day.start"],
    endTime: ["end", "day.end"],
    category: ["category", "day.categories"],
    invitor: ["invitor", "day.invitor"],
    minimumLevel: ["minimum-level", "day.minimumLevel"],
    desiredLevel: ["desired-level", "day.desiredLevel"],
    competitionFields: ["mats", "day.mats"],
    referees: ["referees", "day.referees"],
    observers: ["observers", "day.observers"],
    applicationOpen: ["application-open", "day.applicationOpen"],
    applicationClose: ["application-close", "day.applicationClose"],
    info: ["info", "day.info"],
};

/** The field's id within an accommodation (see AccommodationFields) and the key of its label. */
const ACCOMMODATION_FIELDS: Record<string, [string, string]> = {
    name: ["name", "accommodation.name"],
    type: ["type", "accommodation.type"],
    start: ["start", "accommodation.checkIn"],
    end: ["end", "accommodation.checkOut"],
    info: ["info", "accommodation.info"],
    street: ["street", "form.street"],
    houseNumber: ["house-number", "form.number"],
    areaCode: ["area-code", "form.areaCode"],
    city: ["city", "form.city"],
    country: ["country", "form.country"],
};

export type SummaryItem = { key: string; target: string | null; text: string };

/** One entry per field error, pointing at the field to correct. */
export function summaryItems(errors: EventFormErrors, form: EventFormState, locationMode: string): SummaryItem[] {
    const items: SummaryItem[] = [];
    const add = (key: string, target: string | null, label: string, messages: string[]) =>
        messages.forEach((message) => items.push({ key: `${key}-${message}`, target, text: `${label}: ${message}` }));
    for (const [field, messages] of Object.entries(errors.event)) {
        if (field === "location") {
            add(
                "event-location",
                locationMode === "existing" ? "event-location" : "location-name",
                label("form.location"),
                messages,
            );
        } else {
            const [id, key] = EVENT_FIELDS[field] ?? [null, null];
            add(`event-${field}`, id, key ? label(key) : field, messages);
        }
    }
    for (const [field, messages] of Object.entries(errors.newLocation)) {
        const [id, key] = LOCATION_FIELDS[field] ?? [null, null];
        add(`location-${field}`, id, label("form.summaryLocation") + (key ? label(key) : field), messages);
    }
    for (const [index, dayErrors] of Object.entries(errors.competitions)) {
        const day = form.competitions[Number(index)];
        for (const [field, messages] of Object.entries(dayErrors)) {
            const [suffix, key] = DAY_FIELDS[field] ?? [null, null];
            const target = day && suffix ? `day-${day.key}-${suffix}` : null;
            const text = i18n.t("events:form.summaryDay", {
                number: Number(index) + 1,
                label: key ? label(key) : field,
            });
            add(`day-${index}-${field}`, target, text, messages);
        }
    }
    for (const [index, found] of Object.entries(errors.accommodations)) {
        const accommodation = form.accommodations[Number(index)];
        for (const [field, messages] of Object.entries(found)) {
            const [suffix, key] = ACCOMMODATION_FIELDS[field] ?? [null, null];
            const target = accommodation && suffix ? `accommodation-${accommodation.key}-${suffix}` : null;
            const text = i18n.t("events:form.summaryAccommodation", {
                number: Number(index) + 1,
                label: key ? label(key) : field,
            });
            add(`accommodation-${index}-${field}`, target, text, messages);
        }
    }
    return items;
}
