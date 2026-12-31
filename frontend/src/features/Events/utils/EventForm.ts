import i18n from "../../../i18n";
import { invalidDateMessage, invalidDateTimeMessage, isDateTime, isDay } from "../../../lib/helper";
import { getRequest } from "../../../lib/api";
import { CompetitionType, LocationType } from "../../../lib/types";

export type CompetitionDayForm = {
    /** Id of a saved competition day, null for a new one. */
    id: number | null;
    key: number;
    date: string;
    startTime: string;
    endTime: string;
    category: number[];
    invitor: string;
    minimumLevel: string;
    desiredLevel: string;
    competitionFields: string;
    referees: string;
    observers: string;
    application: boolean;
    applicationOpen: string;
    applicationClose: string;
    info: string;
};

export type NewLocationForm = {
    name: string;
    description: string;
    street: string;
    houseNumber: string;
    areaCode: string;
    city: string;
    country: string;
};

/** An accommodation offered at the event, with its address. */
export type AccommodationForm = {
    /** Id of a saved accommodation, null for a new one. */
    id: number | null;
    key: number;
    name: string;
    type: string;
    /** Earliest check-in and latest check-out, "YYYY-MM-DDTHH:MM" in local time, or empty. */
    start: string;
    end: string;
    info: string;
    street: string;
    houseNumber: string;
    areaCode: string;
    city: string;
    country: string;
};

/** The room types of an accommodation; see Accommodation.RoomType in the backend. */
export const ROOM_TYPES = [
    { value: 2, name: "double" },
    { value: 1, name: "singleSurcharge" },
    { value: 10, name: "single" },
    { value: 3, name: "triple" },
    { value: 11, name: "dorm" },
    { value: 0, name: "private" },
] as const;

/** The status of an event, stored as a number; see Event.Status in the backend. */
export const EventStatus = {
    DELETED: -2,
    ARCHIVED: -1,
    ACTIVE: 0,
    HIDDEN: 1,
    PREVIEW: 2,
} as const;
export type EventStatusValue = (typeof EventStatus)[keyof typeof EventStatus];

/** The name of a status, for its texts in "events:eventStatus". */
export const STATUS_NAMES = {
    [EventStatus.DELETED]: "deleted",
    [EventStatus.ARCHIVED]: "archived",
    [EventStatus.ACTIVE]: "active",
    [EventStatus.HIDDEN]: "hidden",
    [EventStatus.PREVIEW]: "preview",
} as const;

/** The statuses that can be chosen in the form; deleting and archiving have their own buttons. */
export const SELECTABLE_STATUSES: EventStatusValue[] = [EventStatus.ACTIVE, EventStatus.HIDDEN, EventStatus.PREVIEW];

export type EventForm = {
    name: string;
    info: string;
    status: string;
    locationMode: "existing" | "new";
    location: string;
    newLocation: NewLocationForm;
    competitions: CompetitionDayForm[];
    accommodations: AccommodationForm[];
};

/** Field name -> messages. */
export type FieldErrors = Record<string, string[]>;

export type EventFormErrors = {
    general: string[];
    event: FieldErrors;
    newLocation: FieldErrors;
    competitions: Record<number, FieldErrors>;
    accommodations: Record<number, FieldErrors>;
};

export type CategoryType = { id: number; name: string; parent: number | null };

let nextKey = 1;

export function emptyCompetitionDay(): CompetitionDayForm {
    return {
        key: nextKey++,
        id: null,
        date: "",
        startTime: "09:00",
        endTime: "17:00",
        category: [],
        invitor: "",
        minimumLevel: "",
        desiredLevel: "",
        competitionFields: "",
        referees: "",
        observers: "",
        application: true,
        applicationOpen: "",
        applicationClose: "",
        info: "",
    };
}

export function emptyAccommodation(): AccommodationForm {
    return {
        id: null,
        key: nextKey++,
        name: "",
        type: "2",
        start: "",
        end: "",
        info: "",
        street: "",
        houseNumber: "",
        areaCode: "",
        city: "",
        country: "Switzerland",
    };
}

