import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../../lib/api";
import { expectNoAxeViolations } from "../../../../test/axe";
import { chooseOption, renderWithProviders } from "../../../../test/utils";
import i18n from "../../../../i18n";
import { useRefetchOnLanguageChange } from "../../../../hooks/useRefetchOnLanguageChange";
import InvitationView from "./InvitationView";

vi.mock("../../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const invitation = {
    competition: {
        id: 3,
        event: 1,
        event_name: "Swiss Open",
        location: "Dojo Bern",
        start: "2030-12-01T09:00",
        end: "2030-12-01T17:00",
        info: "",
        invitor: 7,
        referees: 2,
    },
    roles: [
        { value: "head_referee", label: "Head referee" },
        { value: "referee", label: "Referee" },
    ],
    invitation: {
        id: null,
        subject: "Invitation: Swiss Open",
        message: "",
        referees: [],
        copy_users: [],
        copy_emails: [],
        created: null,
        modified: null,
        sent: null,
    },
    last_sent: null,
    applications: [
        {
            id: 9,
            user: 8,
            name: "Jane Roe",
            status: 0,
            status_display: "Applied",
            created: "2030-10-02T10:00:00+02:00",
            has_email: true,
            selectable: true,
            accommodation_request: {
                id: 4,
                accommodation: 6,
                accommodation_name: "Hotel Bern",
                arrival: null,
                departure: null,
                remark: "Vegetarian",
            },
        },
    ],
    observers: [],
};

