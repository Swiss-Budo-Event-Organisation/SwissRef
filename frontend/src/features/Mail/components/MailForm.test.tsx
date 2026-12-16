import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { chooseOption, renderWithProviders } from "../../../test/utils";
import MailForm from "./MailForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const REGIONAL = { id: 1, name: "Regional" };
const NATIONAL = { id: 2, name: "National B" };
const USERS = [
    { id: 1, name: "Anna Arm", license: NATIONAL },
    { id: 2, name: "Ben Bein", license: REGIONAL },
    { id: 3, name: "Cleo Kopf", license: null },
];

function answer(options: object = { can_send: true, groups: [{ id: 7, name: "Region 1", count: 2 }] }) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/mail/options/") return options;
        if (url === "/api/mail/users/") return USERS;
        if (url === "/api/mail/users/?groups=7") return [USERS[0], USERS[1]];
        if (url === "/api/mail/users/?licenses=2") return [USERS[0]];
        if (url === "/api/mail/users/?groups=7&licenses=1") return [USERS[1]];
        if (url === "/api/licenses/") return [REGIONAL, NATIONAL];
        throw new Error(`Unexpected request ${url}`);
    });
}

beforeEach(() => {
    (getRequest as Mock).mockReset();
    (api.post as Mock).mockReset();
    answer();
});

const recipients = () => screen.getByRole("list", { name: /^Recipients/ });
const names = () =>
    within(recipients())
        .getAllByRole("listitem")
        .map((li) => li.textContent?.trim());

describe("MailForm", () => {
    it("does not offer the form to those who may not send", async () => {
        answer({ can_send: false, groups: [] });
        renderWithProviders(<MailForm />, { toasts: true });

        expect(await screen.findByText(/Only staff members, admins and observers/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Send e-mail" })).not.toBeInTheDocument();
    });

    it("adds a group, filters by current license, removes single users", async () => {
        const user = userEvent.setup();
        renderWithProviders(<MailForm />);
        await screen.findByLabelText("User group");

        await user.selectOptions(screen.getByLabelText("User group"), "Region 1 (2)");
        await user.click(screen.getByRole("button", { name: "Add users" }));
        expect(await screen.findByText("2 users added.")).toBeInTheDocument();
        expect(names()).toEqual([expect.stringContaining("Anna Arm"), expect.stringContaining("Ben Bein")]);

        await user.click(screen.getByRole("button", { name: "Remove Anna Arm" }));
        expect(names()).toEqual([expect.stringContaining("Ben Bein")]);

        // Adding again brings back only those not among the recipients.
        await user.click(screen.getByRole("button", { name: "Add users" }));
        expect(await screen.findByText("1 user added.")).toBeInTheDocument();
    });

    it("adds by current license and group together", async () => {
        const user = userEvent.setup();
        renderWithProviders(<MailForm />);
        await screen.findByLabelText("User group");
        expect(screen.getByRole("button", { name: "Add users" })).toBeDisabled();

        await user.selectOptions(screen.getByLabelText("User group"), "Region 1 (2)");
        await user.selectOptions(screen.getByLabelText("Current license"), "Regional");
        await user.click(screen.getByRole("button", { name: "Add users" }));

        expect(await screen.findByText("1 user added.")).toBeInTheDocument();
        expect(names()).toEqual([expect.stringContaining("Ben Bein")]);
    });

    it("sends to users and addresses, then empties the form", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockResolvedValue({ data: { recipients: 2 } });
        renderWithProviders(<MailForm />, { toasts: true });
        await screen.findByLabelText("User group");

        await chooseOption(user, "Add a user as recipient", "Cleo Kopf");
        await user.click(screen.getByRole("button", { name: "Add user" }));
        await user.type(screen.getByLabelText("Add an e-mail address as recipient"), "guest@example.org{Enter}");
        await user.type(screen.getByLabelText(/^Subject/), "Training camp");
        await user.type(screen.getByLabelText(/^Text/), "See you there");
        await user.click(screen.getByRole("button", { name: "Send e-mail" }));

        await waitFor(() =>
            expect(api.post).toHaveBeenCalledWith("/api/mail/", {
                subject: "Training camp",
                body: "See you there",
                users: [3],
                emails: ["guest@example.org"],
            }),
        );
        expect(await screen.findByText("The e-mail goes to 2 recipients.")).toBeInTheDocument();
        expect(screen.getByLabelText(/^Subject/)).toHaveValue("");
        expect(screen.queryByRole("list", { name: /^Recipients/ })).not.toBeInTheDocument();
    });

    it("asks for recipients, subject and text before sending", async () => {
        const user = userEvent.setup();
        renderWithProviders(<MailForm />);
        await screen.findByLabelText("User group");

        await user.click(screen.getByRole("button", { name: "Send e-mail" }));

        expect(screen.getByText("Choose at least one recipient.")).toBeInTheDocument();
        expect(screen.getByText("Enter a subject.")).toBeInTheDocument();
        expect(screen.getByText("Enter a text.")).toBeInTheDocument();
        expect(api.post).not.toHaveBeenCalled();
    });

    it("shows what the server refuses", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockRejectedValue({
            isAxiosError: true,
            response: { status: 400, data: { users: ["Some of the users cannot be written to."] } },
        });
        renderWithProviders(<MailForm />);
        await screen.findByLabelText("User group");
        await user.type(screen.getByLabelText("Add an e-mail address as recipient"), "guest@example.org{Enter}");
        await user.type(screen.getByLabelText(/^Subject/), "S");
        await user.type(screen.getByLabelText(/^Text/), "B");
        await user.click(screen.getByRole("button", { name: "Send e-mail" }));

        expect(await screen.findByText("Some of the users cannot be written to.")).toBeInTheDocument();
        // What was typed stays.
        expect(screen.getByLabelText(/^Subject/)).toHaveValue("S");
    });

    it("has no accessibility violations", async () => {
        const { container } = renderWithProviders(<MailForm />);
        await screen.findByLabelText("User group");
        await expectNoAxeViolations(container);
    });
});
