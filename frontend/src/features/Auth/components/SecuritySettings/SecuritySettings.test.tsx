import { screen, waitFor, within } from "@testing-library/react";
import { ReactNode } from "react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import {
    activateTOTP,
    changePassword,
    deleteWebAuthn,
    endOtherSessions,
    endSessions,
    getAuthenticators,
    getRecoveryCodes,
    getSessions,
    getTOTP,
    reauthenticate,
    renameWebAuthn,
} from "../../../../lib/allauth";
import { ToastContainer } from "react-toastify";
import { renderWithProviders } from "../../../../test/utils";
import SecuritySettings from "./SecuritySettings";

vi.mock("../../../../lib/allauth", async (importOriginal) => {
    const actual = await importOriginal<typeof import("../../../../lib/allauth")>();
    const mocked = Object.fromEntries(
        Object.entries(actual).map(([name, value]) =>
            // Keep the helpers that read responses, mock every call.
            [
                name,
                ["pendingFlow", "needsReauthentication", "isLoggedIn", "errorMessage"].includes(name) ? value : vi.fn(),
            ],
        ),
    );
    return mocked;
});

const key = {
    id: 3,
    type: "webauthn",
    name: "Laptop",
    is_passwordless: true,
    created_at: 1735689600,
    last_used_at: null,
};
const recovery = {
    type: "recovery_codes",
    created_at: 1735689600,
    last_used_at: null,
    total_code_count: 10,
    unused_code_count: 9,
};
const sessions = [
    {
        id: 1,
        ip: "192.0.2.1",
        user_agent: "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
        created_at: 1735689600,
        last_seen_at: 1735776000,
        is_current: false,
    },
    {
        id: 2,
        ip: "192.0.2.2",
        user_agent: "Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        created_at: 1735689000,
        last_seen_at: 1735776000,
        is_current: true,
    },
    { id: 3, ip: "0.0.0.0", user_agent: "", created_at: 1735600000, last_seen_at: 1735600000, is_current: false },
];
const reauthRequired = {
    status: 401,
    data: { flows: [{ id: "reauthenticate" }, { id: "mfa_reauthenticate", types: ["webauthn"] }] },
    meta: { is_authenticated: true },
};

/** The settings load the authenticators with react-query. */
function renderSettings(page: ReactNode) {
    return renderWithProviders(page);
}

beforeEach(() => {
    (getAuthenticators as Mock).mockResolvedValue({ status: 200, data: [key, recovery] });
    (getSessions as Mock).mockResolvedValue({ status: 200, data: sessions });
});

