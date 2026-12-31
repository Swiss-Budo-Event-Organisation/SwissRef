import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { profile } from "../test/fixtures";
import { describeFactors, SecurityType } from "../utils/Users";
import UserList from "./UserList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const MANAGED = {
    id: 2,
    username: "beat",
    first_name: "Beat",
    last_name: "Keller",
    email: "beat@example.com",
    phone: "031 000 00 00",
    mobile: "",
    dob: null,
    language: "" as "" | "en" | "de" | "fr",
    security: null as SecurityType | null,
    groups: null as number[] | null,
};

const GROUPS = [
    { id: 1, name: "Examiners" },
    { id: 2, name: "Organisers" },
];

let managed: typeof MANAGED;
let profiles: ReturnType<typeof profile>[];

function apiError(status: number, data: unknown) {
    return Object.assign(new Error("Request failed"), { isAxiosError: true, response: { status, data } });
}

beforeEach(() => {
    vi.clearAllMocks();
    managed = MANAGED;
    profiles = [
        profile(1, "Anna Muster", { can_change: true }),
        profile(2, "Beat Keller", { can_change: true, can_delete: true }),
    ];
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/profiles/") return profiles;
        if (url === "/api/users/2/manage/") return managed;
        if (url === "/api/accounts/groups/") return GROUPS;
        throw new Error(`Unexpected request ${url}`);
    });
});

function renderList() {
    return renderWithProviders(
        <main>
            <UserList />
        </main>,
        { route: "*" },
    );
}