export function emptyEventForm(): EventForm {
    return {
        name: "",
        info: "",
        status: String(EventStatus.ACTIVE),
        locationMode: "existing",
        location: "",
        newLocation: {
            name: "",
            description: "",
            street: "",
            houseNumber: "",
            areaCode: "",
            city: "",
            country: "Switzerland",
        },
        competitions: [emptyCompetitionDay()],
        accommodations: [],
    };
}

/** An event as loaded from /api/events/{id}/edit/. */
export type EditableEventType = {
    id: number;
    name: string;
    info: string;
    location: number;
    status: EventStatusValue;
    competitions: CompetitionType[];
    accommodations?: EditableAccommodationType[];
};

/** An accommodation as loaded with the event for the edit form. */
export type EditableAccommodationType = {
    id: number;
    name: string;
    type: number;
    start: string | null;
    end: string | null;
    info: string;
    address: {
        street: string;
        house_number: string;
        area_code: string;
        city: string;
        country: string;
    };
};

/** Minutes of a Django duration such as "09:30:00" or "1 02:00:00". */
export function durationMinutes(value: string): number {
    const [days, time] = value.includes(" ") ? value.split(" ") : ["0", value];
    const [hours, mins] = time.split(":").map(Number);
    return Number(days) * 24 * 60 + hours * 60 + mins;
}

function addMinutes(time: string, add: number): string {
    // Times are within one day; longer competitions end at midnight.
    const total = Math.min(minutes(time) + add, 23 * 60 + 59);
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${pad(Math.floor(total / 60))}:${pad(total % 60)}`;
}

/**
 * The local "YYYY-MM-DDTHH:MM" part of a date time from the server, which
 * sends it in the local time zone of the competitions.
 */
function localDateTime(value: string | null): string {
    return value ? value.slice(0, 16) : "";
}

function optionalId(value: number | null): string {
    return value === null ? "" : String(value);
}

/** The edit form for an event loaded from the server. */
export function eventToForm(event: EditableEventType): EventForm {
    return {
        ...emptyEventForm(),
        name: event.name,
        info: event.info,
        status: String(event.status),
        locationMode: "existing",
        location: String(event.location),
        competitions: event.competitions.map((competition) => {
            const startTime = competition.start.slice(11, 16);
            return {
                ...emptyCompetitionDay(),
                id: competition.id,
                date: competition.start.slice(0, 10),
                startTime,
                endTime: addMinutes(startTime, durationMinutes(competition.duration)),
                category: [...competition.category],
                invitor: String(competition.invitor),
                minimumLevel: optionalId(competition.minimum_level),
                desiredLevel: String(competition.desired_level),
                competitionFields: optionalId(competition.competition_fields),
                referees: optionalId(competition.referees),
                observers: optionalId(competition.observers),
                application: competition.application,
                applicationOpen: localDateTime(competition.application_open),
                applicationClose: localDateTime(competition.application_close),
                info: competition.info,
            };
        }),
        accommodations: (event.accommodations ?? []).map((accommodation) => ({
            ...emptyAccommodation(),
            id: accommodation.id,
            name: accommodation.name,
            type: String(accommodation.type),
            start: localDateTime(accommodation.start),
            end: localDateTime(accommodation.end),
            info: accommodation.info,
            street: accommodation.address.street,
            houseNumber: accommodation.address.house_number,
            areaCode: accommodation.address.area_code,
            city: accommodation.address.city,
            country: accommodation.address.country,
        })),
    };
}

export function emptyErrors(): EventFormErrors {
    return { general: [], event: {}, newLocation: {}, competitions: {}, accommodations: {} };
}

/** Shift a "YYYY-MM-DD" date by a number of days. */
export function addDays(date: string, days: number): string {
    if (!isDay(date)) return date;
    const value = new Date(`${date}T00:00:00Z`);
    value.setUTCDate(value.getUTCDate() + days);
    return value.toISOString().slice(0, 10);
}

/**
 * A copy of a competition day for the following day: same settings,
 * including the registration period, which is usually shared by all days of
 * an event.
 */
export function nextCompetitionDay(day: CompetitionDayForm): CompetitionDayForm {
    return {
        ...day,
        key: nextKey++,
        id: null,
        category: [...day.category],
        date: addDays(day.date, 1),
    };
}

/** A day's or accommodation's values without its key, which only tells React the entries apart. */
function withoutKey<T extends { key: number }>(entry: T): Omit<T, "key"> {
    const values: Partial<T> = { ...entry };
    delete values.key;
    return values as Omit<T, "key">;
}

/** Whether the form differs from how it started, i.e. leaving it would lose changes. */
export function formChanged(initial: EventForm, current: EventForm): boolean {
    const comparable = (form: EventForm) =>
        JSON.stringify({
            ...form,
            competitions: form.competitions.map(withoutKey),
            accommodations: form.accommodations.map(withoutKey),
        });
    return comparable(initial) !== comparable(current);
}

/** Whether removing the day loses something: it is saved or anything was entered. */
export function dayHasContent(day: CompetitionDayForm): boolean {
    if (day.id !== null) return true;
    return JSON.stringify(withoutKey(day)) !== JSON.stringify(withoutKey(emptyCompetitionDay()));
}

/** The current local time as a "YYYY-MM-DDTHH:MM" value. */
export function nowLocal(now: Date = new Date()): string {
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

/** Categories in tree order, sub-categories indented below their parent. */
export function categoryOptions(categories: CategoryType[]) {
    const result: { value: number; label: string; level: number }[] = [];
    const ids = new Set(categories.map((c) => c.id));
    const visit = (parent: number | null, level: number) => {
        categories
            .filter((c) => (parent === null ? c.parent === null || !ids.has(c.parent) : c.parent === parent))
            .forEach((c) => {
                result.push({ value: c.id, label: c.name, level });
                visit(c.id, level + 1);
            });
    };
    visit(null, 0);
    return result;
}

function minutes(time: string): number {
    const [hours, mins] = time.split(":").map(Number);
    return hours * 60 + mins;
}

/** Duration between two "HH:MM" times as "HH:MM:00", or null if not positive. */
export function duration(startTime: string, endTime: string): string | null {
    if (!startTime || !endTime) return null;
    const total = minutes(endTime) - minutes(startTime);
    if (total <= 0) return null;
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${pad(Math.floor(total / 60))}:${pad(total % 60)}:00`;
}

