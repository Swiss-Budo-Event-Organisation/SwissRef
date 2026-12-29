import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useContext } from "react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { queryKeys } from "../lib/queryKeys";
import { createTestQueryClient, logInAs } from "../test/utils";
import MainLayout from "./MainLayout";
import { UserContext } from "./UserContext";

vi.mock("../components/Header", () => ({ Header: () => null }));
vi.mock("../components/Footer", () => ({ Footer: () => null }));

/** Buttons that change who is logged in, as the login pages and ProtectedRoute do. */
function ChangeUser() {
    const { setUser } = useContext(UserContext);
    return (
        <>
            <button onClick={() => setUser({ id: 7, isAuthenticated: true })}>user 7</button>
            <button onClick={() => setUser({ id: undefined, isAuthenticated: false })}>logged out</button>
            <button onClick={() => setUser({ id: 8, isAuthenticated: true })}>user 8</button>
        </>
    );
}

/** The layout as user 7, with data loaded for them. */
function renderLoaded() {
    logInAs(7);
    const client = createTestQueryClient();
    client.setQueryData(queryKeys.event(1), { own: "data of user 7" });
    const router = createMemoryRouter([
        { path: "/", element: <MainLayout />, children: [{ index: true, element: <ChangeUser /> }] },
    ]);
    render(
        <QueryClientProvider client={client}>
            <RouterProvider router={router} />
        </QueryClientProvider>,
    );
    return () => client.getQueryData(queryKeys.event(1));
}

describe("MainLayout", () => {
    it("keeps the loaded data while the user stays the same", async () => {
        const loaded = renderLoaded();
        await userEvent.click(await screen.findByRole("button", { name: "user 7" }));
        expect(loaded()).toBeDefined();
    });

    it.each(["logged out", "user 8"])("forgets the loaded data when %s takes over", async (who) => {
        const loaded = renderLoaded();
        await userEvent.click(await screen.findByRole("button", { name: who }));
        expect(loaded()).toBeUndefined();
    });
});
