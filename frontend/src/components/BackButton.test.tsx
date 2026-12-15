import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, Link, RouterProvider } from "react-router-dom";
import { describe, expect, it } from "vitest";
import BackButton from "./BackButton";

function renderAt(path: string) {
    const router = createMemoryRouter(
        [
            { path: "/events", element: <Link to="/events/1">open</Link> },
            { path: "/events/past", element: <p>past list</p> },
            { path: "/events/:pk", element: <BackButton fallback="/events" /> },
        ],
        { initialEntries: [path] },
    );
    render(<RouterProvider router={router} />);
    return router;
}

describe("BackButton", () => {
    it("goes back to the page the user came from", async () => {
        const router = renderAt("/events");
        await userEvent.click(screen.getByRole("link", { name: "open" }));
        expect(router.state.location.pathname).toBe("/events/1");
        await userEvent.click(screen.getByRole("button", { name: /back/i }));
        expect(router.state.location.pathname).toBe("/events");
    });

    it("keeps the search parameters of the page it goes back to", async () => {
        const router = renderAt("/events?q=judo");
        await userEvent.click(screen.getByRole("link", { name: "open" }));
        await userEvent.click(screen.getByRole("button", { name: /back/i }));
        expect(router.state.location.search).toBe("?q=judo");
    });

    it("goes to the fallback when there is no page to go back to", async () => {
        const router = renderAt("/events/1");
        await userEvent.click(screen.getByRole("button", { name: /back/i }));
        expect(router.state.location.pathname).toBe("/events");
    });
});