function optionalNumber(value: string): number | null {
    return value === "" ? null : Number(value);
}

function optionalString(value: string): string | null {
    return value === "" ? null : value;
}

/** Checks that can be done before asking the server. */
export function validateEventForm(form: EventForm): EventFormErrors {
    const errors = emptyErrors();
    const required = i18n.t("form.fieldRequired");
    if (!form.name.trim()) errors.event.name = [required];
    if (form.locationMode === "existing") {
        if (!form.location) errors.event.location = [i18n.t("events:validation.location")];
    } else {
        for (const field of ["name", "street", "city"] as const) {
            if (!form.newLocation[field].trim()) errors.newLocation[field] = [required];
        }
    }
    if (form.competitions.length === 0) {
        errors.general.push(i18n.t("events:validation.days"));
    }
    form.competitions.forEach((day, index) => {
        const dayErrors: FieldErrors = {};
        if (!day.date) dayErrors.date = [required];
        else if (!isDay(day.date)) dayErrors.date = [invalidDateMessage()];
        if (duration(day.startTime, day.endTime) === null) {
            dayErrors.endTime = [i18n.t("events:validation.end")];
        }
        if (day.category.length === 0) dayErrors.category = [i18n.t("events:validation.category")];
        if (!day.invitor) dayErrors.invitor = [required];
        if (!day.desiredLevel) dayErrors.desiredLevel = [required];
        if (day.applicationOpen && day.applicationClose && day.applicationOpen > day.applicationClose) {
            dayErrors.applicationClose = [i18n.t("events:validation.closeAfterOpen")];
        }
        if (day.applicationClose && isDay(day.date) && day.applicationClose > `${day.date}T${day.startTime}`) {
            dayErrors.applicationClose = [i18n.t("events:validation.closeBeforeStart")];
        }
        // Only sent with applications, so otherwise not checked.
        for (const field of ["applicationOpen", "applicationClose"] as const) {
            if (day.application && day[field] && !isDateTime(day[field])) {
                dayErrors[field] = [invalidDateTimeMessage()];
            }
        }
        if (Object.keys(dayErrors).length > 0) errors.competitions[index] = dayErrors;
    });
    const names = new Set<string>();
    form.accommodations.forEach((accommodation, index) => {
        const found: FieldErrors = {};
        for (const field of ["name", "street", "city"] as const) {
            if (!accommodation[field].trim()) found[field] = [required];
        }
        const name = accommodation.name.trim().toLowerCase();
        if (name && names.has(name)) found.name = [i18n.t("events:validation.accommodationName")];
        names.add(name);
        if (accommodation.start && accommodation.end && accommodation.end < accommodation.start) {
            found.end = [i18n.t("events:validation.checkOut")];
        }
        for (const field of ["start", "end"] as const) {
            if (accommodation[field] && !isDateTime(accommodation[field])) found[field] = [invalidDateTimeMessage()];
        }
        if (Object.keys(found).length > 0) errors.accommodations[index] = found;
    });
    return errors;
}

