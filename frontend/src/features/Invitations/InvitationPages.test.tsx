import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../lib/api";
import { expectNoAxeViolations } from "../../test/axe";
import { competition, events, logIn, mockAppRequests, renderApp, responses } from "../../test/app";
import { chooseOption } from "../../test/utils";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

beforeEach(mockAppRequests);

describe("the invitation page", () => {
    const invitation = {
        competition: {
            id: 3,
            event: 1,
            event_name: "Swiss Open",
            location: "Dojo Bern",
            start: "2030-12-01T09:00",
            end: "2030-12-01T17:00",
            info: "Seniors",
            invitor: 7,
            referees: 12,
        },
        roles: [
            { value: "head_referee", label: "Head referee" },
            { value: "observer", label: "Observer" },
            { value: "referee", label: "Referee" },
            { value: "exam_candidate", label: "Exam candidate" },
            { value: "sport_commissioner", label: "Sport commissioner" },
            { value: "candidate", label: "Candidate" },
        ],
        invitation: {
            id: null,
            subject: "Invitation: Swiss Open (01.12.2030)",
            message: "",
            referees: [] as { referee: number; role: string }[],
            copy_users: [],
            copy_emails: [],
            travel_groups: 0,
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
                has_email: false,
                selectable: true,
                account: "active",
            },
            {
                id: 12,
                user: 10,
                name: "Joe Rex",
                status: -2,
                status_display: "Cancelled",
                created: "2030-10-03T10:00:00+02:00",
                has_email: true,
                selectable: false,
                account: "active",
            },
        ],
        // Only John Doe is in an observer group of the competition's categories.
        observers: [7],
    };

    function withInvitation() {
        const previous = { ...responses };
        responses["/api/competition/3/invitation/"] = invitation;
        return () => {
            Object.keys(responses).forEach((key) => delete responses[key]);
            Object.assign(responses, previous);
        };
    }

    it("links the invitor to the invitation", async () => {
        const restore = withInvitation();
        responses["/api/events/1/"] = { ...events[0], competitions: [{ ...competition, can_invite: true }] };
        try {
            logIn();
            renderApp("/events/1");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("link", { name: /^Invitation/ }));
            expect(await screen.findByRole("heading", { name: "Invitation" })).toBeInTheDocument();
            expect(window.location.pathname).toBe("/competitions/3/invitation");
        } finally {
            restore();
        }
    });

    it("hides the invitation from others", async () => {
        logIn();
        renderApp("/events/1");
        expect(await screen.findByRole("heading", { name: "Swiss Open" })).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: /^Invitation/ })).not.toBeInTheDocument();
    });

    it("selects applicants, adds a referee and saves", async () => {
        const restore = withInvitation();
        (api.put as Mock).mockResolvedValue({ data: invitation });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();

            expect(await screen.findByText("no e-mail address")).toBeInTheDocument();
            // Cancelled applications can't be invited.
            expect(screen.getByRole("checkbox", { name: "Invite Joe Rex" })).toBeDisabled();
            expect(screen.queryByText(/As a member of the commission/)).not.toBeInTheDocument();
            await user.click(screen.getByRole("checkbox", { name: "Invite Jane Roe" }));
            await chooseOption(user, "Add a referee who did not apply", "John Doe");
            await user.click(screen.getByRole("button", { name: "Add" }));
            expect(screen.getByRole("checkbox", { name: "Invite John Doe" })).toBeChecked();
            // Selected referees are referees until given another role.
            expect(screen.getByRole("combobox", { name: "Role of Jane Roe" })).toHaveValue("referee");
            expect(screen.queryByRole("combobox", { name: "Role of Joe Rex" })).not.toBeInTheDocument();
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of John Doe" }), "Head referee");

            const preview = within(screen.getByLabelText("E-mail preview"));
            expect(preview.getByRole("list", { name: "Head referee" })).toHaveTextContent("John Doe");
            expect(preview.getByRole("list", { name: "Referees" })).toHaveTextContent("Jane Roe");

            // Only one head referee: the previous one becomes a referee.
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of Jane Roe" }), "Head referee");
            expect(screen.getByRole("combobox", { name: "Role of John Doe" })).toHaveValue("referee");
            // Only members of an observer group can be observers.
            const roleOptions = (name: string) =>
                within(screen.getByRole("combobox", { name }))
                    .getAllByRole("option")
                    .map((o) => o.textContent);
            expect(roleOptions("Role of John Doe")).toContain("Observer");
            expect(roleOptions("Role of Jane Roe")).not.toContain("Observer");
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of John Doe" }), "Observer");
            expect(
                preview.getAllByRole("list").map((list) => [list.getAttribute("aria-labelledby"), list.textContent]),
            ).toEqual([
                ["preview-head_referee", "Jane Roe"],
                ["preview-observer", "John Doe"],
            ]);
            await expectNoAxeViolations();

            expect(screen.getByLabelText("Message")).toHaveAccessibleDescription(/start your message without one/);
            await user.type(screen.getByLabelText("Message"), "See you there.");
            await user.click(screen.getByRole("button", { name: "Save" }));
            await waitFor(() => expect(api.put).toHaveBeenCalledTimes(1));
            expect(api.put).toHaveBeenCalledWith("/api/competition/3/invitation/", {
                referees: [
                    { referee: 8, role: "head_referee" },
                    { referee: 7, role: "observer" },
                ],
                subject: "Invitation: Swiss Open (01.12.2030)",
                message: "See you there.",
                copy_users: [],
                copy_emails: [],
                travel_groups: 0,
            });
            expect(await screen.findByText("The invitation was saved.")).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("shows the licenses, sorts and filters the referees", async () => {
        const restore = withInvitation();
        const previous = responses["/api/competition/3/invitation/"];
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            competition: { ...invitation.competition, desired_level: "National B", minimum_level: "Regional" },
            licenses: { 8: { name: "Regional", level: 2 }, 10: { name: "National B", level: 1 } },
        };
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            expect(await screen.findByText(/Requested license: National B, minimum: Regional/)).toBeInTheDocument();
            const names = () =>
                screen
                    .getAllByRole("row")
                    .slice(1)
                    .map((r) => within(r).getAllByRole("cell")[1].querySelector("label")?.textContent);

            expect(names()).toEqual(["Jane Roe", "Joe Rex"]);
            // The highest license first.
            await user.click(screen.getByRole("button", { name: "License" }));
            expect(names()).toEqual(["Joe Rex", "Jane Roe"]);
            await user.click(screen.getByRole("button", { name: "Referee" }));
            await user.click(screen.getByRole("button", { name: "Referee" }));
            expect(names()).toEqual(["Joe Rex", "Jane Roe"]);
            await user.click(screen.getByRole("button", { name: "Referee" }));
            expect(names()).toEqual(["Jane Roe", "Joe Rex"]);

            // The filter finds referees by name or license, also those added without an application.
            await user.type(screen.getByRole("searchbox", { name: "Filter by name or license" }), "regional");
            expect(names()).toEqual(["Jane Roe"]);
            await user.clear(screen.getByRole("searchbox"));
            await user.type(screen.getByRole("searchbox"), "nobody");
            expect(screen.getByText("No referee matches the filter.")).toBeInTheDocument();
        } finally {
            responses["/api/competition/3/invitation/"] = previous;
            restore();
        }
    });

    it("sends the invitation after confirming", async () => {
        const restore = withInvitation();
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            invitation: { ...invitation.invitation, referees: [{ referee: 8, role: "head_referee" }] },
        };
        const sent = {
            ...invitation,
            last_sent: { ...invitation.invitation, sent: "2030-11-01T10:00:00+01:00" },
            missing_email: ["Jane Roe"],
        };
        (api.post as Mock).mockResolvedValue({ data: sent });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("button", { name: "Send invitation" }));

            const dialog = await screen.findByRole("dialog", { name: "Send the invitation?" });
            expect(dialog).toHaveTextContent("The e-mail goes to 1 referee.");
            // Only the check for overlapping appointments so far.
            expect(api.post).toHaveBeenCalledTimes(1);
            expect(api.post).toHaveBeenCalledWith("/api/competition/3/invitation/conflicts/", expect.anything());
            await user.click(within(dialog).getByRole("button", { name: "Send invitation" }));
            await waitFor(() =>
                expect(api.post).toHaveBeenCalledWith(
                    "/api/competition/3/invitation/send/",
                    expect.objectContaining({ referees: [{ referee: 8, role: "head_referee" }] }),
                ),
            );
            expect(await screen.findByText("The invitation was sent.")).toBeInTheDocument();
            expect(await screen.findByText(/no e-mail for: Jane Roe/)).toBeInTheDocument();
            expect(await screen.findByRole("button", { name: "Send update" })).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    const email = {
        subject: "Invitation: Swiss Open (01.12.2030)",
        body: "Dear referees\n\nSee you there.",
        recipients: ["john@example.ch", "office@example.ch"],
        missing_email: ["Jane Roe"],
    };

    it("keeps sending primary and offers more send options", async () => {
        const restore = withInvitation();
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            expect(await screen.findByRole("button", { name: "Send invitation" })).toHaveClass("btn-primary");
            const more = screen.getByRole("button", { name: "More send options" });
            expect(more).toHaveClass("btn-outline-secondary");
            await user.click(more);
            expect(screen.getByRole("button", { name: /Copy e-mail/ })).toBeEnabled();
            // Like sending, marking as sent needs a referee and the head referee.
            const markSent = screen.getByRole("button", { name: /Mark as sent without e-mail/ });
            expect(markSent).toHaveAttribute("aria-disabled", "true");
            await user.click(markSent);
            expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("shows the e-mail of the current form to copy it", async () => {
        const restore = withInvitation();
        (api.post as Mock).mockResolvedValue({ data: email });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            const writeText = vi.spyOn(navigator.clipboard, "writeText");
            // No head referee is needed to see the e-mail.
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            await user.type(screen.getByLabelText("Message"), "See you there.");
            await user.click(screen.getByRole("button", { name: "More send options" }));
            await user.click(screen.getByRole("button", { name: /Copy e-mail/ }));

            const dialog = within(await screen.findByRole("dialog", { name: "E-mail to send yourself" }));
            expect(await dialog.findByRole("textbox", { name: "Subject" })).toHaveValue(email.subject);
            expect(api.post).toHaveBeenCalledWith("/api/competition/3/invitation/email/", {
                referees: [{ referee: 8, role: "referee" }],
                subject: "Invitation: Swiss Open (01.12.2030)",
                message: "See you there.",
                copy_users: [],
                copy_emails: [],
                travel_groups: 0,
            });
            expect(dialog.getByRole("textbox", { name: "Recipients" })).toHaveValue(
                "john@example.ch, office@example.ch",
            );
            expect(dialog.getByRole("textbox", { name: "Text" })).toHaveValue(email.body);
            expect(dialog.getByText(/No e-mail address for: Jane Roe/)).toBeInTheDocument();
            await expectNoAxeViolations();

            await user.click(dialog.getByRole("button", { name: "Copy recipients" }));
            expect(writeText).toHaveBeenCalledWith("john@example.ch, office@example.ch");
            expect(dialog.getByRole("button", { name: "Copied recipients" })).toBeInTheDocument();
            await user.click(dialog.getByRole("button", { name: "Copy text" }));
            expect(writeText).toHaveBeenLastCalledWith(email.body);
            // Nothing was saved or sent.
            expect(api.put).not.toHaveBeenCalled();
            expect(api.post).toHaveBeenCalledTimes(1);
        } finally {
            restore();
        }
    });

    it("shows why the e-mail could not be made", async () => {
        const restore = withInvitation();
        (api.post as Mock).mockRejectedValue(
            Object.assign(new Error("Bad request"), {
                isAxiosError: true,
                response: { status: 400, data: { subject: ["This field may not be blank."] } },
            }),
        );
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("button", { name: "More send options" }));
            await user.click(screen.getByRole("button", { name: /Copy e-mail/ }));
            const dialog = within(await screen.findByRole("dialog", { name: "E-mail to send yourself" }));
            expect(await dialog.findByText("This field may not be blank.")).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("marks the invitation as sent without e-mail after confirming", async () => {
        const restore = withInvitation();
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            invitation: { ...invitation.invitation, referees: [{ referee: 8, role: "head_referee" }] },
        };
        const marked = {
            ...invitation,
            last_sent: { ...invitation.invitation, sent: "2030-11-01T10:00:00+01:00", emailed: false },
            email,
        };
        (api.post as Mock).mockResolvedValue({ data: marked });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("button", { name: "More send options" }));
            await user.click(screen.getByRole("button", { name: /Mark as sent without e-mail/ }));

            const confirmation = await screen.findByRole("dialog", { name: "Mark as sent without e-mail?" });
            expect(confirmation).toHaveTextContent("Nobody gets an e-mail.");
            // Only the check for overlapping appointments so far.
            expect(api.post).toHaveBeenCalledTimes(1);
            await user.click(within(confirmation).getByRole("button", { name: "Mark as sent" }));
            await waitFor(() =>
                expect(api.post).toHaveBeenCalledWith(
                    "/api/competition/3/invitation/mark-sent/",
                    expect.objectContaining({ referees: [{ referee: 8, role: "head_referee" }] }),
                ),
            );
            expect(await screen.findByText("The invitation was marked as sent without e-mail.")).toBeInTheDocument();

            // The e-mail of the response is shown without another request.
            const dialog = within(await screen.findByRole("dialog", { name: "E-mail to send yourself" }));
            expect(dialog.getByRole("textbox", { name: "Text" })).toHaveValue(email.body);
            // The check for overlapping appointments and marking it as sent.
            expect(api.post).toHaveBeenCalledTimes(2);
            // The footer button; the header has one too.
            await user.click(dialog.getAllByRole("button", { name: "Close" })[1]);
            await waitFor(() =>
                expect(screen.queryByRole("dialog", { name: "E-mail to send yourself" })).not.toBeInTheDocument(),
            );
            expect(screen.getByText(/The invitation was marked as sent on .* without e-mail\./)).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("tells when the invitation was marked as sent without e-mail", async () => {
        const restore = withInvitation();
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            last_sent: { ...invitation.invitation, sent: "2030-11-01T10:00:00+01:00", emailed: false },
        };
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            expect(
                await screen.findByText(/The invitation was marked as sent on .* without e-mail\./),
            ).toBeInTheDocument();
            expect(screen.queryByText(/The invitation was sent on/)).not.toBeInTheDocument();
            expect(screen.getByRole("button", { name: "Send update" })).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("adds users and e-mail addresses as further recipients", async () => {
        const restore = withInvitation();
        (api.put as Mock).mockResolvedValue({ data: invitation });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();

            await chooseOption(user, "Add a user as recipient", "Jane Roe");
            await user.click(screen.getByRole("button", { name: "Add user" }));
            const address = screen.getByLabelText("Add an e-mail address as recipient");
            await user.type(address, "not-an-address{Enter}");
            expect(screen.getByText("Enter a valid e-mail address.")).toBeInTheDocument();
            await user.clear(address);
            await user.type(address, "office@example.ch{Enter}");
            await user.type(address, "OFFICE@example.ch");
            await user.click(screen.getByRole("button", { name: "Add address" }));
            expect(screen.getByText("This address was already added.")).toBeInTheDocument();

            const list = within(screen.getByRole("list", { name: "Further recipients" }));
            expect(list.getAllByRole("listitem").map((li) => li.textContent?.trim())).toEqual([
                "Jane Roe",
                "office@example.ch",
            ]);
            // Enter added the address without saving the invitation.
            expect(api.put).not.toHaveBeenCalled();

            await user.click(list.getByRole("button", { name: "Remove Jane Roe" }));
            await user.click(screen.getByRole("button", { name: "Save" }));
            await waitFor(() =>
                expect(api.put).toHaveBeenCalledWith(
                    "/api/competition/3/invitation/",
                    expect.objectContaining({ copy_users: [], copy_emails: ["office@example.ch"] }),
                ),
            );
        } finally {
            restore();
        }
    });

    it("lets staff invite cancelled applications", async () => {
        const restore = withInvitation();
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            applications: invitation.applications.map((a) => ({ ...a, selectable: true })),
        };
        (api.put as Mock).mockResolvedValue({ data: invitation });
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            const cancelled = await screen.findByRole("checkbox", { name: "Invite Joe Rex" });
            expect(cancelled).toBeEnabled();
            expect(
                screen.getByText(/As a member of the commission you may also invite cancelled applications/),
            ).toBeInTheDocument();
            await user.click(cancelled);
            await user.click(screen.getByRole("button", { name: "Save" }));
            await waitFor(() =>
                expect(api.put).toHaveBeenCalledWith(
                    "/api/competition/3/invitation/",
                    expect.objectContaining({ referees: [{ referee: 10, role: "referee" }] }),
                ),
            );
        } finally {
            restore();
        }
    });

    it("offers inactive and deleted referees only to take them out", async () => {
        const restore = withInvitation();
        const [jane, joe] = invitation.applications;
        responses["/api/competition/3/invitation/"] = {
            ...invitation,
            invitation: { ...invitation.invitation, referees: [{ referee: 10, role: "head_referee" }] },
            applications: [
                { ...jane, account: "inactive" },
                { ...joe, status: 1, status_display: "Selected", selectable: true, account: "deleted" },
            ],
        };
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const inactive = await screen.findByRole("checkbox", { name: "Invite Jane Roe" });
            expect(inactive).toBeDisabled();
            expect(screen.getByText("inactive")).toBeInTheDocument();
            // Already invited: still there, and may be taken out.
            expect(screen.getByRole("checkbox", { name: "Invite Joe Rex" })).toBeEnabled();
            expect(screen.getByText("deleted")).toBeInTheDocument();
        } finally {
            restore();
        }
    });

    it("needs a head referee before sending", async () => {
        const restore = withInvitation();
        try {
            logIn();
            renderApp("/competitions/3/invitation");
            const user = userEvent.setup();
            await user.click(await screen.findByRole("checkbox", { name: "Invite Jane Roe" }));
            expect(screen.getByRole("button", { name: "Send invitation" })).toBeDisabled();
            expect(screen.getByText(/To send, choose the head referee/)).toBeInTheDocument();
            await user.selectOptions(screen.getByRole("combobox", { name: "Role of Jane Roe" }), "Head referee");
            expect(screen.getByRole("button", { name: "Send invitation" })).toBeEnabled();
        } finally {
            restore();
        }
    });

    it("refuses the invitation to others", async () => {
        const getOther = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string, signal: AbortSignal) => {
            if (url === "/api/competition/3/invitation/") {
                throw Object.assign(new Error("Forbidden"), { isAxiosError: true, response: { status: 403 } });
            }
            return getOther(url, signal);
        });
        logIn();
        renderApp("/competitions/3/invitation");
        expect(
            await screen.findByText("Only the invitor of this competition may invite referees."),
        ).toBeInTheDocument();
    });
});
