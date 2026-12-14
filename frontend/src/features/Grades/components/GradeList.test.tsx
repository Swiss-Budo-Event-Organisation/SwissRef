import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { grade } from "../test/fixtures";
import { GradePage } from "../utils/GradeList";
import GradeDetail from "./GradeDetail";
import GradeList from "./GradeList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const EXAM_GRADE = grade({
    id: 6,
    event: null,
    event_name: null,
    event_start: null,
    referee_name: "Bert Bell",
    grade: null,
    entered_by_name: null,
    examinations: [{ id: 3, license: 1, license_name: "Regional", date: "2030-05-01", passed: true }],
});

const PAGE: GradePage = {
    count: 2,
    next: null,
    previous: null,
    results: [grade(), EXAM_GRADE],
};

beforeEach(() => {
    (getRequest as Mock).mockReset();
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/grades/5/") return grade();
        if (url === "/api/grades/99/") throw { isAxiosError: true, response: { status: 404 } };
        if (url.startsWith("/api/grades/")) return PAGE;
        throw new Error(`Unexpected request ${url}`);
    });
});

describe("GradeList", () => {
    it("lists the grades with the referee, the event or exam and who entered them", async () => {
        const { container } = renderWithProviders(
            <main>
                <GradeList />
            </main>,
            { route: "*" },
        );
        const row = (await screen.findByRole("link", { name: "Swiss Open" })).closest("tr")!;
        expect(within(row).getByText("Anna Arm")).toBeInTheDocument();
        expect(within(row).getByText("8.50")).toBeInTheDocument();
        expect(within(row).getByText("Hanna Head")).toBeInTheDocument();
        // The whole row opens the grade; the event keeps its own link.
        expect(within(row).getAllByRole("link")[0]).toHaveClass("stretched-link");
        expect(within(row).getAllByRole("link")[0]).toHaveAttribute("href", "/grades/5");
        // A grade of an exam outside an event shows the exam, dated by it.
        const exam = screen.getByText("Bert Bell").closest("tr")!;
        expect(within(exam).getByText("Regional")).toBeInTheDocument();
        expect(within(exam).getAllByRole("link")).toHaveLength(1);
        await expectNoAxeViolations(container);
    });

    it("asks the server for the grades matching the filter", async () => {
        const user = userEvent.setup();
        renderWithProviders(<GradeList />, { route: "*" });
        await screen.findByText("Anna Arm");
        await user.selectOptions(screen.getByLabelText("For"), "exam");
        await waitFor(() =>
            expect(getRequest as Mock).toHaveBeenCalledWith("/api/grades/?kind=exam", expect.anything()),
        );
    });

    it("says so when there are no grades", async () => {
        (getRequest as Mock).mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
        renderWithProviders(<GradeList />, { route: "*" });
        expect(await screen.findByText("No grades recorded yet.")).toBeInTheDocument();
    });
});

describe("GradeDetail", () => {
    it("shows the grade with a link back to the list", async () => {
        renderWithProviders(<GradeDetail pk={5} />, { route: "*" });
        expect(await screen.findByText("Grade of Anna Arm")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Swiss Open" })).toHaveAttribute("href", "/events/1");
        expect(screen.getByText("8.50")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Back to the grades" })).toHaveAttribute("href", "/grades");
    });

    it("tells that a grade does not exist or may not be seen", async () => {
        renderWithProviders(<GradeDetail pk={99} />, { route: "*" });
        expect(await screen.findByText("This grade does not exist, or you may not see it.")).toBeInTheDocument();
    });
});

describe("GradeDetail deleting", () => {
    it("deletes the grade after asking, for those who may", async () => {
        const { api } = await import("../../../lib/api");
        (getRequest as Mock).mockImplementation(async () => grade({ can_delete: true }));
        (api.delete as Mock).mockResolvedValue({ data: null });
        const user = userEvent.setup();
        renderWithProviders(<GradeDetail pk={5} />, { toasts: true });

        await user.click(await screen.findByRole("button", { name: "Delete Anna Arm" }));
        const dialog = await screen.findByRole("dialog", { name: "Delete the grade of Anna Arm?" });
        await user.click(within(dialog).getByRole("button", { name: "Delete" }));
        expect(api.delete).toHaveBeenCalledWith("/api/grades/5/");
        expect(await screen.findByText("Grade deleted.")).toBeInTheDocument();
    });
});
