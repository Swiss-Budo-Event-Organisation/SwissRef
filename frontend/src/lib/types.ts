export type EventType = {
    name: string;
    id: number;
    info: string;
    location: LocationType;
    competitions?: CompetitionType[];
    slug: string;
    creator: number | null;
    created: string;
    modified: string;
    start: string;
    end: string | null;
    can_edit?: boolean;
    /** Whether the user is a member, admin or observer of one of the categories of the event. */
    in_my_categories?: boolean;
    can_view_details?: boolean;
    /** The accommodation offered at the event. */
    accommodations?: AccommodationOfferType[];
    /** The user's own accommodation request for the event, if they made one. */
    own_accommodation_request?: AccommodationRequestType | null;
    /** Whether the user may see and forward the accommodation requests (admins, invitors). */
    can_manage_accommodation?: boolean;
    /** Viewers of a category read the accommodation list, and do nothing with it. */
    can_view_accommodation?: boolean;
    /** Whether the user may download the expense form (admins, invitors, head referees). */
    can_download_expenses?: boolean;
};
/** An accommodation offered at an event. */
export type AccommodationOfferType = {
    id: number;
    name: string;
    /** The earliest check-in and latest check-out, in the local time of the event, if limited. */
    start: string | null;
    end: string | null;
    type: number;
    type_display: string;
    info: string;
    address: AddressType & { id: number };
};
/** A referee's accommodation request for an event: an offer, or none (accommodation null). */
export type AccommodationRequestType = {
    id: number;
    event: number;
    accommodation: number | null;
    accommodation_name: string | null;
    arrival: string | null;
    departure: string | null;
    remark: string;
    /** Whether the referee may still change it: until they are invited. */
    can_edit: boolean;
};
/** What the referee enters for a request. */
export type AccommodationRequestInput = {
    accommodation: number | null;
    arrival: string | null;
    departure: string | null;
    remark: string;
};
export type LocationType = {
    id: number;
    name: string;
    description: string;
    address: number;
};
export type AddressType = {
    street: string;
    house_number: string | null;
    area_code: string | null;
    city: string;
    country: string | null;
};
export type CompetitionType = {
    id: number;
    event: number;
    category: number[];
    competition_fields: number | null;
    invitor: number;
    desired_level: number;
    minimum_level: number | null;
    start: string;
    info: string;
    observers: number | null;
    referees: number | null;
    duration: string;
    application: boolean;
    application_open: string | null;
    application_close: string | null;
    modified: string;
    /** Whether the user may apply for the competition (the apply permission and a member group of its categories). */
    can_apply?: boolean;
    /** Why the user may not apply: no permission, not a member of its categories, or too low a license. */
    apply_blocked?: "permission" | "category" | "license" | null;
    /** Whether the user may prepare the invitation (its invitor, staff). */
    can_invite?: boolean;
    /** Whether the applications of this day are shown to the user. */
    can_view_applications?: boolean;
    /** Viewers of a category read the invitation and, once started, the attendance. */
    can_view_invitation?: boolean;
    can_view_attendance?: boolean;
    /** Whether the user may confirm the attendance (admins and head referees of the event, staff). */
    can_confirm_attendance?: boolean;
    /** Whether the user may open the attendance to enter grades (observers, also those who confirm it). */
    can_enter_grades?: boolean;
    can_give_feedback?: boolean;
    /** Whether an invitation was sent; observers are checked against the categories only then. */
    invitation_sent?: boolean;
    /** The user's own application for the competition, if any. */
    own_application?: OwnApplicationSummary | null;
};
export type OwnApplicationSummary = {
    id: number;
    status: number;
    /** Whether the user may still withdraw it: until the invitation is sent. */
    can_cancel: boolean;
};
export type LicenseType = {
    id: number;
    name: string;
    parent?: number;
};

export type ApplicationType = {
    id: number;
    user: number;
    created: string;
    modified: string;
    accommodation_request?: number | AccommodationRequestType | null;
    competition: number;
    status: number;
    /** Whether the invitation sent last invites this application. */
    has_invitation?: boolean;
    /** Whether the user may still withdraw it: until the invitation is sent. */
    can_cancel?: boolean;
    /** The competition applied for, in the user's own applications. */
    competition_overview?: CompetitionOverviewType;
};

/** A competition with its event, as listed with the user's own applications. */
export type CompetitionOverviewType = {
    id: number;
    start: string;
    info: string;
    event: {
        id: number;
        name: string;
        location: LocationType;
        start: string;
        end: string | null;
    };
};

export type UserType = {
    id?: number;
    firstname?: string;
    lastname?: string;
    isAuthenticated?: boolean;
};

export type ExamType = {
    id: number;
    candidate: number;
    license: number;
    chief_examiner?: number;
    /** ISO date, such as "2024-05-01". */
    date?: string;
    address?: number;
    /** The grade linked to the exam, none by default. */
    grade?: number | null;
    /** The number of the linked grade, e.g. "8.50". */
    grade_value?: string | null;
    passed: boolean;
    /** The linked grade's note to the candidate, if any. */
    feedback_note?: string;
    /** The linked grade's administrative note, only for those who may read it. */
    admin_note?: string;
};

export type ThemeLiteral = "light" | "dark";

/** A referee as offered in a form (api/referees/). */
export type RefereeOptionType = { id: number; name: string; /** Id of the referee's user. */ user?: number };

/** The operator of this installation, as configured on the server; values not set are empty. */
export type LegalNoticeType = {
    organisation: { name: string; address: string; email: string };
    /** Null unless the shop has its own details. */
    shop_organisation: {
        name: string;
        address: string;
        email: string;
        phone: string;
        website: string;
        uid: string;
    } | null;
    data_location: string;
    source_code_url: string;
};
