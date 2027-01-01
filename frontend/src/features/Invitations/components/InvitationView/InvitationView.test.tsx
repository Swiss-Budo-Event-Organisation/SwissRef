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
        await user.click(await screen.findByRole("button", { name: "Back" }));
        expect(await screen.findByRole("heading", { name: "Event page" })).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events/1");
    });

    it("asks before leaving with unsaved changes", async () => {
        const user = userEvent.setup();
        const router = renderView();
        await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
        await user.click(screen.getByRole("button", { name: "Back" }));

        let dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(router.state.location.pathname).toBe("/competitions/3/invitation");
        expect(screen.getByRole("checkbox", { name: "Invite Jane Roe" })).toBeChecked();

        await user.click(screen.getByRole("button", { name: "Back" }));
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

        await user.click(screen.getByRole("button", { name: "Back" }));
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

    describe("overlapping appointments", () => {
        const conflicts = [
            {
                referee: 8,
                name: "Jane Roe",
                appointments: [
                    {
                        competition: 5,
                        event: 2,
                        event_name: "Zurich Cup",
                        start: "2030-12-01T13:00",
                        end: "2030-12-01T18:00",
                        status: 2,
                        status_display: "Invited",
                    },
                ],
            },
            {
                referee: 7,
                name: "John Doe",
                appointments: [
                    {
                        competition: 6,
                        event: 4,
                        event_name: "Geneva Trophy",
                        start: "2030-11-30T09:00",
                        end: "2030-12-02T17:00",
                        status: 1,
                        status_display: "Selected",
                    },
                ],
            },
        ];

        /** The server refuses the first request with the conflicts, then takes it. */
        function refuseOnce(method: Mock) {
            method.mockRejectedValueOnce(
                Object.assign(new Error("HTTP 409"), {
                    isAxiosError: true,
                    response: {
                        status: 409,
                        data: { detail: "Some referees ...", code: "invitation_conflicts", conflicts },
                    },
                }),
            );
        }

        it("lists the referees and goes back to the invitation", async () => {
            refuseOnce(api.put as Mock);
            const user = userEvent.setup();
            renderView();
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.click(screen.getByRole("button", { name: "Save" }));

            const dialog = await screen.findByRole("dialog", { name: "Overlapping appointments" });
            expect(dialog).toHaveTextContent("These 2 referees already have an appointment at the same time:");
            const items = within(dialog).getAllByRole("listitem");
            expect(items[0]).toHaveTextContent("Jane Roe");
            expect(items[1]).toHaveTextContent(/Zurich Cup · .*1 Dec 2030, 13:00–18:00/);
            expect(within(items[1]).getByText("Invited")).toBeInTheDocument();
            expect(dialog).toHaveTextContent("Geneva Trophy");
            await expectNoAxeViolations();

            await user.click(within(dialog).getByRole("button", { name: "Back to the invitation" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.put).toHaveBeenCalledTimes(1);
            expect(screen.getByRole("checkbox", { name: "Invite Jane Roe" })).toBeChecked();
            expect(screen.queryByText("The invitation was saved.")).not.toBeInTheDocument();
            expect(screen.queryByRole("alert")).not.toBeInTheDocument();
        });

        it("saves after confirming the conflicts", async () => {
            refuseOnce(api.put as Mock);
            const user = userEvent.setup();
            renderView();
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.click(screen.getByRole("button", { name: "Save" }));

            const dialog = await screen.findByRole("dialog", { name: "Overlapping appointments" });
            await user.click(within(dialog).getByRole("button", { name: "Save anyway" }));
            await waitFor(() => expect(api.put).toHaveBeenCalledTimes(2));
            expect(api.put).toHaveBeenLastCalledWith(
                "/api/competition/3/invitation/",
                expect.objectContaining({ referees: [{ referee: 8, role: "referee" }], acknowledge_conflicts: true }),
            );
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(screen.queryByRole("alert")).not.toBeInTheDocument();
        });

        /** The server finds the conflicts before sending and takes what it gets. */
        function answerPosts(found = conflicts) {
            (api.post as Mock).mockImplementation(async (url: string) =>
                url.endsWith("/conflicts/") ? { data: { conflicts: found } } : { data: invitation },
            );
        }

        async function chooseHeadAndSend(user: ReturnType<typeof userEvent.setup>) {
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of Jane Roe" }), "Head referee");
            await user.click(screen.getByRole("button", { name: "Send invitation" }));
        }

        it("shows the conflicts before asking to send", async () => {
            answerPosts();
            const user = userEvent.setup();
            renderView();
            await chooseHeadAndSend(user);

            let dialog = await screen.findByRole("dialog", { name: "Overlapping appointments" });
            expect(api.post).toHaveBeenCalledWith(
                "/api/competition/3/invitation/conflicts/",
                expect.objectContaining({ referees: [{ referee: 8, role: "head_referee" }] }),
            );
            expect(screen.queryByRole("dialog", { name: "Send the invitation?" })).not.toBeInTheDocument();
            await user.click(within(dialog).getByRole("button", { name: "Send anyway" }));

            dialog = await screen.findByRole("dialog", { name: "Send the invitation?" });
            await user.click(within(dialog).getByRole("button", { name: "Send invitation" }));
            await waitFor(() =>
                expect(api.post).toHaveBeenLastCalledWith(
                    "/api/competition/3/invitation/send/",
                    expect.objectContaining({ acknowledge_conflicts: true }),
                ),
            );
            expect(api.post).toHaveBeenCalledTimes(2);
        });

        it("goes back from the conflicts without sending", async () => {
            answerPosts();
            const user = userEvent.setup();
            renderView();
            await chooseHeadAndSend(user);

            const dialog = await screen.findByRole("dialog", { name: "Overlapping appointments" });
            await user.click(within(dialog).getByRole("button", { name: "Back to the invitation" }));
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
            expect(api.post).toHaveBeenCalledTimes(1);
        });

        it("asks to send right away without conflicts", async () => {
            answerPosts([]);
            const user = userEvent.setup();
            renderView();
            await chooseHeadAndSend(user);

            const dialog = await screen.findByRole("dialog", { name: "Send the invitation?" });
            await user.click(within(dialog).getByRole("button", { name: "Send invitation" }));
            await waitFor(() =>
                expect(api.post).toHaveBeenLastCalledWith(
                    "/api/competition/3/invitation/send/",
                    expect.not.objectContaining({ acknowledge_conflicts: true }),
                ),
            );
        });

        it("shows the conflicts the server finds on sending", async () => {
            // E.g. another invitation was sent in the meantime.
            answerPosts([]);
            (api.post as Mock).mockResolvedValueOnce({ data: { conflicts: [] } });
            refuseOnce(api.post as Mock);
            const user = userEvent.setup();
            renderView();
            await chooseHeadAndSend(user);
            let dialog = await screen.findByRole("dialog", { name: "Send the invitation?" });
            await user.click(within(dialog).getByRole("button", { name: "Send invitation" }));

            dialog = await screen.findByRole("dialog", { name: "Overlapping appointments" });
            await user.click(within(dialog).getByRole("button", { name: "Send anyway" }));
            await waitFor(() =>
                expect(api.post).toHaveBeenLastCalledWith(
                    "/api/competition/3/invitation/send/",
                    expect.objectContaining({ acknowledge_conflicts: true }),
                ),
            );
        });

        it("shows other refusals as errors", async () => {
            (api.put as Mock).mockRejectedValueOnce(
                Object.assign(new Error("HTTP 400"), {
                    isAxiosError: true,
                    response: { status: 400, data: { referees: ["Each referee can be selected only once."] } },
                }),
            );
            const user = userEvent.setup();
            renderView();
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.click(screen.getByRole("button", { name: "Save" }));
            expect(await screen.findByText("Each referee can be selected only once.")).toBeInTheDocument();
            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        });
    });

    describe("marking as sent without e-mail", () => {
        async function markAsSent(user: ReturnType<typeof userEvent.setup>) {
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of Jane Roe" }), "Head referee");
            await user.click(screen.getByRole("button", { name: "More send options" }));
            await user.click(screen.getByRole("button", { name: "Mark as sent without e-mail…" }));
            const dialog = await screen.findByRole("dialog", { name: "Mark as sent without e-mail?" });
            await user.click(within(dialog).getByRole("button", { name: "Mark as sent" }));
        }

        function answer(marked: () => Promise<unknown>) {
            (api.post as Mock).mockImplementation(async (url: string) =>
                url.endsWith("/conflicts/") ? { data: { conflicts: [] } } : marked(),
            );
        }

        it("marks the invitation after asking", async () => {
            answer(async () => ({ data: invitation }));
            const user = userEvent.setup();
            renderView();
            await markAsSent(user);
            await waitFor(() =>
                expect(api.post).toHaveBeenLastCalledWith(
                    "/api/competition/3/invitation/mark-sent/",
                    expect.objectContaining({ referees: [{ referee: 8, role: "head_referee" }] }),
                ),
            );
        });

        it("shows why it was refused", async () => {
            answer(async () => {
                throw new Error("Network error");
            });
            const user = userEvent.setup();
            renderView();
            await markAsSent(user);
            expect(await screen.findByText("The invitation could not be marked as sent.")).toBeInTheDocument();
        });
    });

    it("shows who gets no e-mail after sending", async () => {
        (api.post as Mock).mockImplementation(async (url: string) =>
            url.endsWith("/conflicts/")
                ? { data: { conflicts: [] } }
                : { data: { ...invitation, missing_email: ["Jane Roe"] } },
        );
        const user = userEvent.setup();
        renderWithProviders(
            <main>
                <InvitationView pk={3} />
            </main>,
            { path: "/competitions/3/invitation", toasts: true },
        );
        await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
        await user.selectOptions(screen.getByRole("combobox", { name: "Role of Jane Roe" }), "Head referee");
        await user.click(screen.getByRole("button", { name: "Send invitation" }));
        const dialog = await screen.findByRole("dialog", { name: "Send the invitation?" });
        await user.click(within(dialog).getByRole("button", { name: "Send invitation" }));
        expect(await screen.findByText("No e-mail address, so no e-mail for: Jane Roe.")).toBeInTheDocument();
    });

    it("removes a referee added without an application", async () => {
        const user = userEvent.setup();
        renderView();
        await chooseOption(user, "Add a referee who did not apply", "John Doe");
        await user.click(screen.getByRole("button", { name: "Add" }));
        await user.click(screen.getByRole("button", { name: "Remove John Doe" }));
        expect(screen.queryByRole("checkbox", { name: "Invite John Doe" })).not.toBeInTheDocument();
    });

    it("offers as many travel groups as entered", async () => {
        const user = userEvent.setup();
        renderView();
        await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
        await user.type(screen.getByRole("spinbutton", { name: "Travel groups" }), "2");
        const select = screen.getByRole("combobox", { name: "Travel group of Jane Roe" });
        expect(within(select).getAllByRole("option")).toHaveLength(3);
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
                            { value: "head_referee", label: "Hauptkampfrichter:in" },
                            { value: "referee", label: "Kampfrichter:in" },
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
            expect(await screen.findByRole("option", { name: "Kampfrichter:in" })).toBeInTheDocument();
            expect(screen.getByRole("checkbox", { name: /Jane Roe/ })).toBeChecked();
        });
    });
});

describe("the invitation for viewers", () => {
    it("shows the draft and the sent invitation without any form", async () => {
        const text = {
            message: "Welcome",
            modified: "2030-10-03T10:00:00+02:00",
            groups: [{ role: "referee", label: "Referees", referees: ["Jane Roe"] }],
        };
        (getRequest as Mock).mockImplementation(async (url: string) =>
            url === "/api/competition/3/invitation/"
                ? {
                      read_only: true,
                      competition: invitation.competition,
                      draft: { ...text, subject: "Update", sent: null },
                      last_sent: { ...text, subject: "First", sent: "2030-10-02T10:00:00+02:00" },
                  }
                : [],
        );
        const { container } = renderWithProviders(<InvitationView pk={3} />);

        expect(await screen.findByRole("region", { name: "Draft, not sent" })).toHaveTextContent("Update");
        expect(screen.getByRole("region", { name: /^Sent on / })).toHaveTextContent("First");
        expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /send|save/i })).not.toBeInTheDocument();
        await expectNoAxeViolations(container);
    });
});
