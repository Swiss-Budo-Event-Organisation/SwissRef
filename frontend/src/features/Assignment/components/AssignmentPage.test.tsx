import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { competition, grid } from "../test/fixtures";
import AssignmentOverview from "./AssignmentOverview";
import AssignmentPage from "./AssignmentPage";
import CompetitionPicker from "./CompetitionPicker";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

beforeEach(() => {
    (getRequest as Mock).mockReset();
    (api.put as Mock).mockReset();
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url.startsWith("/api/competition/assignment/options/"))
            return { can_assign: true, groups: [{ id: 4, name: "Observers", count: 3 }] };
        if (url.startsWith("/api/competition/assignment/competitions/"))
            return [
                competition({ id: 1 }),
                competition({ id: 2, categories: ["Kumite"], event: 11, event_name: "Zurich Cup" }),
            ];
        if (url.startsWith("/api/competition/assignment/")) return grid();
        if (url === "/api/referees/")
            return [
                { id: 1, name: "Anna Arm" },
                { id: 9, name: "Dan Dojo" },
            ];
        throw new Error(`Unexpected request ${url}`);
    });
});

const PATH = "/assignment/grid?competitions=1,2";

function renderGrid() {
    return renderWithProviders(
        <main>
            <AssignmentPage />
        </main>,
        { path: PATH, route: "/assignment/grid", routes: [{ path: "/assignment/overview", element: <p>overview</p> }] },
    );
}

const cell = (referee: string, competition: string) =>
    screen.getByRole("checkbox", { name: new RegExp(`^${referee}, ${competition}:`) });