beforeEach(() => {
    const responses: Record<string, unknown> = {
        "/api/competition/3/invitation/": invitation,
        "/api/referees/": [
            { id: 7, user: 7, name: "John Doe" },
            { id: 8, user: 18, name: "Jane Roe" },
        ],
        "/api/events/1/accommodation-requests/": [],
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
    // The server keeps what it gets, the modification time stays the same.
    (api.put as Mock).mockResolvedValue({ data: invitation });
});

function renderView() {
    const { router } = renderWithProviders(
        <main>
            <InvitationView pk={3} />
        </main>,
        { path: "/competitions/3/invitation", routes: [{ path: "/events/1", element: <h1>Event page</h1> }] },
    );
    return router;
}

/** Makes the invitation's request fail with the status, until `recover` is called. */
function failInvitation(status: number) {
    const original = (getRequest as Mock).getMockImplementation()!;
    let failing = true;
    (getRequest as Mock).mockImplementation(async (url: string, signal?: AbortSignal) => {
        if (failing && url === "/api/competition/3/invitation/") {
            throw Object.assign(new Error(`HTTP ${status}`), { isAxiosError: true, response: { status } });
        }
        return original(url, signal);
    });
    return () => {
        failing = false;
    };
}

describe("InvitationView", () => {
    it("shows the accommodation each referee asked for", async () => {
        renderView();
        expect(await screen.findByText(/Hotel Bern · Vegetarian/)).toBeInTheDocument();
    });

    it("offers the accommodation requests for booking when the event has accommodation", async () => {
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/competition/3/invitation/")
                return { ...invitation, competition: { ...invitation.competition, has_accommodation: true } };
            if (url === "/api/referees/") return [];
            if (url === "/api/events/1/accommodation-requests/") return [];
            throw new Error(`Unexpected request ${url}`);
        });
        renderView();
        expect(await screen.findByRole("button", { name: "Accommodation requests" })).toBeInTheDocument();
    });

    it("leaves out the booking list when the event has no accommodation", async () => {
        renderView();
        await screen.findByText(/Hotel Bern · Vegetarian/);
        expect(screen.queryByRole("button", { name: "Accommodation requests" })).not.toBeInTheDocument();
    });

    it("shows the not found page for a missing competition", async () => {
        failInvitation(404);
        renderView();
        expect(await screen.findByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
    });

    it("keeps the title when the invitation fails to load and offers to try again", async () => {
        const recover = failInvitation(500);
        const user = userEvent.setup();
        renderView();
        expect(await screen.findByRole("heading", { level: 1, name: "Invitation" })).toBeInTheDocument();
        expect(screen.getByText("The invitation could not be loaded.").closest(".alert")).toHaveClass("alert-danger");

        recover();
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByRole("checkbox", { name: "Invite Jane Roe" })).toBeInTheDocument();
    });

    it("keeps the title above the refusal", async () => {
        failInvitation(403);
        renderView();
        expect(await screen.findByRole("heading", { level: 1, name: "Invitation" })).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
    });

    it("leaves without asking while nothing changed", async () => {
        const user = userEvent.setup();
        const router = renderView();
        await user.click(await screen.findByRole("link", { name: "Back to event" }));
        expect(await screen.findByRole("heading", { name: "Event page" })).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events/1");
    });

    it("asks before leaving with unsaved changes", async () => {
        const user = userEvent.setup();
        const router = renderView();
        await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
        await user.click(screen.getByRole("link", { name: "Back to event" }));

        let dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(router.state.location.pathname).toBe("/competitions/3/invitation");
        expect(screen.getByRole("checkbox", { name: "Invite Jane Roe" })).toBeChecked();

        await user.click(screen.getByRole("link", { name: "Back to event" }));
        dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Discard changes" }));
        expect(await screen.findByRole("heading", { name: "Event page" })).toBeInTheDocument();
    });

    it("warns before closing the tab only while there are changes", async () => {
        const user = userEvent.setup();
        renderView();
        const checkbox = await screen.findByRole("checkbox", { name: "Invite Jane Roe" });
        const unload = () => {
            const event = new Event("beforeunload", { cancelable: true });
            window.dispatchEvent(event);
            return event.defaultPrevented;
        };
        expect(unload()).toBe(false);
        await user.click(checkbox);
        expect(unload()).toBe(true);
        // Undoing the change is no change.
        await user.click(checkbox);
        expect(unload()).toBe(false);
    });

    it("leaves without asking once the changes are saved", async () => {
        const user = userEvent.setup();
        const router = renderView();
        await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        await waitFor(() => expect(api.put).toHaveBeenCalled());

        await user.click(screen.getByRole("link", { name: "Back to event" }));
        expect(await screen.findByRole("heading", { name: "Event page" })).toBeInTheDocument();
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events/1");
    });

    it("writes the hours of the day as a range of the language", async () => {
        renderView();
        expect(await screen.findByText(/Sunday \(1 Dec\), 09:00–17:00/)).toBeInTheDocument();
    });

    it("names the preview as a region and hides the separators from screen readers", async () => {
        renderView();
        expect(await screen.findByRole("region", { name: "E-mail preview" })).toBeInTheDocument();
        for (const separator of screen.getAllByText("·")) {
            expect(separator).toHaveAttribute("aria-hidden", "true");
        }
    });

    it("marks the subject as required", async () => {
        renderView();
        expect(await screen.findByLabelText(/^Subject/)).toHaveAttribute("aria-required", "true");
    });

    it("keeps the role selectable and the remove buttons named", async () => {
        const user = userEvent.setup();
        renderView();
        await chooseOption(user, "Add a referee who did not apply", "John Doe");
        await user.click(screen.getByRole("button", { name: "Add" }));
        expect(screen.getByRole("combobox", { name: "Role of John Doe" })).toHaveClass("table-select-wide");
        expect(screen.getByRole("button", { name: "Remove John Doe" })).toHaveClass("px-2", "py-1");
        await expectNoAxeViolations();
    });

    describe("language", () => {
        afterEach(async () => {
            await i18n.changeLanguage("en");
        });

        /** The page as the app shows it, which loads the data again in a new language. */
        function Page() {
            useRefetchOnLanguageChange();
            return <InvitationView pk={3} />;
        }

        it("shows the roles in the new language and keeps the changes", async () => {
            const original = (getRequest as Mock).getMockImplementation()!;
            (getRequest as Mock).mockImplementation(async (url: string, signal?: AbortSignal) => {
                if (url === "/api/competition/3/invitation/" && i18n.language === "de") {
                    return {
                        ...invitation,
                        roles: [
                            { value: "head_referee", label: "Hauptschiedsrichter:in" },
                            { value: "referee", label: "Schiedsrichter:in" },
                        ],
                    };
                }
                return original(url, signal);
            });
            const user = userEvent.setup();
            renderWithProviders(
                <main>
                    <Page />
                </main>,
                { path: "/competitions/3/invitation" },
            );
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            expect(screen.getByRole("option", { name: "Referee" })).toBeInTheDocument();

            await i18n.changeLanguage("de");
            expect(await screen.findByRole("option", { name: "Schiedsrichter:in" })).toBeInTheDocument();
            expect(screen.getByRole("checkbox", { name: /Jane Roe/ })).toBeChecked();
        });
    });
});
