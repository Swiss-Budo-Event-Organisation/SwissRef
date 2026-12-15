import { QueryClient } from "@tanstack/react-query";
import { updateUser, type AccountStateType } from "../../Accounts/utils/Accounts";
import { queryKeys } from "../../../lib/queryKeys";
import type { ProfileType } from "../utils/User";

/**
 * Saves a setting of the interface, such as the language or the theme, on
 * the user's profile, so it follows them to other browsers. The cached
 * profile is updated first, so the hooks that apply the saved setting do
 * not switch back. A profile request already on its way started before the
 * save and would bring back the old value, so it is cancelled; and the cache
 * is set again once the save is done, in case such an answer arrived anyway.
 */
export function saveAccountSetting(
    queryClient: QueryClient,
    pk: number,
    setting: Partial<Pick<AccountStateType, "language" | "theme">>,
) {
    const key = queryKeys.fullProfile(pk);
    const apply = () =>
        queryClient.setQueryData<ProfileType>(key, (profile) =>
            profile?.account ? { ...profile, account: { ...profile.account, ...setting } } : profile,
        );
    void queryClient.cancelQueries({ queryKey: key });
    apply();
    Promise.resolve(updateUser(pk, { account: setting })).then(apply, () =>
        queryClient.invalidateQueries({ queryKey: key }),
    );
}