export function hasErrors(errors: EventFormErrors): boolean {
    return (
        errors.general.length > 0 ||
        Object.keys(errors.event).length > 0 ||
        Object.keys(errors.newLocation).length > 0 ||
        Object.keys(errors.competitions).length > 0 ||
        Object.keys(errors.accommodations).length > 0
    );
}

export function buildEventPayload(form: EventForm) {
    const location =
        form.locationMode === "existing"
            ? { location: Number(form.location) }
            : {
                  new_location: {
                      name: form.newLocation.name.trim(),
                      description: form.newLocation.description,
                      address: {
                          street: form.newLocation.street.trim(),
                          house_number: form.newLocation.houseNumber.trim(),
                          area_code: form.newLocation.areaCode.trim(),
                          city: form.newLocation.city.trim(),
                          country: form.newLocation.country.trim(),
                      },
                  },
              };
    return {
        name: form.name.trim(),
        info: form.info,
        status: Number(form.status),
        ...location,
        competitions: form.competitions.map((day) => ({
            id: day.id,
            start: `${day.date}T${day.startTime}`,
            duration: duration(day.startTime, day.endTime),
            category: day.category,
            invitor: Number(day.invitor),
            minimum_level: optionalNumber(day.minimumLevel),
            desired_level: Number(day.desiredLevel),
            competition_fields: optionalNumber(day.competitionFields),
            referees: optionalNumber(day.referees),
            observers: optionalNumber(day.observers),
            application: day.application,
            application_open: day.application ? optionalString(day.applicationOpen) : null,
            application_close: day.application ? optionalString(day.applicationClose) : null,
            info: day.info,
        })),
        accommodations: form.accommodations.map((accommodation) => ({
            id: accommodation.id,
            name: accommodation.name.trim(),
            type: Number(accommodation.type),
            start: optionalString(accommodation.start),
            end: optionalString(accommodation.end),
            info: accommodation.info,
            address: {
                street: accommodation.street.trim(),
                house_number: accommodation.houseNumber.trim(),
                area_code: accommodation.areaCode.trim(),
                city: accommodation.city.trim(),
                country: accommodation.country.trim(),
            },
        })),
    };
}

const competitionFieldNames: Record<string, string> = {
    start: "date",
    duration: "endTime",
    category: "category",
    invitor: "invitor",
    minimum_level: "minimumLevel",
    desired_level: "desiredLevel",
    competition_fields: "competitionFields",
    referees: "referees",
    observers: "observers",
    application_open: "applicationOpen",
    application_close: "applicationClose",
    info: "info",
};

const accommodationFieldNames: Record<string, string> = {
    name: "name",
    type: "type",
    start: "start",
    end: "end",
    info: "info",
    street: "street",
    house_number: "houseNumber",
    area_code: "areaCode",
    city: "city",
    country: "country",
};

const locationFieldNames: Record<string, string> = {
    name: "name",
    description: "description",
    street: "street",
    house_number: "houseNumber",
    area_code: "areaCode",
    city: "city",
    country: "country",
};

function messages(value: unknown): string[] {
    if (Array.isArray(value)) return value.map(String);
    if (typeof value === "string") return [value];
    return [];
}

function mapFields(data: Record<string, unknown>, names: Record<string, string>, unknown: string[]): FieldErrors {
    const result: FieldErrors = {};
    for (const [field, value] of Object.entries(data)) {
        const name = names[field];
        if (name) {
            result[name] = messages(value);
        } else {
            unknown.push(...messages(value));
        }
    }
    return result;
}

