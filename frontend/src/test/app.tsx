import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { expect, type Mock } from "vitest";
import App from "../App";
import { getRequest } from "../lib/api";
import { setTokens } from "../lib/auth";
import { expectNoAxeViolations } from "./axe";
import { makeCompetition, makeEvent, makeLocation } from "./factories";
import { createTestQueryClient, logInAs, makeToken } from "./utils";

/*
 * The fixtures and helpers of the tests that render the whole app at a URL,
 * such as features/Events/EventPages.test.tsx. Each of those files mocks
 * lib/api (and lib/allauth when it logs in or out) itself, as vi.mock only
 * applies to the file it is in, and calls `beforeEach(mockAppRequests)`.
 * A test that changes `responses` puts the old value back when it is done.
 */

/** allauth's answer once the user is fully logged in. */
export function loggedIn(userId = 7) {
    const access = makeToken(userId);
    const expires = Math.floor(Date.now() / 1000) + 86400;
    setTokens(access, expires);
    return { status: 200, meta: { is_authenticated: true, access_token: access, refresh_token_expires_at: expires } };
}

export const location = makeLocation();
export const events = [
    makeEvent({ location }),
    makeEvent({
        id: 2,
        name: "Zurich Cup",
        info: "Regional cup",
        location: makeLocation({ id: 2, name: "Hall Zurich" }),
        slug: "zurich-cup",
        start: "2030-11-01T09:00",
        end: null,
    }),
];
export const competition = makeCompetition();

export const responses: Record<string, unknown> = {
    // The competitions tell the list whether the user may apply for the event.
    "/api/events/future/": events.map((event) => ({ ...event, competitions: [{ ...competition, event: event.id }] })),
    "/api/events/1/": { ...events[0], competitions: [competition] },
    "/api/events/2/": {
        ...events[1],
        competitions: [
            { ...competition, id: 4, event: 2, info: "Juniors" },
            { ...competition, id: 5, event: 2, info: "Veterans" },
        ],
    },
    "/api/events/1/edit/": {
        id: 1,
        name: "Swiss Open",
        info: "Annual tournament",
        location: 1,
        status: 0,
        competitions: [competition],
    },
    "/api/grades/?event=1&page_size=200": { results: [] },
    "/api/events/1/applications/": [
        {
            id: 9,
            user: 8,
            name: "Jane Roe",
            competition: 3,
            status: 0,
            status_display: "Applied",
            created: "2030-10-02T10:00:00+02:00",
        },
    ],
    "/api/address/5/": {
        street: "Main Street",
        house_number: "1",
        area_code: "3000",
        city: "Bern",
        country: "Switzerland",
    },
    "/api/licenses/": [
        { id: 1, name: "Regional" },
        { id: 2, name: "National B" },
    ],
    "/api/user/7/": {
        id: 7,
        username: "john",
        first_name: "John",
        last_name: "Doe",
        referee: { address: 5 },
        permissions: ["competition.add_event"],
    },
    "/api/dashboard/": {
        invitations: [],
        last_participation: null,
        actions: {
            open_attendance: [],
            invitations_to_send: [],
            expenses_to_confirm: [],
            expenses_to_review: [],
            pending_accounts: null,
        },
        birthdays: [],
        missing_referees: [],
    },
    "/api/examinations/user/": [{ id: 1, candidate: 7, license: 1, passed: true, date: "2024-05-01" }],
    "/api/applications/": { count: 0, next: null, previous: null, results: [] },
    "/api/locations/": [location],
    "/api/categories/": [
        { id: 1, name: "National", parent: null },
        { id: 2, name: "Region 1", parent: 1 },
    ],
    "/api/referees/": [
        { id: 7, user: 7, name: "John Doe" },
        { id: 8, user: 18, name: "Jane Roe" },
    ],
};

/** Answers the app's GET requests from `responses`, and fails on any other. */
export function mockAppRequests() {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
}

/** Renders the whole app, with its routes, at the path. */
export function renderApp(path: string) {
    window.history.pushState({}, "", path);
    const queryClient = createTestQueryClient();
    return render(
        <QueryClientProvider client={queryClient}>
            <App />
        </QueryClientProvider>,
    );
}

/** Logs in as John Doe, the user 7 of `responses`. */
export function logIn() {
    logInAs(7);
}

/** Opens the page, waits for its heading and its data, and runs axe on it. */
export async function expectAccessiblePage(path: string, loggedIn: boolean, heading: { name: string; level?: number }) {
    if (loggedIn) logIn();
    renderApp(path);
    expect(await screen.findByRole("heading", heading)).toBeInTheDocument();
    // Let the queries that fill the page settle before checking it.
    await waitFor(() => expect(screen.queryByRole("status", { name: /Loading/ })).not.toBeInTheDocument());
    await expectNoAxeViolations();
}
