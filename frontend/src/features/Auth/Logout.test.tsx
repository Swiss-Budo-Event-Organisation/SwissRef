import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { logout } from "../../lib/allauth";
import { turnOffPush } from "../../lib/push";
import { logIn, mockAppRequests, renderApp } from "../../test/app";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

vi.mock("../../lib/allauth", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../lib/allauth")>()),
    logout: vi.fn(),
}));

vi.mock("../../lib/push", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../lib/push")>()),
    turnOffPush: vi.fn(),
}));

beforeEach(() => {
    vi.clearAllMocks();
    mockAppRequests();
    logIn();
});

/** The login page shows again, without a user. */
async function loggedOut() {
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "John" })).not.toBeInTheDocument();
}

describe("logging out", () => {
    it("turns off push on this device before the tokens are gone", async () => {
        const steps: string[] = [];
        (turnOffPush as Mock).mockImplementation(async () => void steps.push("push"));
        (logout as Mock).mockImplementation(async () => void steps.push("logout"));
        renderApp("/logout");
        await loggedOut();
        expect(steps.slice(0, 2)).toEqual(["push", "logout"]);
    });

    it.each([
        ["push cannot be turned off", turnOffPush, logout],
        ["the server cannot be reached", logout, turnOffPush],
    ])("completes when %s", async (_name, failing, working) => {
        (failing as Mock).mockRejectedValue(new Error("no"));
        (working as Mock).mockResolvedValue(undefined);
        renderApp("/logout");
        await loggedOut();
        expect(logout).toHaveBeenCalled();
    });
});
