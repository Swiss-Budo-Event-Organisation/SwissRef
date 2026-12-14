import { RefObject, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router-dom";
import i18n from "../i18n";

/** The keys of the pages' titles (in "common", under "titles") by path, the most specific first. */
const TITLES: [RegExp, string][] = [
    [/^\/$/, "dashboard"],
    [/^\/events\/new$/, "newEvent"],
    [/^\/events\/past$/, "pastEvents"],
    [/^\/events\/search$/, "eventSearch"],
    [/^\/events\/\d+\/details$/, "applicationsOverview"],
    [/^\/events\/\d+\/edit$/, "editEvent"],
    [/^\/events\/\d+$/, "event"],
    [/^\/events$/, "upcomingEvents"],
    [/^\/competitions\/\d+\/invitation$/, "invitation"],
    [/^\/competitions\/\d+\/attendance\/grades$/, "attendanceAndGrades"],
    [/^\/competitions\/\d+\/attendance$/, "attendanceAndGrades"],
    [/^\/users\/new$/, "addUser"],
    [/^\/users$/, "users"],
    [/^\/assignment\/grid$/, "assignmentGrid"],
    [/^\/assignment\/overview$/, "assignmentOverview"],
    [/^\/assignment$/, "assignment"],
    [/^\/grades\/\d+$/, "grade"],
    [/^\/grades$/, "grades"],
    [/^\/exams\/new$/, "newExam"],
    [/^\/exams\/\d+\/edit$/, "editExam"],
    [/^\/exams\/\d+$/, "exam"],
    [/^\/exams$/, "exams"],
    [/^\/profile$/, "profile"],
    [/^\/applications$/, "applications"],
    [/^\/security$/, "security"],
    [/^\/onboarding$/, "welcome"],
    [/^\/users\/pending$/, "pendingAccounts"],
    [/^\/confirm-email$/, "confirmEmail"],
    [/^\/set-password$/, "setPassword"],
    [/^\/forgot-password$/, "forgotPassword"],
    [/^\/reset-password$/, "resetPassword"],
    [/^\/login$/, "login"],
    [/^\/logout$/, "logout"],
    [/^\/register$/, "register"],
];

/** The title of the page at the path, e.g. "Profile – SwissRef". */
export function pageTitle(pathname: string): string {
    const path = pathname.replace(/\/+$/, "") || "/";
    const key = TITLES.find(([pattern]) => pattern.test(path))?.[1];
    const app = i18n.t("app");
    return key ? `${i18n.t(`titles.${key}` as "titles.event")} – ${app}` : app;
}

/**
 * Names the document after the page shown and, when the user moves to
 * another page, moves the focus to the main content, so screen readers
 * announce the new page instead of staying on the link that was used.
 */
export function usePageTitle(main: RefObject<HTMLElement | null>) {
    const { pathname } = useLocation();
    const { i18n: current } = useTranslation();
    const first = useRef(true);
    useEffect(() => {
        document.title = pageTitle(pathname);
    }, [pathname, current.language]);
    useEffect(() => {
        if (first.current) {
            first.current = false;
            return;
        }
        main.current?.focus({ preventScroll: true });
        window.scrollTo({ top: 0 });
    }, [pathname, main]);
}
