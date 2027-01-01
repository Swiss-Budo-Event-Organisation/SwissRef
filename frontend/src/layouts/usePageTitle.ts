import { RefObject, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigationType } from "react-router-dom";
import i18n from "../i18n";

/** The keys of the pages' titles (in "common", under "titles") by path, the most specific first. */
const TITLES: [RegExp, string][] = [
    [/^\/$/, "dashboard"],
    [/^\/events\/new$/, "newEvent"],
    [/^\/events\/past$/, "pastEvents"],
    [/^\/events\/search$/, "eventSearch"],
    [/^\/events\/\d+\/details$/, "applicationsOverview"],
    [/^\/events\/\d+\/edit$/, "editEvent"],
    [/^\/events\/\d+\/expenses$/, "expenses"],
    [/^\/events\/\d+$/, "event"],
    [/^\/events$/, "upcomingEvents"],
    [/^\/competitions\/\d+\/invitation$/, "invitation"],
    [/^\/competitions\/\d+\/attendance\/grades$/, "attendanceAndGrades"],
    [/^\/competitions\/\d+\/feedback$/, "contestFeedback"],
    [/^\/feedback\/\d+\/edit$/, "contestFeedback"],
    [/^\/competitions\/\d+\/attendance$/, "attendanceAndGrades"],
    [/^\/users\/new$/, "addUser"],
    [/^\/users$/, "users"],
    [/^\/shop$/, "shop"],
    [/^\/shop\/items\/\d+$/, "shopItem"],
    [/^\/shop\/manage$/, "shopManage"],
    [/^\/shop\/manage\/items\/new$/, "newShopItem"],
    [/^\/shop\/manage\/items\/\d+$/, "editShopItem"],
    [/^\/shop\/stock$/, "shopStock"],
    [/^\/assignment\/grid$/, "assignmentGrid"],
    [/^\/assignment\/overview$/, "assignmentOverview"],
    [/^\/assignment$/, "assignment"],
    [/^\/grades\/\d+$/, "grade"],
    [/^\/grades$/, "grades"],
    [/^\/mail$/, "mail"],
    [/^\/ranking(\/events)?$/, "ranking"],
    [/^\/history$/, "history"],
    [/^\/worker\/schedules$/, "workerSchedules"],
    [/^\/worker\/history$/, "workerRuns"],
    [/^\/errors\/\d+$/, "error"],
    [/^\/errors$/, "errors"],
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
    [/^\/legal$/, "legal"],
    [/^\/login$/, "login"],
    [/^\/logout$/, "logout"],
    [/^\/register$/, "register"],
];

/** The longest name of an event, exam or person in a title, so a tab still shows the page's own name. */
export const TITLE_NAME_LENGTH = 25;

/** The name shortened to TITLE_NAME_LENGTH characters, with an ellipsis if it was longer. */
export function shortName(name: string): string {
    const text = name.trim();
    return text.length > TITLE_NAME_LENGTH ? `${text.slice(0, TITLE_NAME_LENGTH - 1).trimEnd()}…` : text;
}

/** The name of the record the page shows (an event, an exam), set by useRecordTitle. */
let recordName: string | undefined;

/**
 * The title of the page at the path, e.g. "Profile – SwissRef", with the
 * name of the record shown after the page's own, e.g. "Event: Swiss Open – SwissRef".
 * A path no page answers to is the "page not found" page.
 */
export function pageTitle(pathname: string, name: string | undefined = recordName): string {
    const path = pathname.replace(/\/+$/, "") || "/";
    const key = TITLES.find(([pattern]) => pattern.test(path))?.[1] ?? "notFound";
    const app = i18n.t("app");
    const title = i18n.t(`titles.${key}` as "titles.event");
    return `${name ? `${title}: ${shortName(name)}` : title} – ${app}`;
}

/**
 * Adds the name of the record a page shows to the title of the document,
 * once it is loaded, so open tabs of different events can be told apart.
 */
export function useRecordTitle(name: string | undefined) {
    const { i18n: current } = useTranslation();
    useEffect(() => {
        recordName = name;
        document.title = pageTitle(window.location.pathname);
        return () => {
            recordName = undefined;
        };
    }, [name, current.language]);
}

/**
 * Names the document after the page shown and, when the user moves to
 * another page, moves the focus to the main content, so screen readers
 * announce the new page instead of staying on the link that was used.
 * A new page starts at the top; going back keeps the position.
 */
export function usePageTitle(main: RefObject<HTMLElement | null>) {
    const { pathname } = useLocation();
    const { i18n: current } = useTranslation();
    const navigationType = useNavigationType();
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
        // Going back (or forward) is left to ScrollRestoration, which shows the page as it was left.
        if (navigationType !== "POP") window.scrollTo({ top: 0 });
        // Only a new page counts, not how it was reached.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [pathname, main]);
}
