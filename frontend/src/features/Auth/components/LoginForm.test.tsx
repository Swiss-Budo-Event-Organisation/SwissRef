import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../../lib/api";
import { login } from "../../../lib/allauth";
import { makeToken, renderWithProviders, solveBotCheck } from "../../../test/utils";
import LoginForm from "./LoginForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

vi.mock("../../../lib/allauth", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../../lib/allauth")>()),
    login: vi.fn(),
}));

const WRONG = { status: 400, errors: [{ code: "invalid_login", message: "The username or password is wrong." }] };

function renderLogin(setUser = vi.fn<(value: unknown) => void>()) {
    renderWithProviders(<LoginForm next={null} />, { context: { setUser } });
    return setUser;
}

async function logIn(user: ReturnType<typeof userEvent.setup>, password = "s3cret-Pa55word") {
    await user.clear(screen.getByLabelText("Username"));
    await user.type(screen.getByLabelText("Username"), "john");
    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), password);
    await user.click(screen.getByRole("button", { name: "Log in" }));
}

beforeEach(() => {
    let issued = 0;
    (api.get as Mock).mockImplementation(async () => ({ data: { token: `form-token-${++issued}` } }));
});

describe("LoginForm", () => {
    it("links to the password reset", () => {
        renderLogin();
        expect(screen.getByRole("button", { name: "Forgot your password?" })).toHaveAttribute(
            "href",
            "/forgot-password",
        );
    });

    it("sends the form token and the empty honeypot", async () => {
        (login as Mock).mockResolvedValue({ status: 200, meta: { access_token: makeToken(7) } });
        const user = userEvent.setup();
        const setUser = renderLogin();
        await logIn(user);

        expect(login).toHaveBeenCalledWith("john", "s3cret-Pa55word", { form_token: "form-token-1", website: "" });
        expect(api.get).toHaveBeenCalledWith("/api/user/form-guard/", { params: { purpose: "login" } });
        expect(setUser).toHaveBeenCalledWith({ id: 7, isAuthenticated: true });
        expect(screen.queryByRole("status")).not.toBeInTheDocument();
    });

    it("runs the automatic check after failed attempts", async () => {
        (login as Mock).mockResolvedValueOnce({ ...WRONG, meta: { challenge_required: true } });
        const user = userEvent.setup();
        renderLogin();
        await logIn(user, "wrong");

        expect(await screen.findByText("The username or password is wrong.")).toBeInTheDocument();
        expect(screen.getByRole("status")).toHaveTextContent("Running an automatic check");

        // Not before the check is done.
        await logIn(user);
        expect(await screen.findByText(/The automatic check is still running/)).toBeInTheDocument();
        expect(login).toHaveBeenCalledTimes(1);

        (login as Mock).mockResolvedValueOnce({ status: 200, meta: { access_token: makeToken(7) } });
        solveBotCheck("solution");
        expect(await screen.findByText("Automatic check complete.")).toBeInTheDocument();
        await logIn(user);
        expect(login).toHaveBeenLastCalledWith("john", "s3cret-Pa55word", {
            form_token: "form-token-1",
            website: "",
            altcha: "solution",
        });
    });

    it("needs a fresh check for each attempt", async () => {
        (login as Mock).mockResolvedValue({ ...WRONG, meta: { challenge_required: true } });
        const user = userEvent.setup();
        renderLogin();
        await logIn(user, "wrong");
        solveBotCheck("first");
        expect(await screen.findByText("Automatic check complete.")).toBeInTheDocument();
        await logIn(user, "wrong");

        expect(await screen.findByRole("status")).toHaveTextContent("Running an automatic check");
    });

    it("fetches a new form token when the form expired", async () => {
        (login as Mock).mockResolvedValue({
            status: 400,
            errors: [{ code: "form_expired", message: "This form has expired. Reload the page and try again." }],
        });
        const user = userEvent.setup();
        renderLogin();
        await logIn(user);

        expect(await screen.findByText(/This form has expired/)).toBeInTheDocument();
        expect(api.get).toHaveBeenCalledTimes(2);
    });
});
