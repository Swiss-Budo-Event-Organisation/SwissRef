import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { logInAs, renderWithProviders } from "../../../test/utils";
import { filterFromParams, filterParams, RankingType } from "../utils/Ranking";
import Ranking from "./Ranking";
import RankingPage from "../../../pages/Ranking";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const RANKING: RankingType = {
    events: [
        { id: 1, name: "Spring Cup", start: "2030-03-01T09:00:00Z", category: { id: 3, name: "National" } },
        { id: 2, name: "Autumn Open", start: "2030-10-01T09:00:00Z", category: null },
    ],
    referees: [
        {
            position: 1,
            referee: 7,
            name: "Anna Ames",
            events: 2,
            average: "8.5",
            grades: { "1": "8.00", "2": "9.00" },
        },
        { position: 2, referee: 8, name: "Bert Bell", events: 1, average: "7.0", grades: { "2": "7.00" } },
    ],
};

let ranking: RankingType;
let permissions: string[];

const asked = () =>
    (getRequest as Mock).mock.calls.map(([url]) => url).filter((url) => url.startsWith("/api/ranking/"));

const cells = (name: string) =>
    within(screen.getByRole("row", { name: new RegExp(name) }))
        .getAllByRole("cell")
        .map((cell) => cell.textContent);

beforeEach(() => {
    ranking = RANKING;
    permissions = ["competition.view_ranking", "competition.view_detailed_ranking"];
    logInAs(1);
    (getRequest as Mock).mockReset();
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/categories/") return [{ id: 3, name: "National", parent: null }];
        if (url.startsWith("/api/ranking/")) return ranking;
        if (url === "/api/user/1/") return { id: 1, permissions };
        throw new Error(`Unexpected request ${url}`);
    });
});

describe("Ranking", () => {
    it("shows position, events and average of each referee without the events", async () => {
        const { container } = renderWithProviders(
            <main>
                <Ranking />
            </main>,
            { path: "/ranking" },
        );

        await screen.findByRole("rowheader", { name: "Anna Ames" });
        expect(cells("Anna Ames")).toEqual(["1", "8.5", "2"]);
        expect(screen.queryByRole("link", { name: "Spring Cup" })).not.toBeInTheDocument();
        expect(asked()).toEqual(["/api/ranking/"]);
        await expectNoAxeViolations(container);
    });

    it("adds a column per event with a dash where there is no grade", async () => {
        renderWithProviders(<Ranking details />, { path: "/ranking/events" });

        await screen.findByRole("rowheader", { name: "Bert Bell" });
        expect(screen.getByRole("link", { name: "Spring Cup" })).toHaveAttribute("href", "/events/1");
        expect(cells("Bert Bell")).toEqual(["2", "7.0", "1", "–", "7.00"]);
        expect(asked()).toEqual(["/api/ranking/?details=true"]);
    });

    it("colours the events with one category and names the colours", async () => {
        renderWithProviders(<Ranking details />, { path: "/ranking/events" });

        const legend = await screen.findByRole("list", { name: "Colours of the categories" });
        expect(legend).toHaveTextContent("National");
        const coloured = screen.getByRole("columnheader", { name: /Spring Cup/ });
        expect(coloured).toHaveClass("category-colour-3");
        expect(coloured).toHaveTextContent("National");
        expect(screen.getByRole("columnheader", { name: /Autumn Open/ }).className).not.toContain("category-colour");
    });

    it("asks for the chosen period and categories and keeps them when switching views", async () => {
        const user = userEvent.setup();
        renderWithProviders(<Ranking />, { path: "/ranking" });

        await user.selectOptions(screen.getByRole("combobox", { name: "Period" }), "Last year");
        await user.click(screen.getByRole("button", { name: "Categories" }));
        await user.click(await screen.findByRole("option", { name: "National" }));

        expect(asked()[asked().length - 1]).toBe("/api/ranking/?period=last_year&category=3");
        expect(await screen.findByRole("link", { name: "By event" })).toHaveAttribute(
            "href",
            "/ranking/events?period=last_year&category=3",
        );
    });

    it("offers no view by event to those who may not see it", async () => {
        permissions = ["competition.view_ranking"];
        ranking = { referees: [{ ...RANKING.referees[0], events: 0, average: null }] };
        renderWithProviders(<Ranking />, { path: "/ranking" });

        await screen.findByRole("rowheader", { name: "Anna Ames" });
        expect(cells("Anna Ames")).toEqual(["1", "–", "0"]);
        expect(screen.queryByRole("link", { name: "By event" })).not.toBeInTheDocument();
    });

    it("says so when there is no referee", async () => {
        ranking = { referees: [] };
        renderWithProviders(<Ranking />, { path: "/ranking" });

        expect(await screen.findByText("No referees to rank.")).toBeInTheDocument();
    });
});

describe("the ranking page", () => {
    it("says that it may not be viewed without the permission", async () => {
        permissions = [];
        renderWithProviders(<RankingPage />, { path: "/ranking" });

        expect(await screen.findByText("You may not view the ranking.")).toBeInTheDocument();
        expect(asked()).toEqual([]);
    });

    it("asks for the permission of the view by event there", async () => {
        permissions = ["competition.view_ranking"];
        renderWithProviders(<RankingPage details />, { path: "/ranking/events" });

        expect(await screen.findByText("You may not view the ranking by event.")).toBeInTheDocument();
        expect(asked()).toEqual([]);
    });
});

describe("the filter in the address", () => {
    it("leaves out invalid values and the default period", () => {
        const filter = filterFromParams(new URLSearchParams("period=ever&category=x&category=4"));

        expect(filter).toEqual({ period: "rolling_12_months", categories: [4] });
        expect(filterParams(filter).toString()).toBe("category=4");
    });
});