describe("SecuritySettings", () => {
    it("lists the keys and warns about a single factor", async () => {
        renderSettings(<SecuritySettings />);
        expect(await screen.findByText("Laptop")).toBeInTheDocument();
        expect(screen.getByText("Passkey")).toHaveClass("text-dark");
        expect(screen.getByText(/You have one second factor/)).toBeInTheDocument();
        expect(screen.getByText(/9 of 10 are unused/)).toBeInTheDocument();
    });

    it("starts with every card open, and each can be collapsed", async () => {
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);
        await screen.findByText("Laptop");
        const toggles = [
            "Password",
            "Passkeys and security keys",
            "Authenticator app",
            "Recovery codes",
            "Logged-in devices",
        ];
        for (const name of toggles) {
            expect(screen.getByRole("button", { name })).toHaveAttribute("aria-expanded", "true");
        }
        const password = screen.getByRole("button", { name: "Password" });
        await user.click(password);
        expect(password).toHaveAttribute("aria-expanded", "false");
        expect(screen.getByRole("button", { name: "Recovery codes" })).toHaveAttribute("aria-expanded", "true");
    });

    it("offers to try again when the settings could not be loaded", async () => {
        (getAuthenticators as Mock).mockRejectedValueOnce(new Error("Network error"));
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);
        expect(await screen.findByText("The security settings could not be loaded.")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText("Laptop")).toBeInTheDocument();
    });

    it("has one main button, and marks the actions that invalidate something", async () => {
        renderSettings(<SecuritySettings />);
        await screen.findByText("Laptop");
        const primary = screen.getAllByRole("button").filter((button) => button.classList.contains("btn-primary"));
        expect(primary.map((button) => button.textContent)).toEqual(["Change password"]);
        expect(screen.getByRole("button", { name: "Rename Laptop" })).toHaveClass("btn-outline-primary");
        expect(screen.getByRole("button", { name: "Create new codes" })).toHaveClass("btn-outline-danger");
        expect(screen.getByRole("button", { name: "Log out other devices" })).toHaveClass("btn-outline-danger");
    });

    it("sets up the authenticator app after confirming the password", async () => {
        (getTOTP as Mock).mockResolvedValue({
            status: 404,
            meta: {
                secret: "JBSWY3DPEHPK3PXP",
                totp_url: "otpauth://totp/Referee%20System:john?secret=JBSWY3DPEHPK3PXP",
            },
        });
        (activateTOTP as Mock)
            .mockResolvedValueOnce(reauthRequired)
            .mockResolvedValueOnce({ status: 200, data: { type: "totp" } });
        (reauthenticate as Mock).mockResolvedValue({ status: 200 });
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.click(await screen.findByRole("button", { name: "Set up" }));
        expect(screen.getByTitle("QR code for the authenticator app")).toBeInTheDocument();
        expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Copy key" })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "open the setup in your authenticator app" })).toHaveAttribute(
            "href",
            "otpauth://totp/Referee%20System:john?secret=JBSWY3DPEHPK3PXP",
        );
        const code = screen.getByLabelText(/^Code/);
        expect(code).toBeRequired();
        expect(code).toHaveAttribute("maxlength", "6");
        expect(code).toHaveAttribute("inputmode", "numeric");
        expect(code).toHaveAttribute("autocomplete", "one-time-code");
        await user.type(code, "123456");
        await user.click(screen.getByRole("button", { name: "Activate" }));

        const dialog = await screen.findByRole("dialog");
        await user.type(within(dialog).getByLabelText("Password"), "s3cret");
        await user.click(within(dialog).getByRole("button", { name: "Confirm" }));

        // Once activated, the list is loaded again.
        await waitFor(() => expect(getAuthenticators).toHaveBeenCalledTimes(2));
        expect(reauthenticate).toHaveBeenCalledWith("s3cret");
        expect(activateTOTP).toHaveBeenCalledTimes(2);
        expect(activateTOTP).toHaveBeenLastCalledWith("123456");
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("shows the recovery codes to copy and download", async () => {
        (getRecoveryCodes as Mock).mockResolvedValue({ status: 200, data: { unused_codes: ["aaaa1111", "bbbb2222"] } });
        const writeText = vi.spyOn(navigator.clipboard, "writeText");
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.click(await screen.findByRole("button", { name: "Show codes" }));
        expect(await screen.findByRole("list", { name: "Recovery codes" })).toHaveTextContent("aaaa1111");
        await user.click(screen.getByRole("button", { name: "Copy recovery codes" }));
        expect(writeText).toHaveBeenCalledWith("aaaa1111\nbbbb2222");
        const download = screen.getByRole("link", { name: "Download recovery codes" });
        expect(download).toHaveAttribute("download", "recovery-codes.txt");
        expect(decodeURIComponent(download.getAttribute("href") ?? "")).toBe(
            "data:text/plain;charset=utf-8,aaaa1111\nbbbb2222\n",
        );
    });

    it("cancels the confirmation from its footer", async () => {
        (getRecoveryCodes as Mock).mockResolvedValue({
            ...reauthRequired,
            data: { flows: [{ id: "reauthenticate" }, { id: "mfa_reauthenticate", types: ["recovery_codes"] }] },
        });
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.click(await screen.findByRole("button", { name: "Show codes" }));
        const dialog = await screen.findByRole("dialog");
        // Without an authenticator app only a recovery code is asked for.
        expect(within(dialog).getByLabelText("Or a recovery code")).toBeInTheDocument();
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(getRecoveryCodes).toHaveBeenCalledTimes(1);
    });

    it("explains the password rules", async () => {
        renderSettings(<SecuritySettings />);
        expect(await screen.findByLabelText(/^New password/)).toHaveAccessibleDescription(/At least 8 characters/);
        // Marked as required like every other form.
        for (const label of [/^Current password/, /^New password/, /^Repeat the new password/]) {
            expect(screen.getByLabelText(label)).toHaveAttribute("aria-required", "true");
        }
        expect(screen.getByText("Current password").querySelector('[title="Required"]')).toBeInTheDocument();
    });

    it("does not repeat the change when the confirmation is cancelled", async () => {
        (getRecoveryCodes as Mock).mockResolvedValue(reauthRequired);
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.click(await screen.findByRole("button", { name: "Show codes" }));
        await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Close" }));
        expect(getRecoveryCodes).toHaveBeenCalledTimes(1);
        expect(screen.queryByRole("list", { name: "Recovery codes" })).not.toBeInTheDocument();
    });

    it("renames and removes a key", async () => {
        let renamed: (value: { status: number }) => void = () => {};
        (renameWebAuthn as Mock).mockReturnValue(new Promise((resolve) => (renamed = resolve)));
        (deleteWebAuthn as Mock).mockResolvedValue({ status: 200 });
        const user = userEvent.setup();
        renderSettings(
            <>
                <SecuritySettings />
                <ToastContainer />
            </>,
        );

        await user.click(await screen.findByRole("button", { name: "Rename Laptop" }));
        const name = screen.getByLabelText("New name of Laptop");
        await user.clear(name);
        await user.type(name, "Phone");
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(renameWebAuthn).toHaveBeenCalledWith(3, "Phone");
        // Busy until the server answers, then confirmed.
        expect(screen.getByRole("button", { name: "Saving…" })).toHaveAttribute("aria-busy", "true");
        renamed({ status: 200 });
        expect(await screen.findByText("The key was renamed to “Phone”.")).toBeInTheDocument();

        await user.click(await screen.findByRole("button", { name: "Remove Laptop" }));
        // Nothing is removed before it is confirmed in the dialog.
        expect(deleteWebAuthn).not.toHaveBeenCalled();
        const dialog = await screen.findByRole("dialog", { name: "Remove “Laptop”?" });
        await user.click(within(dialog).getByRole("button", { name: "Remove" }));
        await waitFor(() => expect(deleteWebAuthn).toHaveBeenCalledWith([3]));
    });

    it("lists the logged-in devices, this one first", async () => {
        renderSettings(<SecuritySettings />);
        const list = await screen.findByRole("list", { name: "Logged-in devices" });
        const items = within(list).getAllByRole("listitem");
        expect(items.map((item) => item.querySelector("strong")?.textContent)).toEqual([
            "Chrome on Windows",
            "Firefox on Linux",
            "Unknown device",
        ]);
        expect(within(items[0]).getByText("This device")).toBeInTheDocument();
        expect(within(items[0]).queryByRole("button")).not.toBeInTheDocument();
        expect(within(items[0]).getByText(/In use now\./)).toBeInTheDocument();
        expect(within(items[1]).getByText(/Last used .*2025/)).toBeInTheDocument();
        expect(within(items[1]).getByText(/from 192\.0\.2\.1/)).toBeInTheDocument();
        expect(within(items[2]).queryByText(/0\.0\.0\.0/)).not.toBeInTheDocument();
    });

    it("logs out one device after asking", async () => {
        (endSessions as Mock).mockResolvedValue({ status: 200, data: sessions.slice(1) });
        const user = userEvent.setup();
        renderSettings(
            <>
                <SecuritySettings />
                <ToastContainer />
            </>,
        );

        await user.click(await screen.findByRole("button", { name: /^Log out Firefox on Linux, last used / }));
        const dialog = await screen.findByRole("dialog", { name: "Log out “Firefox on Linux”?" });
        await user.click(within(dialog).getByRole("button", { name: "Log out" }));
        expect(endSessions).toHaveBeenCalledWith([1]);
        expect(await screen.findByText("“Firefox on Linux” was logged out.")).toBeInTheDocument();
        expect(getSessions).toHaveBeenCalledTimes(2);
    });

    it("offers no logging out of others when there are none", async () => {
        (getSessions as Mock).mockResolvedValue({ status: 200, data: [sessions[1]] });
        renderSettings(<SecuritySettings />);
        await screen.findByText("This device");
        expect(screen.getByRole("button", { name: "Log out other devices" })).toBeDisabled();
    });

    it("logs out the other devices after asking", async () => {
        (endOtherSessions as Mock).mockResolvedValue({ status: 200, meta: { access_token: "new" } });
        const user = userEvent.setup();
        renderSettings(
            <>
                <SecuritySettings />
                <ToastContainer />
            </>,
        );

        await user.click(await screen.findByRole("button", { name: "Log out other devices" }));
        let dialog = await screen.findByRole("dialog", { name: "Log out all other devices?" });
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        expect(endOtherSessions).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Log out other devices" }));
        dialog = await screen.findByRole("dialog", { name: "Log out all other devices?" });
        await user.click(within(dialog).getByRole("button", { name: "Log out other devices" }));
        expect(endOtherSessions).toHaveBeenCalledTimes(1);
        expect(await screen.findByText("You were logged out on all other devices.")).toBeInTheDocument();
    });

    it("says when the other devices could not be logged out", async () => {
        (endOtherSessions as Mock).mockResolvedValue({ status: 500 });
        const user = userEvent.setup();
        renderSettings(
            <>
                <SecuritySettings />
                <ToastContainer />
            </>,
        );

        await user.click(await screen.findByRole("button", { name: "Log out other devices" }));
        const dialog = await screen.findByRole("dialog", { name: "Log out all other devices?" });
        await user.click(within(dialog).getByRole("button", { name: "Log out other devices" }));
        expect(await screen.findByText("The other devices could not be logged out.")).toBeInTheDocument();
    });

    it("changes the password", async () => {
        (changePassword as Mock).mockResolvedValue({ status: 200, meta: { access_token: "new" } });
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.type(await screen.findByLabelText(/^Current password/), "old-Pa55word");
        await user.type(screen.getByLabelText(/^New password/), "N3w-Pa55word!x");
        await user.type(screen.getByLabelText(/^Repeat the new password/), "N3w-Pa55word!x");
        await user.click(screen.getByRole("button", { name: "Change password" }));

        expect(changePassword).toHaveBeenCalledWith("old-Pa55word", "N3w-Pa55word!x");
        await waitFor(() => expect(screen.getByLabelText(/^Current password/)).toHaveValue(""));
        expect(screen.getByLabelText(/^New password/)).toHaveValue("");
    });

    it("does not send new passwords that do not match", async () => {
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.type(await screen.findByLabelText(/^Current password/), "old-Pa55word");
        await user.type(screen.getByLabelText(/^New password/), "N3w-Pa55word!x");
        await user.type(screen.getByLabelText(/^Repeat the new password/), "N3w-Pa55word!y");
        await user.click(screen.getByRole("button", { name: "Change password" }));

        expect(screen.getByText("The new passwords do not match.")).toBeInTheDocument();
        expect(changePassword).not.toHaveBeenCalled();
    });

    it("shows the errors of the server by field", async () => {
        (changePassword as Mock).mockResolvedValue({
            status: 400,
            errors: [
                {
                    code: "enter_current_password",
                    param: "current_password",
                    message: "Please type your current password.",
                },
            ],
        });
        const user = userEvent.setup();
        renderSettings(<SecuritySettings />);

        await user.type(await screen.findByLabelText(/^Current password/), "wrong");
        await user.type(screen.getByLabelText(/^New password/), "N3w-Pa55word!x");
        await user.type(screen.getByLabelText(/^Repeat the new password/), "N3w-Pa55word!x");
        await user.click(screen.getByRole("button", { name: "Change password" }));

        expect(await screen.findByText("Please type your current password.")).toBeInTheDocument();
        expect(screen.getByLabelText(/^Current password/)).toHaveClass("is-invalid");
        // The form keeps what was typed, to correct it.
        expect(screen.getByLabelText(/^New password/)).toHaveValue("N3w-Pa55word!x");
    });
});
