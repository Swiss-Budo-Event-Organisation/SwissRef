import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../../lib/api";
import { login, mfaAuthenticate, mfaAuthenticateWebAuthn, passkeyLogin } from "../../../lib/allauth";
import { autofillSupported, webauthnSupported } from "../../../lib/webauthn";
import { makeToken, renderWithProviders } from "../../../test/utils";
import LoginForm from "./LoginForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

vi.mock("../../../lib/allauth", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../../lib/allauth")>()),
    login: vi.fn(),
    mfaAuthenticate: vi.fn(),
    mfaAuthenticateWebAuthn: vi.fn(),
    passkeyLogin: vi.fn(),
}));

vi.mock("../../../lib/webauthn", () => ({ autofillSupported: vi.fn(), webauthnSupported: vi.fn() }));

const loggedIn = () => ({ status: 200, meta: { access_token: makeToken(7) } });
const secondFactor = (types: string[]) => ({
    status: 401,
    data: { flows: [{ id: "mfa_authenticate", is_pending: true, types }] },
});

beforeEach(() => {
    vi.clearAllMocks();
    (api.get as Mock).mockResolvedValue({ data: { token: "form-token" } });
    (webauthnSupported as Mock).mockReturnValue(true);
    (autofillSupported as Mock).mockResolvedValue(false);
});

function show(next: string | null = null) {
    const setUser = vi.fn<(value: unknown) => void>();
    const view = renderWithProviders(<LoginForm next={next} />, {
        context: { setUser },
        route: "*",
    });
    return { ...view, setUser };
}

async function logInWithPassword(user: ReturnType<typeof userEvent.setup>) {
    await user.type(screen.getByLabelText("Username"), "john");
    await user.type(screen.getByLabelText("Password"), "s3cret");
    await user.click(screen.getByRole("button", { name: "Log in" }));
}

describe("logging in with a passkey", () => {
    it("logs in and goes to the page asked for", async () => {
        (passkeyLogin as Mock).mockResolvedValue(loggedIn());
        const user = userEvent.setup();
        const { setUser, router } = show("/events/");
        await user.click(screen.getByRole("button", { name: "Log in with a passkey" }));
        await waitFor(() => expect(router.state.location.pathname).toBe("/events/"));
        expect(setUser).toHaveBeenCalledWith({ id: 7, isAuthenticated: true });
    });

    it("says when the prompt was cancelled", async () => {
        (passkeyLogin as Mock).mockRejectedValue(new Error("cancelled"));
        const user = userEvent.setup();
        const { setUser } = show();
        await user.click(screen.getByRole("button", { name: "Log in with a passkey" }));
        expect(await screen.findByText("The passkey was not accepted.")).toBeInTheDocument();
        expect(setUser).not.toHaveBeenCalled();
    });

    it("is not offered by a browser without passkeys", () => {
        (webauthnSupported as Mock).mockReturnValue(false);
        show();
        expect(screen.queryByRole("button", { name: "Log in with a passkey" })).not.toBeInTheDocument();
    });

    it("logs in from the autofill of the username", async () => {
        (autofillSupported as Mock).mockResolvedValue(true);
        (passkeyLogin as Mock).mockResolvedValue(loggedIn());
        const { setUser } = show();
        await waitFor(() => expect(setUser).toHaveBeenCalledWith({ id: 7, isAuthenticated: true }));
        expect(passkeyLogin).toHaveBeenCalledWith(expect.objectContaining({ mediation: "conditional" }));
    });

    it("stops waiting for the autofill when the page is left", async () => {
        (autofillSupported as Mock).mockResolvedValue(true);
        (passkeyLogin as Mock).mockReturnValue(new Promise(() => {}));
        const { unmount } = show();
        await waitFor(() => expect(passkeyLogin).toHaveBeenCalled());
        const { signal } = (passkeyLogin as Mock).mock.calls[0][0];
        expect(signal.aborted).toBe(false);
        unmount();
        expect(signal.aborted).toBe(true);
    });
});

describe("the second factor", () => {
    it("takes a code and says when it is wrong", async () => {
        (login as Mock).mockResolvedValue(secondFactor(["totp"]));
        (mfaAuthenticate as Mock)
            .mockResolvedValueOnce({ status: 400, errors: [{ code: "incorrect_code", message: "Incorrect code." }] })
            .mockResolvedValueOnce(loggedIn());
        const user = userEvent.setup();
        const { setUser } = show();
        await logInWithPassword(user);
        const code = await screen.findByRole("textbox");
        expect(screen.queryByRole("button", { name: "Use a passkey or security key" })).not.toBeInTheDocument();
        await user.type(code, " 000000 ");
        await user.click(screen.getByRole("button", { name: "Verify" }));
        expect(await screen.findByText("Incorrect code.")).toBeInTheDocument();
        expect(mfaAuthenticate).toHaveBeenLastCalledWith("000000");
        expect(setUser).not.toHaveBeenCalled();

        await user.click(screen.getByRole("button", { name: "Verify" }));
        await waitFor(() => expect(setUser).toHaveBeenCalledWith({ id: 7, isAuthenticated: true }));
    });

    it("takes a security key, without a code field for those with only a key", async () => {
        (login as Mock).mockResolvedValue(secondFactor(["webauthn"]));
        (mfaAuthenticateWebAuthn as Mock)
            .mockRejectedValueOnce(new Error("cancelled"))
            .mockResolvedValueOnce(loggedIn());
        const user = userEvent.setup();
        const { setUser } = show();
        await logInWithPassword(user);
        const key = await screen.findByRole("button", { name: "Use a passkey or security key" });
        expect(screen.queryByRole("button", { name: "Verify" })).not.toBeInTheDocument();
        await user.click(key);
        expect(await screen.findByRole("alert")).toBeInTheDocument();
        expect(setUser).not.toHaveBeenCalled();
        await user.click(key);
        await waitFor(() => expect(setUser).toHaveBeenCalled());
    });

    it("leads back to the password", async () => {
        (login as Mock).mockResolvedValue(secondFactor(["totp"]));
        const user = userEvent.setup();
        show();
        await logInWithPassword(user);
        await user.click(await screen.findByRole("button", { name: "Back to log in" }));
        expect(screen.getByLabelText("Password")).toHaveValue("");
    });
});
