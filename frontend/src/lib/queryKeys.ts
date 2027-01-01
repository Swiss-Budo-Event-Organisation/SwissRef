/**
 * The keys of the react-query cache, in one place. A shorter key is the
 * prefix of the longer ones and invalidates them too, e.g. event(1) also
 * invalidates eventApplications(1).
 */
import type { FeedbackFilter } from "../features/Feedback/utils/Feedback";
import type { ErrorFilter } from "../features/ErrorLog/utils/ErrorLog";
import type { RunFilter } from "../features/Worker/utils/Worker";
import type { AuditFilter } from "../features/AuditLog/utils/AuditLog";
import type { GradeFilter } from "../features/Grades/utils/GradeList";
import type { RankingFilter } from "../features/Ranking/utils/Ranking";
import type { ExaminationFilter } from "../features/Examinations/utils/Examinations";
import type { HistoricSearchType } from "../features/Profile/utils/User";
import type { EventSearchType } from "../features/Events/utils/EventSearch";
import type { PastEventsFilterType, PastEventsTab } from "../features/Events/utils/PastEvents";

export const queryKeys = {
    // The operator's details of the imprint and privacy page.
    legal: () => ["legal"] as const,
    // Lookups shared by the forms.
    licenses: () => ["licenses"] as const,
    referees: () => ["referees"] as const,
    // Under `referees`, so that whatever changes the referees refreshes it too.
    refereeSearch: (search: string, examiners: boolean) => ["referees", "search", examiners, search] as const,
    locations: () => ["locations"] as const,
    categories: () => ["categories"] as const,
    addresses: () => ["address"] as const,
    address: (pk: number) => ["address", pk] as const,

    // Users: the full profile (the user's own, or for those who may see it),
    // the redacted profiles of everyone, and the user administration.
    fullProfiles: () => ["profile"] as const,
    fullProfile: (pk: number | undefined) => ["profile", pk] as const,
    profiles: () => ["profiles"] as const,
    managedUser: (pk: number) => ["users", pk, "manage"] as const,
    createUserOptions: () => ["users", "create", "options"] as const,
    pendingAccounts: () => ["accounts", "pending"] as const,
    groups: () => ["accounts", "groups"] as const,
    authenticators: () => ["authenticators"] as const,
    sessions: () => ["sessions"] as const,
    pushKey: () => ["push", "key"] as const,
    calendarFeed: () => ["calendar"] as const,
    notifications: (channel: "push" | "email") => ["notifications", channel] as const,

    // Events: the upcoming ones, also the prefix of the past ones.
    events: () => ["events"] as const,
    pastEvents: () => ["events", "past"] as const,
    pastEventsPage: (tab: PastEventsTab, search: string, filter: PastEventsFilterType) =>
        ["events", "past", tab, search, filter] as const,
    eventSearch: () => ["events", "search"] as const,
    eventSearchResults: (criteria: EventSearchType | null) => ["events", "search", criteria] as const,
    allEvents: () => ["event"] as const,
    event: (pk: number) => ["event", pk] as const,
    editableEvent: (pk: number) => ["event", pk, "edit"] as const,
    eventApplications: (pk: number) => ["event", pk, "applications"] as const,
    eventGrades: (pk: number | null) => ["event", pk, "grades"] as const,
    eventAccommodation: (pk: number) => ["event", pk, "accommodation"] as const,
    eventExpenses: (pk: number) => ["event", pk, "expenses"] as const,
    eventExpenseLog: (pk: number) => ["event", pk, "expenses", "log"] as const,
    ownExpenses: (pk: number) => ["event", pk, "expenses", "mine"] as const,

    // Competitions.
    invitation: (competition: number) => ["competition", competition, "invitation"] as const,
    feedbackForm: (competition: number) => ["competition", competition, "feedback"] as const,
    // All lists of contest feedback start with "feedback".
    feedbackList: (filter: FeedbackFilter) => ["feedback", "list", filter] as const,
    ownFeedback: () => ["feedback", "own"] as const,
    feedbackEntry: (pk: number) => ["feedback", pk] as const,
    attendance: (competition: number) => ["competition", competition, "attendance"] as const,

    // The shop's catalogue: the items, their categories and the VAT rates.
    shopItems: () => ["shop", "items"] as const,
    // Under the items, so that whatever changes them outdates the pages too.
    shopItemPages: () => ["shop", "items", "pages"] as const,
    shopCategories: () => ["shop", "categories"] as const,
    shopVatRates: () => ["shop", "vatRates"] as const,
    shopStock: () => ["shop", "stock"] as const,
    shopDeliveries: () => ["shop", "deliveries"] as const,
    shopCorrections: () => ["shop", "corrections"] as const,
    shopOrders: () => ["shop", "orders"] as const,
    // Everyone's orders, for those who process them; without a filter, all of them.
    shopManagedOrders: (filter?: string) =>
        filter ? (["shop", "managedOrders", filter] as const) : (["shop", "managedOrders"] as const),
    shopMadeToOrder: () => ["shop", "madeToOrder"] as const,
    shopCycleContacts: (invoice: number) => ["shop", "cycleContacts", invoice] as const,
    shopCycleSearch: (term: string) => ["shop", "cycleSearch", term] as const,
    shopCycleProducts: (term: string) => ["shop", "cycleProducts", term] as const,
    shopInvoices: (all?: boolean) =>
        all === undefined ? (["shop", "invoices"] as const) : (["shop", "invoices", all] as const),
    // The events at which orders are collected, and the mark of one event.
    shopCollectionEvents: (all?: boolean) =>
        all === undefined ? (["shop", "collectionEvents"] as const) : (["shop", "collectionEvents", all] as const),
    shopCollectionPoint: (event: number) => ["shop", "collectionPoint", event] as const,

    // Examinations: the list (by filter), one examination and what the user may do.
    examinations: () => ["examinations"] as const,
    examinationPage: (filter: ExaminationFilter) => ["examinations", "list", filter] as const,
    examination: (pk: number) => ["examinations", pk] as const,
    examinationOptions: () => ["examinations", "options"] as const,

    // The change log of an object, e.g. target "competition.event:3".
    auditLog: (target: string, filter: AuditFilter) => ["audit-log", target, filter] as const,

    // The background worker: the runs of tasks (by status) and the periodic tasks.
    workerRuns: (filter: RunFilter) => ["worker", "runs", filter] as const,
    workerSchedules: () => ["worker", "schedules"] as const,

    // The error log: the list (by filter) and one error.
    errorLogAll: () => ["error-log"] as const,
    errorLog: (filter: ErrorFilter) => ["error-log", "list", filter] as const,
    errorLogEntry: (pk: number) => ["error-log", pk] as const,

    // The overview after login.
    dashboard: () => ["dashboard"] as const,

    // The user's own applications, grades and exams.
    applications: () => ["applications"] as const,
    /** Without criteria all of them, with criteria (null while there are none yet) a search. */
    ownApplications: (user: number, criteria?: HistoricSearchType | null) =>
        criteria === undefined
            ? (["applications", "user", user] as const)
            : (["applications", "user", user, criteria] as const),
    receivedInvitations: () => ["application"] as const,
    receivedInvitation: (application: number) => ["application", application, "invitation"] as const,
    grades: () => ["grades"] as const,
    /** The admin list of all grades (by filter) and one grade. */
    gradePage: (filter: GradeFilter) => ["grades", "list", filter] as const,
    gradeOptions: () => ["grades", "options"] as const,
    grade: (pk: number) => ["grades", "detail", pk] as const,
    ownGrades: () => ["grades", "own"] as const,
    // Under `grades`, so that a changed grade refreshes it too.
    ranking: (filter: RankingFilter, details: boolean) => ["grades", "ranking", filter, details] as const,
    allOwnExaminations: () => ["examination"] as const,
    ownExaminations: (user: number) => ["examination", "user", user] as const,

    // Assigning referees to several competitions at once.
    assignmentOptions: () => ["assignment", "options"] as const,
    mailOptions: () => ["mail", "options"] as const,
    mailUsers: () => ["mail", "users"] as const,
    assignmentCompetitions: () => ["assignment", "competitions"] as const,
    assignment: (competitions: number[], referees: number[], groups: number[]) =>
        ["assignment", "grid", competitions, referees, groups] as const,
};