describe("AssignmentPage", () => {
    it("shows who applied, who is picked and who is invited", async () => {
        renderGrid();
        await screen.findByText("Ben Bein");

        expect(cell("Anna Arm", "Kata")).toBeChecked();
        expect(cell("Anna Arm", "Kata")).toHaveTextContent("Picked");
        expect(cell("Anna Arm", "Kumite")).toHaveTextContent("Invited");
        expect(cell("Ben Bein", "Kata")).not.toBeChecked();
        expect(cell("Ben Bein", "Kata")).toHaveTextContent("applied");
        expect(cell("Ben Bein", "Kumite")).toHaveTextContent("");
        // The license and place come with the name.
        expect(screen.getAllByText("Regional · 3011 Bern")).toHaveLength(2);
        // The column of the sent invitation says so.
        expect(screen.getByText(/Invitation sent/)).toBeInTheDocument();
        expect(screen.getByText("1 of 1 picked")).toBeInTheDocument();
        expect(screen.getByText("1 of 2 picked")).toBeInTheDocument();
    });

    it("warns about a referee picked twice behind an exclamation mark", async () => {
        const user = userEvent.setup();
        renderGrid();
        await user.click(await screen.findByRole("button", { name: "Warning for Anna Arm: open the details" }));

        const dialog = await screen.findByRole("dialog", { name: /Anna Arm is picked more than once/ });
        expect(within(dialog).getByText("These times overlap:")).toBeInTheDocument();
        expect(within(dialog).getByText("Swiss Cup, Kata and Swiss Cup, Kumite")).toBeInTheDocument();
        await user.click(within(dialog).getAllByRole("button", { name: "Close" }).slice(-1)[0]);
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("picks a cell and saves all picks", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockResolvedValue({ data: grid() });
        const { router } = renderGrid();
        await screen.findByText("Ben Bein");
        expect(screen.getByRole("button", { name: "Save selection" })).toBeDisabled();

        await user.click(cell("Ben Bein", "Kata"));
        expect(cell("Ben Bein", "Kata")).toBeChecked();
        expect(screen.getByText("2 of 1 picked")).toBeInTheDocument();
        expect(screen.getByText("1 unsaved change")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Save selection" }));

        await waitFor(() =>
            expect(api.put).toHaveBeenCalledWith("/api/competition/assignment/", {
                competitions: { 1: [1, 2], 2: [1] },
            }),
        );
        // The invitations come next, without the question about unsaved changes.
        await waitFor(() => expect(router.state.location.pathname).toBe("/assignment/overview"));
        expect(router.state.location.search).toBe("?competitions=1,2");
    });

    it("changes a sent competition only with Shift and click", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(cell("Cleo Clinch", "Kumite"));
        expect(cell("Cleo Clinch", "Kumite")).not.toBeChecked();
        expect(screen.getByText(/Hold Shift and click to change it/)).toBeInTheDocument();

        await user.keyboard("{Shift>}");
        await user.click(cell("Cleo Clinch", "Kumite"));
        await user.keyboard("{/Shift}");
        expect(cell("Cleo Clinch", "Kumite")).toBeChecked();
    });

    it("hides a competition and keeps its picks", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(screen.getByRole("button", { name: /Hide\s+Kata/ }));
        expect(screen.queryByRole("checkbox", { name: /, Kata:/ })).not.toBeInTheDocument();
        expect(screen.getByText(/1 hidden competition: Kata \(1 picked\)/)).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Show" }));
        expect(cell("Anna Arm", "Kata")).toBeChecked();
    });

    it("hides the competitions that have enough referees", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(screen.getByRole("button", { name: "Hide complete competitions" }));
        // Kata needs one referee and has one; Kumite needs two and has one.
        expect(screen.queryByRole("checkbox", { name: /, Kata:/ })).not.toBeInTheDocument();
        expect(screen.getAllByRole("checkbox", { name: /, Kumite:/ })).toHaveLength(3);
    });

    it("hides a row but counts its picks, and warns about a hidden warning", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(screen.getByRole("button", { name: "Hide Anna Arm" }));
        expect(screen.queryByText("Anna Arm")).not.toBeInTheDocument();
        expect(screen.getByText(/1 hidden referee \(1 with a warning\)/)).toBeInTheDocument();
        expect(screen.getByText("1 of 1 picked")).toBeInTheDocument();
    });

    it("takes back the picks of a removed referee", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(screen.getByRole("button", { name: "Remove Anna Arm from the overview" }));
        expect(screen.queryByText("Anna Arm")).not.toBeInTheDocument();
        expect(screen.getByText("0 of 1 picked")).toBeInTheDocument();
        expect(screen.getByText("2 unsaved changes")).toBeInTheDocument();
    });

    it("shows only the rows with warnings on request", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.click(screen.getByLabelText("Only rows with warnings"));
        expect(screen.getByText("Anna Arm")).toBeInTheDocument();
        expect(screen.queryByText("Ben Bein")).not.toBeInTheDocument();
    });

    it("adds a referee and a group by asking for their rows", async () => {
        const user = userEvent.setup();
        renderGrid();
        await screen.findByText("Ben Bein");

        await user.selectOptions(screen.getByLabelText("Add a whole group"), "Observers (3)");
        await user.click(screen.getByRole("button", { name: "Add group" }));
        await waitFor(() =>
            expect(getRequest).toHaveBeenCalledWith(
                "/api/competition/assignment/?competitions=1%2C2&groups=4",
                expect.anything(),
            ),
        );
    });

    it("has no accessibility violations", async () => {
        const { container } = renderGrid();
        await screen.findByText("Ben Bein");
        await expectNoAxeViolations(container);
    });
});

