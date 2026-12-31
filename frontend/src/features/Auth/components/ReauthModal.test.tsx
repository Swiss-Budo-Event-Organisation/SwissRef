import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { Flow, mfaReauthenticate, reauthenticate, webauthnReauthenticate } from "../../../lib/allauth";
import { webauthnSupported } from "../../../lib/webauthn";
import { renderWithProviders } from "../../../test/utils";
import ReauthModal from "./ReauthModal";

vi.mock("../../../lib/allauth", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../../lib/allauth")>()),
    mfaReauthenticate: vi.fn(),
    reauthenticate: vi.fn(),
    webauthnReauthenticate: vi.fn(),
}));

vi.mock("../../../lib/webauthn", () => ({ webauthnSupported: vi.fn() }));

const password = { id: "reauthenticate" };
const factor = (...types: string[]) => ({ id: "mfa_reauthenticate", types });

beforeEach(() => {
    vi.clearAllMocks();
    (webauthnSupported as Mock).mockReturnValue(true);
});

function show(...flows: Flow[]) {
    const onDone = vi.fn<(confirmed: boolean) => void>();
    renderWithProviders(<ReauthModal flows={flows} onDone={onDone} />);
    return onDone;
}

describe("ReauthModal", () => {
    it("says when the password is wrong and stays open", async () => {
        (reauthenticate as Mock).mockResolvedValue({
            status: 400,
            errors: [{ code: "incorrect_password", message: "Incorrect password." }],
        });
        const user = userEvent.setup();
        const onDone = show(password);
        await user.type(screen.getByLabelText("Password"), "wrong");
        await user.click(screen.getByRole("button", { name: "Confirm" }));
        expect(await screen.findByText("Incorrect password.")).toBeInTheDocument();
        expect(reauthenticate).toHaveBeenCalledWith("wrong");
        expect(onDone).not.toHaveBeenCalled();
    });

    it("confirms with a code of the app", async () => {
        (mfaReauthenticate as Mock).mockResolvedValue({ status: 200 });
        const user = userEvent.setup();
        const onDone = show(factor("totp", "recovery_codes"));
        expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
        await user.type(screen.getByRole("textbox"), " 123456 ");
        await user.click(screen.getByRole("button", { name: "Confirm with code" }));
        await waitFor(() => expect(onDone).toHaveBeenCalledWith(true));
        expect(mfaReauthenticate).toHaveBeenCalledWith("123456");
    });

    it("confirms with a passkey, and says when the prompt was cancelled", async () => {
        (webauthnReauthenticate as Mock)
            .mockRejectedValueOnce(new Error("cancelled"))
            .mockResolvedValueOnce({ status: 200 });
        const user = userEvent.setup();
        const onDone = show(factor("webauthn"));
        const key = screen.getByRole("button", { name: "Use a passkey or security key" });
        await user.click(key);
        expect(await screen.findByRole("alert")).toBeInTheDocument();
        expect(onDone).not.toHaveBeenCalled();
        await user.click(key);
        await waitFor(() => expect(onDone).toHaveBeenCalledWith(true));
    });

    it("offers no passkey to a browser without them", () => {
        (webauthnSupported as Mock).mockReturnValue(false);
        show(password, factor("webauthn"));
        expect(screen.queryByRole("button", { name: "Use a passkey or security key" })).not.toBeInTheDocument();
    });
});
