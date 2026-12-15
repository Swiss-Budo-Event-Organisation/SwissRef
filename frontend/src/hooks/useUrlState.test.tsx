import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { useFilterParams, useSearchParam } from "./useUrlState";

const NONE = { from: "", category: [] as number[] };

function Page() {
    const [q, setQ] = useSearchParam("q");
    const [filter, setFilter] = useFilterParams(NONE);
    return (
        <>
            <p>{`q=${q}`}</p>
            <p>{`from=${filter.from} category=${JSON.stringify(filter.category)}`}</p>
            <button onClick={() => setQ("judo")}>search</button>
            <button onClick={() => setFilter({ from: "2026-01-01", category: [1, 2] })}>filter</button>
            <button onClick={() => setFilter(NONE)}>reset</button>
        </>
    );
}

function renderAt(path: string) {
    const router = createMemoryRouter([{ path: "/", element: <Page /> }], { initialEntries: [path] });
    render(<RouterProvider router={router} />);
    return router;
}

describe("URL state", () => {
    it("reads text and lists from the URL", () => {
        renderAt("/?q=ju&from=2026-02-01&category=3,4");
        expect(screen.getByText("q=ju")).toBeInTheDocument();
        expect(screen.getByText("from=2026-02-01 category=[3,4]")).toBeInTheDocument();
    });

    it("is empty without parameters and ignores a broken list", () => {
        renderAt("/?category=a,1");
        expect(screen.getByText("from= category=[1]")).toBeInTheDocument();
        expect(screen.getByText("q=")).toBeInTheDocument();
    });

    it("writes to the URL without adding history entries", async () => {
        const router = renderAt("/");
        await userEvent.click(screen.getByText("search"));
        await userEvent.click(screen.getByText("filter"));
        expect(router.state.location.search).toBe("?q=judo&from=2026-01-01&category=1%2C2");
        expect(router.state.historyAction).toBe("REPLACE");
        await userEvent.click(screen.getByText("reset"));
        expect(router.state.location.search).toBe("?q=judo");
    });
});
