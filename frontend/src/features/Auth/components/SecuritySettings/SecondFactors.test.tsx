import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import {
    activateTOTP,
    addWebAuthn,
    deactivateTOTP,
    getAuthenticators,
    getSessions,
    getTOTP,
    getWebAuthnCreationOptions,
} from "../../../../lib/allauth";
import { createCredential, webauthnSupported } from "../../../../lib/webauthn";
import { renderWithProviders } from "../../../../test/utils";
import SecuritySettings from "./SecuritySettings";

vi.mock("../../../../lib/allauth", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../../../lib/allauth")>()),
    activateTOTP: vi.fn(),
    addWebAuthn: vi.fn(),
    deactivateTOTP: vi.fn(),
    getAuthenticators: vi.fn(),
    getSessions: vi.fn(),
    getTOTP: vi.fn(),
    getWebAuthnCreationOptions: vi.fn(),
}));

vi.mock("../../../../lib/webauthn", () => ({ createCredential: vi.fn(), webauthnSupported: vi.fn() }));

const setup = { status: 404, meta: { secret: "JBSWY3DPEHPK3PXP", totp_url: "otpauth://totp/x" } };
const options = { status: 200, data: { creation_options: { publicKey: {} } } };
const refused = (message: string) => ({ status: 400, errors: [{ code: "refused", message }] });

beforeEach(() => {
    vi.clearAllMocks();
    (webauthnSupported as Mock).mockReturnValue(true);
    (getAuthenticators as Mock).mockResolvedValue({ status: 200, data: [] });
    (getSessions as Mock).mockResolvedValue({ status: 200, data: [] });
});

function show() {
    renderWithProviders(<SecuritySettings />, { toasts: true });
    return userEvent.setup();
}

describe("adding a passkey", () => {
    it("creates it in the browser and saves it under the name", async () => {
        (getWebAuthnCreationOptions as Mock).mockResolvedValue(options);
        (createCredential as Mock).mockResolvedValue({ id: "credential" });
        (addWebAuthn as Mock).mockResolvedValue({ status: 200, meta: { recovery_codes_generated: true } });
        const user = show();
        const name = await screen.findByLabelText("Name of the new key");
        await user.type(name, " Laptop ");
        await user.click(screen.getByRole("button", { name: "Add key" }));

        expect(await screen.findByText("The key was added. Save your recovery codes below.")).toBeInTheDocument();
        expect(getWebAuthnCreationOptions).toHaveBeenCalledWith(true);
        expect(createCredential).toHaveBeenCalledWith({ publicKey: {} });
        expect(addWebAuthn).toHaveBeenCalledWith("Laptop", { id: "credential" });
        expect(name).toHaveValue("");
        await waitFor(() => expect(getAuthenticators).toHaveBeenCalledTimes(2));
    });

    it("can add a security key that is no passkey", async () => {
        (getWebAuthnCreationOptions as Mock).mockResolvedValue(refused("Not now."));
        const user = show();
        await user.click(await screen.findByLabelText("Use it as a passkey, to log in without a password"));
        await user.click(screen.getByRole("button", { name: "Add key" }));
        expect(await screen.findByText("Not now.")).toBeInTheDocument();
        expect(getWebAuthnCreationOptions).toHaveBeenCalledWith(false);
        expect(createCredential).not.toHaveBeenCalled();
    });

    it("saves nothing when the browser's prompt is cancelled", async () => {
        (getWebAuthnCreationOptions as Mock).mockResolvedValue(options);
        (createCredential as Mock).mockRejectedValue(new Error("cancelled"));
        const user = show();
        await user.click(await screen.findByRole("button", { name: "Add key" }));
        expect(await screen.findByText("The key could not be added.")).toBeInTheDocument();
        expect(addWebAuthn).not.toHaveBeenCalled();
    });

    it("is not offered by a browser without passkeys", async () => {
        (webauthnSupported as Mock).mockReturnValue(false);
        show();
        expect(await screen.findByText("This browser does not support passkeys.")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Add key" })).not.toBeInTheDocument();
    });
});

describe("the authenticator app", () => {
    it("says when the setup cannot start", async () => {
        (getTOTP as Mock).mockRejectedValue(new Error("no"));
        const user = show();
        await user.click(await screen.findByRole("button", { name: "Set up" }));
        expect(await screen.findByRole("alert", { hidden: true })).toBeInTheDocument();
        expect(screen.queryByText("JBSWY3DPEHPK3PXP")).not.toBeInTheDocument();
    });

    it("keeps the setup open after a wrong code, and can be cancelled", async () => {
        (getTOTP as Mock).mockResolvedValue(setup);
        (activateTOTP as Mock).mockResolvedValue(refused("Incorrect code."));
        const user = show();
        await user.click(await screen.findByRole("button", { name: "Set up" }));
        await user.type(screen.getByLabelText(/^Code/), "000000");
        await user.click(screen.getByRole("button", { name: "Activate" }));
        expect(await screen.findByText("Incorrect code.")).toBeInTheDocument();
        expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Cancel" }));
        expect(screen.queryByText("JBSWY3DPEHPK3PXP")).not.toBeInTheDocument();
    });

    it("is removed only after asking", async () => {
        (getAuthenticators as Mock).mockResolvedValue({
            status: 200,
            data: [{ type: "totp", created_at: 1735689600, last_used_at: null }],
        });
        (deactivateTOTP as Mock).mockResolvedValue({ status: 200 });
        const user = show();
        await user.click(await screen.findByRole("button", { name: "Remove" }));
        expect(deactivateTOTP).not.toHaveBeenCalled();
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Remove" }));
        await waitFor(() => expect(deactivateTOTP).toHaveBeenCalled());
    });
});
