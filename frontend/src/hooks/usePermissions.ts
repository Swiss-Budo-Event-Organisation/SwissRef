import { useQuery } from "@tanstack/react-query";
import { getUser } from "../lib/auth";
import { queryKeys } from "../lib/queryKeys";
import { getProfile, type ProfileType } from "../features/Profile/utils/User";

/** What the permission checks read of a profile. */
type CurrentUser = Partial<Pick<ProfileType, "permissions" | "is_staff">>;

/**
 * A fact about the logged-in user, false without one and undefined while
 * the user is being loaded.
 */
function useCurrentUser(read: (user: CurrentUser) => boolean): boolean | undefined {
    const id = getUser();
    const query = useQuery({
        queryKey: queryKeys.fullProfile(id),
        queryFn: (obj) => getProfile(id as number, obj.signal),
        enabled: id !== undefined,
    });
    if (id === undefined || query.isError) return false;
    if (query.data === undefined) return undefined;
    return read(query.data);
}

/** The name of the logged-in user, "" while it is not loaded. */
export function useUserName(): string {
    const id = getUser();
    const query = useQuery({
        queryKey: queryKeys.fullProfile(id),
        queryFn: (obj) => getProfile(id as number, obj.signal),
        enabled: id !== undefined,
    });
    return [query.data?.first_name, query.data?.last_name].filter(Boolean).join(" ");
}

/** Whether the logged-in user has a model permission such as "competition.add_event". */
export function useHasPermission(permission: string): boolean | undefined {
    return useCurrentUser((user) => (user.permissions ?? []).includes(permission));
}

export const VIEW_RANKING = "competition.view_ranking";
export const VIEW_DETAILED_RANKING = "competition.view_detailed_ranking";
export const VIEW_LOG = "audit.view_logentry";
export const VIEW_ERRORS = "errorlog.view_errorlog";
export const VIEW_ITEMS = "shop.view_item";
export const CHANGE_ITEMS = "shop.change_item";
export const VIEW_STOCK = "shop.view_delivery";
export const ORDER_ITEMS = "shop.add_order";
export const VIEW_ORDERS = "shop.view_order";
export const PROCESS_ORDERS = "shop.change_order";
export const VIEW_INVOICES = "shop.view_invoice";
export const MARK_INVOICED = "shop.change_invoice";
export const MARK_COLLECTION = "shop.add_collectionpoint";
export const MANAGE_TASKS = "errorlog.manage_tasks";
export const GRADE_ALL_EVENTS = "competition.grade_all_events";
export const PURGE_APPLICATION = "competition.purge_application";

/** Whether the user may read the audit log. */
export function useCanViewLog(): boolean | undefined {
    return useHasPermission(VIEW_LOG);
}

/** Whether the user may read the error log. */
export function useCanViewErrors(): boolean | undefined {
    return useHasPermission(VIEW_ERRORS);
}

/** Whether the user may see and run the background jobs. */
export function useCanManageTasks(): boolean | undefined {
    return useHasPermission(MANAGE_TASKS);
}

/** Whether the user may see the open attendance of all competitions. */
export function useCanSeeAllAttendance(): boolean | undefined {
    return useHasPermission(GRADE_ALL_EVENTS);
}

/** Whether the user may delete applications from the database. */
export function useCanPurgeApplications(): boolean | undefined {
    return useHasPermission(PURGE_APPLICATION);
}

export const APPROVE_ACCOUNTS = "accounts.approve_account";
export const VIEW_ACCOUNTS = "accounts.view_account";

/** Whether the user may approve accounts, which includes seeing those awaiting approval. */
export function canApproveAccounts(user: CurrentUser): boolean {
    return (user.permissions ?? []).includes(APPROVE_ACCOUNTS);
}

/** Whether the user may see the accounts awaiting approval. */
export function canViewPendingAccounts(user: CurrentUser): boolean {
    return canApproveAccounts(user) || (user.permissions ?? []).includes(VIEW_ACCOUNTS);
}

export function useCanApproveAccounts(): boolean | undefined {
    return useCurrentUser(canApproveAccounts);
}

export function useCanViewPendingAccounts(): boolean | undefined {
    return useCurrentUser(canViewPendingAccounts);
}
