import { QueryClient, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { changeLanguage, currentLanguage, LANGUAGES, type Language } from "../../../i18n";
import { getUser } from "../../../lib/auth";
import { saveAccountSetting } from "./saveAccountSetting";
import { useProfileQuery } from "./useUserQueries";

function isLanguage(value: unknown): value is Language {
    return (LANGUAGES as readonly unknown[]).includes(value);
}

/**
 * Saves the language on the user's profile, so the backend also writes their
 * e-mails in it.
 */
function saveLanguage(queryClient: QueryClient, pk: number, language: Language) {
    saveAccountSetting(queryClient, pk, { language });
}

/**
 * Keeps the language shown and the logged-in user's profile in step: a
 * language saved on the profile is shown (and remembered in this browser),
 * and a profile without one gets the language shown. This happens once, when
 * the profile is first loaded; after that the language shown is the one the
 * user picked, and it is saved on the profile (useChangeLanguage). Applying
 * every later profile too would switch back to the old language when a
 * profile loaded before the save arrives, and the interface would flicker.
 */
export function useProfileLanguage(pk: number) {
    const queryClient = useQueryClient();
    const saved = useProfileQuery(pk).data?.account?.language;
    const appliedFor = useRef<number | undefined>(undefined);
    useEffect(() => {
        if (saved === undefined || appliedFor.current === pk) return;
        appliedFor.current = pk;
        if (isLanguage(saved)) {
            if (saved !== currentLanguage()) changeLanguage(saved);
        } else {
            saveLanguage(queryClient, pk, currentLanguage());
        }
    }, [pk, saved, queryClient]);
}

/** Shows the interface in the language and, when logged in, saves it on the profile. */
export function useChangeLanguage() {
    const queryClient = useQueryClient();
    return useCallback(
        (language: Language) => {
            changeLanguage(language);
            const pk = getUser();
            if (pk !== undefined) saveLanguage(queryClient, pk, language);
        },
        [queryClient],
    );
}