/**
 * Turn a DRF error response into errors per form field. Nested list errors
 * come either as a list or as an object keyed by the index of the failing
 * entry.
 */
export function parseServerErrors(data: unknown): EventFormErrors {
    const errors = emptyErrors();
    if (data === null || typeof data !== "object" || Array.isArray(data)) {
        errors.general.push(i18n.t("events:validation.saveFailed"));
        return errors;
    }
    for (const [field, value] of Object.entries(data as Record<string, unknown>)) {
        if (field === "name" || field === "info" || field === "location" || field === "status") {
            errors.event[field] = messages(value);
        } else if (field === "new_location" && value && typeof value === "object" && !Array.isArray(value)) {
            const { address, ...rest } = value as Record<string, unknown>;
            errors.newLocation = mapFields(rest, locationFieldNames, errors.general);
            if (address && typeof address === "object" && !Array.isArray(address)) {
                Object.assign(
                    errors.newLocation,
                    mapFields(address as Record<string, unknown>, locationFieldNames, errors.general),
                );
            }
        } else if (field === "accommodations" && value && typeof value === "object") {
            if (Array.isArray(value) && value.every((v) => typeof v === "string")) {
                errors.general.push(...messages(value));
                continue;
            }
            const entries = Array.isArray(value) ? value.map((v, i) => [String(i), v] as const) : Object.entries(value);
            for (const [index, found] of entries) {
                if (found && typeof found === "object" && !Array.isArray(found)) {
                    const { address, ...rest } = found as Record<string, unknown>;
                    const mapped = mapFields(rest, accommodationFieldNames, errors.general);
                    if (address && typeof address === "object" && !Array.isArray(address)) {
                        Object.assign(
                            mapped,
                            mapFields(address as Record<string, unknown>, accommodationFieldNames, errors.general),
                        );
                    }
                    if (Object.keys(mapped).length > 0) errors.accommodations[Number(index)] = mapped;
                }
            }
        } else if (field === "competitions" && value && typeof value === "object") {
            const entries = Array.isArray(value) ? value.map((v, i) => [String(i), v] as const) : Object.entries(value);
            if (Array.isArray(value) && value.every((v) => typeof v === "string")) {
                errors.general.push(...messages(value));
                continue;
            }
            for (const [index, dayErrors] of entries) {
                if (dayErrors && typeof dayErrors === "object" && !Array.isArray(dayErrors)) {
                    const mapped = mapFields(
                        dayErrors as Record<string, unknown>,
                        competitionFieldNames,
                        errors.general,
                    );
                    if (Object.keys(mapped).length > 0) errors.competitions[Number(index)] = mapped;
                }
            }
        } else {
            errors.general.push(...messages(value));
        }
    }
    return errors;
}

export async function getLocations(signal: AbortSignal): Promise<LocationType[]> {
    return getRequest("/api/locations/", signal);
}

export async function getCategories(signal: AbortSignal): Promise<CategoryType[]> {
    return getRequest("/api/categories/", signal);
}

export async function getEditableEvent(pk: number, signal: AbortSignal): Promise<EditableEventType> {
    return getRequest(`/api/events/${pk}/edit/`, signal);
}

/** An application as seen by the admins of an event. */
export type EventApplicationType = {
    id: number;
    user: number;
    name: string;
    competition: number;
    status: number;
    status_display: string;
    created: string;
};

export async function getEventApplications(pk: number, signal: AbortSignal): Promise<EventApplicationType[]> {
    return getRequest(`/api/events/${pk}/applications/`, signal);
}

/**
 * The saved days with a sent invitation whose categories the form changes
 * from `initial`. Their observers were checked against the categories when
 * the invitation was sent and are checked again only with a new one.
 */
export function invitedDaysWithChangedCategories(
    event: EditableEventType | undefined,
    initial: EventForm,
    form: EventForm,
): CompetitionDayForm[] {
    if (!event) return [];
    const sent = new Set(event.competitions.filter((c) => c.invitation_sent).map((c) => c.id));
    const before = new Map(initial.competitions.map((day) => [day.id, new Set(day.category)]));
    return form.competitions.filter((day) => {
        const categories = day.id === null || !sent.has(day.id) ? undefined : before.get(day.id);
        if (!categories) return false;
        return day.category.length !== categories.size || day.category.some((c) => !categories.has(c));
    });
}