describe("Managing users from the list", () => {
    it("shows no actions to those who may not manage users", async () => {
        profiles = [profile(1, "Anna Muster"), profile(2, "Beat Keller")];
        renderList();
        await screen.findByRole("rowheader", { name: /Anna Muster/ });
        expect(screen.queryByRole("button", { name: /Edit/ })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
        expect(screen.queryByRole("columnheader", { name: "Actions" })).not.toBeInTheDocument();
    });

    it("shows only the actions the user may take", async () => {
        renderList();
        await screen.findByRole("rowheader", { name: /Anna Muster/ });
        expect(screen.getByRole("button", { name: "Edit Anna Muster" })).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Delete Anna Muster" })).not.toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Delete Beat Keller" })).toBeInTheDocument();
    });

    it("folds the actions into one menu on smaller screens", async () => {
        const user = userEvent.setup();
        renderList();
        const anna = within((await screen.findByRole("rowheader", { name: /Anna Muster/ })).closest("tr")!);
        // The buttons are for large screens, the menu for smaller ones.
        expect(anna.getByRole("button", { name: "Edit Anna Muster" }).parentElement).toHaveClass("d-none", "d-lg-flex");
        const toggle = anna.getByRole("button", { name: "Actions for Anna Muster" });
        expect(toggle.closest(".dropdown")).toHaveClass("d-lg-none");

        await user.click(toggle);
        // Only what the user may do is in the menu.
        expect(anna.getByRole("button", { name: "Edit" })).toBeInTheDocument();
        expect(anna.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
        await expectNoAxeViolations(document.body);

        await user.click(anna.getByRole("button", { name: "Edit" }));
        expect(await screen.findByRole("dialog", { name: "Edit Anna Muster" })).toBeInTheDocument();
    });

    it("deletes a user from the menu", async () => {
        const user = userEvent.setup();
        renderList();
        const beat = within((await screen.findByRole("rowheader", { name: /Beat Keller/ })).closest("tr")!);
        await user.click(beat.getByRole("button", { name: "Actions for Beat Keller" }));
        await user.click(beat.getByRole("button", { name: "Delete" }));
        expect(await screen.findByRole("dialog", { name: "Delete Beat Keller?" })).toBeInTheDocument();
    });

    it("edits a user in a modal", async () => {
        (api.patch as Mock).mockResolvedValue({ data: MANAGED });
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));

        const dialog = within(await screen.findByRole("dialog", { name: "Edit Beat Keller" }));
        // Unshared details are there to edit.
        expect(await dialog.findByLabelText("Phone number")).toHaveValue("031 000 00 00");
        await expectNoAxeViolations(document.body);
        await user.clear(dialog.getByLabelText("First name"));
        await user.type(dialog.getByLabelText("First name"), "Beatrice");
        await user.type(dialog.getByLabelText("Mobile phone number"), "079 111 11 11");
        // Without a language, the user gets English e-mails.
        const language = dialog.getByLabelText("Language");
        expect(language).toHaveDisplayValue("Not set (English)");
        await user.selectOptions(language, "Français");
        expect(dialog.queryByRole("option", { name: "Not set (English)" })).not.toBeInTheDocument();
        await user.click(dialog.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.patch).toHaveBeenCalledWith("/api/users/2/manage/", {
            username: "beat",
            first_name: "Beatrice",
            last_name: "Keller",
            email: "beat@example.com",
            phone: "031 000 00 00",
            mobile: "079 111 11 11",
            dob: null,
            language: "fr",
        });
    });

    it("asks before closing the tab with changes", async () => {
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Edit Beat Keller" }));
        const leaving = () => {
            const event = new Event("beforeunload", { cancelable: true });
            window.dispatchEvent(event);
            return event.defaultPrevented;
        };
        await dialog.findByLabelText("First name");
        expect(leaving()).toBe(false);
        await user.type(dialog.getByLabelText("First name"), "x");
        expect(leaving()).toBe(true);
    });

    it("marks the required fields", async () => {
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Edit Beat Keller" }));
        expect(await dialog.findByLabelText(/^Username/)).toHaveAttribute("aria-required", "true");
        expect(dialog.getByLabelText(/^E-mail address/)).toHaveAttribute("aria-required", "true");
        expect(dialog.getByLabelText("First name")).not.toHaveAttribute("aria-required");
    });

    it("requires the e-mail address", async () => {
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog"));
        await user.clear(await dialog.findByLabelText(/E-mail address/));
        await user.click(dialog.getByRole("button", { name: "Save" }));

        expect(await dialog.findByText("This field is required.")).toBeInTheDocument();
        expect(dialog.getByLabelText(/E-mail address/)).toHaveAttribute("aria-invalid", "true");
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("shows the errors of a refused edit at their fields", async () => {
        (api.patch as Mock).mockRejectedValue(apiError(400, { email: ["This e-mail address is already in use."] }));
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog"));
        await dialog.findByLabelText(/E-mail address/);
        await user.click(dialog.getByRole("button", { name: "Save" }));

        expect(await dialog.findByText("This e-mail address is already in use.")).toBeInTheDocument();
        expect(dialog.getByLabelText(/E-mail address/)).toHaveAttribute("aria-invalid", "true");
        expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("deletes a user after asking", async () => {
        (api.delete as Mock).mockResolvedValue({ status: 204 });
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Delete Beat Keller" }));

        const dialog = within(await screen.findByRole("dialog", { name: "Delete Beat Keller?" }));
        expect(dialog.getByText(/removed after a year/)).toBeInTheDocument();
        // #104: the grades and exams go with the account.
        expect(dialog.getByText(/Their grades and exams are deleted then too/)).toBeInTheDocument();
        await expectNoAxeViolations(document.body);
        // The button works only once the name is typed.
        const button = dialog.getByRole("button", { name: "Delete" });
        expect(button).toBeDisabled();
        await user.type(dialog.getByLabelText("Type Beat Keller to confirm"), "Beat");
        expect(button).toBeDisabled();
        await user.type(dialog.getByLabelText("Type Beat Keller to confirm"), " Keller");
        await user.click(dialog.getByLabelText("Tell the user by e-mail"));
        await user.click(button);

        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.delete).toHaveBeenCalledWith("/api/users/2/manage/", {
            data: { confirm: "Beat Keller", notify: false },
        });
    });

    it("marks inactive users and reactivates them", async () => {
        profiles = [profile(2, "Beat Keller", { is_active: false, can_set_active: true })];
        (api.post as Mock).mockResolvedValue({ data: { id: 2, is_active: true } });
        const user = userEvent.setup();
        renderList();
        const row = within((await screen.findByText("Beat Keller")).closest("tr") as HTMLElement);
        expect(row.getByText("Inactive")).toBeInTheDocument();
        await user.click(row.getByRole("button", { name: "Reactivate Beat Keller" }));
        await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/users/2/active/", { active: true }));
    });

    it("deactivates a user after asking", async () => {
        profiles = [profile(2, "Beat Keller", { can_set_active: true })];
        (api.post as Mock).mockResolvedValue({ data: { id: 2, is_active: false } });
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Deactivate Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Deactivate Beat Keller?" }));
        expect(api.post).not.toHaveBeenCalled();
        await user.click(dialog.getByRole("button", { name: "Deactivate" }));
        await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/users/2/active/", { active: false }));
    });

    it("explains why a user could not be deleted", async () => {
        (api.delete as Mock).mockRejectedValue(
            apiError(409, { detail: "Beat Keller cannot be deleted while inviting these competitions: Swiss Open." }),
        );
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Delete Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog"));
        await user.type(dialog.getByLabelText("Type Beat Keller to confirm"), "Beat Keller");
        await user.click(dialog.getByRole("button", { name: "Delete" }));

        expect(await dialog.findByRole("alert")).toHaveTextContent("inviting these competitions: Swiss Open");
        expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
});

describe("Assigning groups", () => {
    async function openEdit() {
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Edit Beat Keller" }));
        await dialog.findByLabelText("First name");
        return { user, dialog };
    }

    it("is only shown to staff members, and the groups are not sent otherwise", async () => {
        (api.patch as Mock).mockResolvedValue({ data: MANAGED });
        const { user, dialog } = await openEdit();
        expect(dialog.queryByRole("button", { name: "Groups" })).not.toBeInTheDocument();
        await user.click(dialog.getByRole("button", { name: "Save" }));
        await waitFor(() => expect(api.patch).toHaveBeenCalled());
        expect((api.patch as Mock).mock.calls[0][1]).not.toHaveProperty("groups");
    });

    it("sets the groups of the user", async () => {
        managed = { ...MANAGED, groups: [2] };
        (api.patch as Mock).mockResolvedValue({ data: managed });
        const { user, dialog } = await openEdit();
        const groups = await dialog.findByRole("button", { name: "Groups" });
        expect(groups).toHaveTextContent("Organisers");
        expect(groups).toHaveAccessibleDescription(/permissions of their groups/);
        await expectNoAxeViolations(document.body);

        await user.click(groups);
        await user.click(screen.getByRole("option", { name: "Examiners" }));
        await user.click(screen.getByRole("option", { name: "Organisers" }));
        expect(groups).toHaveTextContent("Examiners");
        await user.click(dialog.getByRole("button", { name: "Save" }));

        await waitFor(() => expect(api.patch).toHaveBeenCalled());
        expect((api.patch as Mock).mock.calls[0][1]).toMatchObject({ groups: [1] });
    });

    it("shows a refused assignment at the field", async () => {
        managed = { ...MANAGED, groups: [] };
        (api.patch as Mock).mockRejectedValue(apiError(400, { groups: ['Invalid pk "9" - object does not exist.'] }));
        const { user, dialog } = await openEdit();
        await dialog.findByRole("button", { name: "Groups" });
        await user.click(dialog.getByRole("button", { name: "Save" }));
        expect(await dialog.findByText('Invalid pk "9" - object does not exist.')).toBeInTheDocument();
        expect(dialog.getByRole("button", { name: "Groups" })).toHaveAttribute("aria-invalid", "true");
    });
});

describe("Resetting the login security", () => {
    async function openEdit() {
        const user = userEvent.setup();
        renderList();
        await user.click(await screen.findByRole("button", { name: "Edit Beat Keller" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Edit Beat Keller" }));
        await dialog.findByLabelText("First name");
        return { user, dialog };
    }

    it("is only shown to staff members", async () => {
        const { dialog } = await openEdit();
        expect(dialog.queryByRole("region", { name: "Security" })).not.toBeInTheDocument();
        expect(dialog.queryByRole("button", { name: /second factors/ })).not.toBeInTheDocument();
        expect(dialog.queryByRole("button", { name: /password link/ })).not.toBeInTheDocument();
    });

    it("removes the second factors after asking", async () => {
        managed = { ...MANAGED, security: { totp: true, recovery_codes: true, passkeys: 2 } };
        (api.post as Mock).mockResolvedValue({ data: { detail: "The second factors were removed.", removed: 4 } });
        const { user, dialog } = await openEdit();
        const section = within(dialog.getByRole("region", { name: "Security" }));
        expect(section.getByRole("heading", { level: 3, name: "Security" })).toBeInTheDocument();
        expect(
            section.getByText("Beat Keller has set up an authenticator app, recovery codes and 2 passkeys."),
        ).toBeInTheDocument();
        await expectNoAxeViolations(document.body);

        await user.click(section.getByRole("button", { name: "Remove second factors" }));
        expect(section.getByText(/log in with their password alone/)).toBeInTheDocument();
        expect(api.post).not.toHaveBeenCalled();
        await expectNoAxeViolations(document.body);
        managed = { ...MANAGED, security: { totp: false, recovery_codes: false, passkeys: 0 } };
        await user.click(section.getByRole("button", { name: "Remove" }));

        expect(api.post).toHaveBeenCalledWith("/api/users/2/security/remove-factors/");
        expect(await section.findByText("Beat Keller has not set up a second factor.")).toBeInTheDocument();
        expect(section.getByRole("button", { name: "Remove second factors" })).toBeDisabled();
        // The edit stays open.
        expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("sends a link to set a new password", async () => {
        managed = { ...MANAGED, security: { totp: false, recovery_codes: false, passkeys: 0 } };
        (api.post as Mock).mockResolvedValue({ data: { detail: "A link was sent." } });
        const { user, dialog } = await openEdit();
        const button = dialog.getByRole("button", { name: "Send password link" });
        expect(button).toHaveAccessibleDescription(/Links sent before stop working/);
        await user.click(button);
        // It asks first, naming the address.
        expect(api.post).not.toHaveBeenCalled();
        expect(dialog.getByText(/Send a link to set a new password to beat@example.com\?/)).toBeInTheDocument();
        await user.click(dialog.getByRole("button", { name: "Send" }));
        expect(api.post).toHaveBeenCalledWith("/api/users/2/security/password-link/");
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("shows why a link could not be sent", async () => {
        managed = { ...MANAGED, security: { totp: false, recovery_codes: false, passkeys: 0 } };
        (api.post as Mock).mockRejectedValue(
            apiError(403, { detail: "Only System Administrators may reset the login security of other users." }),
        );
        const { user, dialog } = await openEdit();
        await user.click(dialog.getByRole("button", { name: "Send password link" }));
        await user.click(dialog.getByRole("button", { name: "Send" }));
        expect(await dialog.findByRole("alert")).toHaveTextContent(/Only System Administrators/);
    });

    it("cannot send a link without an e-mail address", async () => {
        managed = { ...MANAGED, email: "", security: { totp: false, recovery_codes: false, passkeys: 0 } };
        const { dialog } = await openEdit();
        expect(dialog.getByRole("button", { name: "Send password link" })).toBeDisabled();
        expect(dialog.getByText("Beat Keller has no e-mail address.")).toBeInTheDocument();
    });
});

describe("describeFactors", () => {
    it("lists the second factors in words", () => {
        const none = { totp: false, recovery_codes: false, passkeys: 0 };
        expect(describeFactors(none)).toBe("");
        expect(describeFactors({ ...none, passkeys: 1 })).toBe("1 passkey");
        expect(describeFactors({ ...none, totp: true, passkeys: 3 })).toBe("an authenticator app and 3 passkeys");
    });
});