describe("CompetitionPicker", () => {
    it("lists the competitions by day and event and continues with the chosen ones", async () => {
        const user = userEvent.setup();
        const { router } = renderWithProviders(
            <main>
                <CompetitionPicker />
            </main>,
            { path: "/assignment", routes: [{ path: "/assignment/grid", element: <p>grid</p> }] },
        );

        await user.click(await screen.findByRole("checkbox", { name: /Kata/ }));
        await user.click(screen.getByRole("checkbox", { name: /Kumite/ }));
        expect(screen.getByText("Zurich Cup")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Continue with 2 competitions" }));

        expect(router.state.location.pathname).toBe("/assignment/grid");
        expect(router.state.location.search).toBe("?competitions=1,2");
    });

    it("shows only the competitions of the chosen category", async () => {
        const user = userEvent.setup();
        renderWithProviders(
            <main>
                <CompetitionPicker />
            </main>,
            { path: "/assignment" },
        );

        await screen.findByRole("checkbox", { name: /Kata/ });
        expect(screen.getByRole("checkbox", { name: /Kumite/ })).toBeInTheDocument();
        await user.selectOptions(screen.getByLabelText("Category"), "Kumite");

        expect(screen.queryByRole("checkbox", { name: /Kata/ })).not.toBeInTheDocument();
        expect(screen.getByRole("checkbox", { name: /Kumite/ })).toBeInTheDocument();
        await user.selectOptions(screen.getByLabelText("Category"), "");
        expect(screen.getByRole("checkbox", { name: /Kata/ })).toBeInTheDocument();
    });

    it("asks for the days between a start and an end date", async () => {
        const user = userEvent.setup();
        renderWithProviders(
            <main>
                <CompetitionPicker />
            </main>,
            { path: "/assignment" },
        );

        await screen.findByRole("checkbox", { name: /Kata/ });
        expect(getRequest).toHaveBeenCalledWith("/api/competition/assignment/competitions/", expect.anything());
        await user.type(screen.getByLabelText("Start"), "2030-03-01");
        await user.type(screen.getByLabelText("End"), "2030-03-31");

        await waitFor(() =>
            expect(getRequest).toHaveBeenCalledWith(
                "/api/competition/assignment/competitions/?start=2030-03-01&end=2030-03-31",
                expect.anything(),
            ),
        );
        expect(screen.getByLabelText("Start")).toHaveValue("2030-03-01");
    });

    it("lets at most 10 competitions be chosen", async () => {
        const user = userEvent.setup();
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith("/api/competition/assignment/competitions/"))
                return Array.from({ length: 12 }, (_, i) => competition({ id: i + 1, categories: [`Class ${i + 1}`] }));
            throw new Error(`Unexpected request ${url}`);
        });
        renderWithProviders(
            <main>
                <CompetitionPicker />
            </main>,
            { path: "/assignment" },
        );

        await user.click(await screen.findByRole("button", { name: "Choose all of this day" }));

        expect(screen.getAllByRole("checkbox", { checked: true })).toHaveLength(10);
        expect(screen.getByRole("checkbox", { name: /Class 11/ })).toBeDisabled();
        expect(screen.getByText("At most 10 competitions can be planned together.")).toBeInTheDocument();
    });

    it("needs at least one competition", async () => {
        renderWithProviders(
            <main>
                <CompetitionPicker />
            </main>,
            { path: "/assignment" },
        );

        expect(await screen.findByRole("button", { name: "Continue with 0 competitions" })).toBeDisabled();
    });
});

describe("AssignmentOverview", () => {
    function renderOverview() {
        (getRequest as Mock).mockImplementation(async () => ({
            competitions: [
                competition({ id: 1, categories: ["Kata"], needed: 2, picked: 2 }),
                competition({ id: 2, categories: ["Kumite"], needed: 3, picked: 1, has_draft: true }),
                competition({ id: 3, categories: ["Team"], sent: "2030-03-01T08:00:00+01:00" }),
                competition({ id: 4, categories: ["Open"], sent: "2030-03-01T08:00:00+01:00", has_draft: true }),
            ],
            referees: [],
        }));
        return renderWithProviders(
            <main>
                <AssignmentOverview />
            </main>,
            { path: "/assignment/overview?competitions=1,2,3,4", route: "/assignment/overview" },
        );
    }

    it("shows the state of each invitation and links to its page", async () => {
        const { container } = renderOverview();
        await screen.findByText("Not invited yet");

        expect(screen.getByText("Draft saved")).toBeInTheDocument();
        expect(screen.getByText(/Sent .*, changes waiting/)).toBeInTheDocument();
        expect(screen.getAllByText(/^Sent /)).toHaveLength(2);
        expect(screen.getByText("2 of 2 picked")).toBeInTheDocument();
        expect(screen.getByText("3 invitations still have to be sent.")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Prepare the invitation of Kata" })).toHaveAttribute(
            "href",
            "/competitions/1/invitation",
        );
        expect(screen.getByRole("link", { name: "Continue the invitation of Kumite" })).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "View the invitation of Team" })).toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("says when everything is sent", async () => {
        (getRequest as Mock).mockImplementation(async () => ({
            competitions: [competition({ sent: "2030-03-01T08:00:00+01:00" })],
            referees: [],
        }));
        renderWithProviders(
            <main>
                <AssignmentOverview />
            </main>,
            { path: "/assignment/overview?competitions=1", route: "/assignment/overview" },
        );

        expect(await screen.findByText("All invitations are sent.")).toBeInTheDocument();
    });
});
