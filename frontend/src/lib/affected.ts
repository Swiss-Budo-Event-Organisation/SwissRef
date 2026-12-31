/**
 * What each kind of save changes: the one place that says which loaded data
 * is outdated by it. A key also covers the longer keys under it (see
 * queryKeys), so event(1) includes the applications, grades, accommodation
 * requests and expenses of the event, and events() the past events and the
 * search.
 *
 * Only data that stays fresh for a while matters here. What is loaded with
 * REFETCH_ON_MOUNT or ALWAYS_FRESH, such as the dashboard, is loaded again
 * whenever it is shown anyway.
 */
import { QueryClient, QueryKey } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";

/** Where a referee's applications, invitations and requests show. */
const ownParticipation = () => [queryKeys.events(), queryKeys.applications(), queryKeys.receivedInvitations()];

/** What shows the names, licenses and contact details of users. */
const people = () => [
    queryKeys.profiles(),
    queryKeys.referees(),
    queryKeys.allEvents(),
    ...ownParticipation(),
    queryKeys.grades(),
];

export const affected = {
    people,
    /** An event, or applications, invitations, requests or attendance for it. */
    event: (event: number): QueryKey[] => [queryKeys.event(event), ...ownParticipation()],
    /** The same where the event is not known, e.g. withdrawing an application. */
    anyEvent: (): QueryKey[] => [queryKeys.allEvents(), ...ownParticipation()],
    /** A new user, who has not taken part in anything. */
    newUser: (): QueryKey[] => [queryKeys.profiles(), queryKeys.referees()],
    /** A user's details, also the logged-in user's own. */
    user: (): QueryKey[] => [...people(), queryKeys.fullProfiles()],
    /** A change of the shop's items or categories. */
    shopCatalogue: (): QueryKey[] => [queryKeys.shopItems(), queryKeys.shopCategories(), queryKeys.shopStock()],
    /** An order placed or cancelled; it changes what is in stock. */
    shopOrders: (): QueryKey[] => [
        queryKeys.shopOrders(),
        queryKeys.shopManagedOrders(),
        queryKeys.shopMadeToOrder(),
        queryKeys.shopInvoices(),
        queryKeys.shopItems(),
        queryKeys.shopStock(),
    ],
    /** An event marked or unmarked for collecting orders; orders show whether theirs still is. */
    shopCollection: (event: number): QueryKey[] => [
        queryKeys.shopCollectionPoint(event),
        queryKeys.shopCollectionEvents(),
        queryKeys.shopOrders(),
        queryKeys.shopManagedOrders(),
    ],
    /** A booking or setting of the stock; the shop shows what is in stock. */
    shopStock: (): QueryKey[] => [
        queryKeys.shopStock(),
        queryKeys.shopDeliveries(),
        queryKeys.shopCorrections(),
        queryKeys.shopItems(),
        queryKeys.shopOrders(),
        queryKeys.shopManagedOrders(),
        queryKeys.shopMadeToOrder(),
    ],
    /** Examinations give licenses, which decide what a referee may apply for. */
    examination: (): QueryKey[] => [
        queryKeys.examinations(),
        queryKeys.allOwnExaminations(),
        queryKeys.fullProfiles(),
        ...people(),
    ],
};

/**
 * Marks the data under the keys as outdated. What the page shows is loaded
 * again in the background, the rest when it is shown next.
 */
export function outdate(queryClient: QueryClient, keys: QueryKey[]): void {
    keys.forEach((queryKey) => void queryClient.invalidateQueries({ queryKey }));
}
