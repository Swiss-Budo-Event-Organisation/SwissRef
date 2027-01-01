import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { ExaminationOptions, ExaminationPage, ExaminationRow } from "../utils/Examinations";
import ExaminationDetail from "./ExaminationDetail";
import ExaminationForm from "./ExaminationForm";
import ExaminationList from "./ExaminationList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

function exam(id: number, extra: Partial<ExaminationRow> = {}): ExaminationRow {
    return {
        id,
        candidate: 10 + id,
        candidate_name: `Candidate ${id}`,
        license: 1,
        license_name: "Regional",
        chief_examiner: 5,
        chief_examiner_name: "Eva Examiner",
        date: "2026-05-01",
        competition: null,
        event: null,
        event_name: null,
        address: null,
        grade: null,
        grade_value: null,
        passed: true,
        created: "2026-05-01T10:00:00Z",
        ...extra,
    };
}

const PAGE: ExaminationPage = {
    count: 2,
    next: null,
    previous: null,
    results: [
        exam(2, { passed: false, grade_value: "4.50", event: 3, event_name: "Open 2026" }),
        exam(1, { candidate_name: "Anna Muster" }),
    ],
};

const OPTIONS = (extra: Partial<ExaminationOptions> = {}): ExaminationOptions => ({
    can_view: true,
    can_add: false,
    examinable_licenses: [],
    ...extra,
});

function answer(options: ExaminationOptions, extra: Record<string, unknown> = {}) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/examinations/options/") return options;
        if (url.startsWith("/api/examinations/")) return extra.page ?? PAGE;
        if (url.startsWith("/api/events/past/"))
            return {
                count: 1,
                next: null,
                previous: null,
                results: [{ id: 3, name: "Open 2026", start: "2026-05-01T08:00:00Z" }],
            };
        if (url === "/api/licenses/") return [{ id: 1, name: "Regional" }];
        if (url === "/api/referees/")
            return [
                { id: 11, name: "Anna Muster" },
                { id: 5, name: "Eva Examiner" },
            ];
        if (url.startsWith("/api/referees/?") && url.includes("examiner=true"))
            return [{ id: 5, name: "Eva Examiner" }];
        if (url.startsWith("/api/referees/?")) return [{ id: 11, name: "Anna Muster" }];
        if (url.startsWith("/api/profile/")) return { is_staff: extra.staff === true, permissions: [] };
        throw new Error(`Unexpected request ${url}`);
    });
}

beforeEach(() => {
    (getRequest as Mock).mockReset();
    (api.post as Mock).mockReset();
    (api.patch as Mock).mockReset();
});

describe("ExaminationList", () => {
    it("lists the exams with who took them, who examined and the result", async () => {
        answer(OPTIONS());
        const { container } = renderWithProviders(
            <main>
                <ExaminationList />
            </main>,
            { route: "*" },
        );
        const failed = (await screen.findByRole("link", { name: "Open 2026" })).closest("tr")!;
        expect(within(failed).getByText("Failed")).toBeInTheDocument();
        expect(within(failed).getByText("4.50")).toBeInTheDocument();
        expect(within(failed).getByText("Candidate 2")).toBeInTheDocument();
        expect(within(failed).getByText("Eva Examiner")).toBeInTheDocument();
        expect(screen.getByText("Anna Muster")).toBeInTheDocument();
        // Admins who may not record exams get no button.
        expect(screen.queryByRole("link", { name: "New exam" })).not.toBeInTheDocument();
        // The whole row opens the exam: its link covers the row, the event keeps its own link.
        expect(within(failed).getAllByRole("link")[0]).toHaveClass("stretched-link");
        expect(within(failed).getAllByRole("link")[0]).toHaveAttribute("href", "/exams/2");
        expect(failed).toHaveClass("position-relative");
        await expectNoAxeViolations(container);
    });

    it("offers a button to record an exam to those who may", async () => {
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        renderWithProviders(<ExaminationList />, { route: "*" });
        expect(await screen.findByRole("link", { name: "New exam" })).toHaveAttribute("href", "/exams/new");
    });

    it("filters the loaded exams without asking the server", async () => {
        const user = userEvent.setup();
        answer(OPTIONS());
        renderWithProviders(<ExaminationList />, { route: "*" });
        await screen.findByText("Anna Muster");
        await user.selectOptions(screen.getByLabelText("Result"), "failed");
        expect(screen.queryByText("Anna Muster")).not.toBeInTheDocument();
        expect(screen.getByText("Candidate 2")).toBeInTheDocument();
        expect((getRequest as Mock).mock.calls.filter(([url]) => url.startsWith("/api/examinations/?"))).toEqual([]);
    });

    it("asks the server in the background when few loaded exams match, and adds the answer", async () => {
        const user = userEvent.setup();
        const more = { ...PAGE, next: "/api/examinations/?page=2" };
        answer(OPTIONS(), { page: more });
        const base = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) =>
            url === "/api/examinations/?result=failed"
                ? {
                      count: 2,
                      next: null,
                      previous: null,
                      results: [
                          exam(2, { passed: false }),
                          exam(9, { passed: false, candidate_name: "Older One", date: "2020-01-01" }),
                      ],
                  }
                : base(url),
        );
        renderWithProviders(<ExaminationList />, { route: "*" });
        await screen.findByText("Anna Muster");
        await user.selectOptions(screen.getByLabelText("Result"), "failed");
        expect(await screen.findByText("Older One")).toBeInTheDocument();
        expect(screen.getAllByText("Candidate 2")).toHaveLength(1);
    });

    it("loads the next page with the button, which is off with a hint when nothing is left", async () => {
        const user = userEvent.setup();
        const first = { ...PAGE, count: 3, next: "/api/examinations/?page=2" };
        const second = { count: 3, next: null, previous: null, results: [exam(3, { candidate_name: "Third One" })] };
        answer(OPTIONS());
        const base = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) =>
            url === "/api/examinations/" ? first : url === "/api/examinations/?page=2" ? second : base(url),
        );
        renderWithProviders(<ExaminationList />, { route: "*" });
        await screen.findByText("Anna Muster");
        await user.click(screen.getByRole("button", { name: "Load the next 50 examinations" }));
        expect(await screen.findByText("Third One")).toBeInTheDocument();
        const button = screen.getByRole("button", { name: "Load the next 50 examinations" });
        expect(button).toBeDisabled();
        expect(button.parentElement).toHaveAttribute("title", "No further examinations can be loaded.");
    });

    it("says so to those who may not see the exams", async () => {
        answer(OPTIONS({ can_view: false }));
        renderWithProviders(<ExaminationList />, { route: "*" });
        expect(await screen.findByText("You may not see the examinations.")).toBeInTheDocument();
        expect((getRequest as Mock).mock.calls.some(([url]) => url === "/api/examinations/")).toBe(false);
    });
});

describe("ExaminationForm", () => {
    it("sends the exam with a new grade and notes", async () => {
        const user = userEvent.setup();
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        (api.post as Mock).mockResolvedValue({ data: exam(7) });
        renderWithProviders(<ExaminationForm />, {
            route: "*",
            routes: [{ path: "/exams/7", element: <p>Detail page</p> }],
        });
        await screen.findByRole("option", { name: "Regional" });
        await user.type(screen.getByLabelText(/Candidate/), "ann");
        await user.click(within(await screen.findByRole("listbox", { name: "Results" })).getByText("Anna Muster"));
        await user.selectOptions(screen.getByLabelText(/License/), "1");
        // Nothing is searched before three characters were typed.
        await user.type(screen.getByLabelText("Event"), "Op");
        expect(screen.getByText("Type at least 3 characters to search.")).toBeInTheDocument();
        await user.type(screen.getByLabelText("Event"), "en");
        await user.click(await screen.findByRole("option", { name: /Open 2026/ }));
        expect(screen.getByLabelText("Event")).toHaveValue("Open 2026 (1 May 2026)");
        await user.type(screen.getByLabelText("Chief examiner"), "eva");
        await user.click(within(await screen.findByRole("listbox", { name: "Results" })).getByText("Eva Examiner"));
        expect(screen.getByLabelText(/Date/)).toHaveValue("01/05/2026");
        await user.selectOptions(screen.getByLabelText(/Result/), "failed");
        await user.type(screen.getByLabelText(/Grade/), "5.5");
        await user.type(screen.getByLabelText("Note to the candidate"), "Practise");
        await user.click(screen.getByRole("button", { name: "Add examination" }));
        await waitFor(() =>
            expect(api.post as Mock).toHaveBeenCalledWith("/api/examinations/", {
                candidate: 11,
                license: 1,
                chief_examiner: 5,
                date: "2026-05-01",
                event: 3,
                passed: false,
                new_grade: "5.5",
                new_feedback_note: "Practise",
                new_admin_note: "",
            }),
        );
        expect(await screen.findByText("Detail page")).toBeInTheDocument();
    });

    it("shows the server's errors at the fields", async () => {
        const user = userEvent.setup();
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        (api.post as Mock).mockRejectedValue({
            response: { status: 400, data: { new_grade: ["Ensure this value is less than or equal to 10."] } },
            isAxiosError: true,
        });
        renderWithProviders(<ExaminationForm />, { route: "*" });
        await screen.findByRole("option", { name: "Regional" });
        await user.click(screen.getByRole("button", { name: "Add examination" }));
        expect(await screen.findByText("Ensure this value is less than or equal to 10.")).toBeInTheDocument();
    });

    function refuse(days: { id: number; start: string }[]) {
        return {
            response: {
                status: 400,
                data: { code: "attendance_required", detail: "Anna Muster has no confirmed attendance.", days },
            },
            isAxiosError: true,
        };
    }

    async function submitWithGrade(days: { id: number; start: string }[]) {
        const user = userEvent.setup();
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        (api.post as Mock).mockReset();
        (api.post as Mock).mockRejectedValueOnce(refuse(days)).mockResolvedValue({ data: exam(7) });
        const view = renderWithProviders(<ExaminationForm />, {
            route: "*",
            routes: [{ path: "/exams/7", element: <p>Detail page</p> }],
        });
        await screen.findByRole("option", { name: "Regional" });
        await user.type(screen.getByLabelText(/Grade/), "5.5");
        await user.click(screen.getByRole("button", { name: "Add examination" }));
        return { user, ...view };
    }

    const DAYS = [
        { id: 21, start: "2026-05-01T08:00:00Z" },
        { id: 22, start: "2026-05-02T08:00:00Z" },
    ];

    it("asks for the day of attendance and saves it with the grade", async () => {
        const { user } = await submitWithGrade(DAYS);
        const dialog = await screen.findByRole("dialog", { name: "Which day did they attend?" });
        await expectNoAxeViolations(dialog);
        await user.selectOptions(within(dialog).getByLabelText("Day attended"), "22");
        await user.click(within(dialog).getByRole("button", { name: "Confirm attendance and save" }));
        expect(await screen.findByText("Detail page")).toBeInTheDocument();
        expect(api.post as Mock).toHaveBeenLastCalledWith(
            "/api/examinations/",
            expect.objectContaining({ new_grade: "5.5", attended_competition: 22 }),
        );
    });

    it("discards the grade and saves nothing when the question is cancelled", async () => {
        const { user } = await submitWithGrade(DAYS);
        const dialog = await screen.findByRole("dialog");
        await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(screen.getByLabelText(/Grade/)).toHaveValue(null);
        expect(api.post as Mock).toHaveBeenCalledTimes(1);
    });

    it("only shows the refusal to those who may not confirm attendance", async () => {
        await submitWithGrade([]);
        expect(await screen.findByText("Anna Muster has no confirmed attendance.")).toBeInTheDocument();
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });

    it("tells those who may not record exams", async () => {
        answer(OPTIONS());
        renderWithProviders(<ExaminationForm />, { route: "*" });
        expect(await screen.findByText("You may not record examinations.")).toBeInTheDocument();
    });
});

describe("ExaminationForm for a change", () => {
    it("starts from the exam, keeps the candidate and sends only what changed", async () => {
        const user = userEvent.setup();
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        const base = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) =>
            url === "/api/examinations/4/"
                ? exam(4, { candidate: 11, can_edit: true, grade_value: "6.00" })
                : base(url),
        );
        (api.patch as Mock).mockResolvedValue({ data: exam(4) });
        renderWithProviders(<ExaminationForm pk={4} />, {
            route: "*",
            routes: [{ path: "/exams/4", element: <p>Detail page</p> }],
        });
        await screen.findByRole("option", { name: "Regional" });
        expect(screen.getByLabelText(/Candidate/)).toBeDisabled();
        expect(screen.getByLabelText(/Grade/)).toHaveValue(6);
        await user.selectOptions(screen.getByLabelText(/Result/), "failed");
        await user.click(screen.getByRole("button", { name: "Save" }));
        await waitFor(() =>
            expect(api.patch as Mock).toHaveBeenCalledWith("/api/examinations/", {
                id: 4,
                license: 1,
                chief_examiner: 5,
                date: "2026-05-01",
                passed: false,
            }),
        );
        expect(await screen.findByText("Detail page")).toBeInTheDocument();
    });

    it("tells those who may not change the exam", async () => {
        answer(OPTIONS({ can_add: true, examinable_licenses: [1] }));
        const base = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) =>
            url === "/api/examinations/4/" ? exam(4, { can_edit: false }) : base(url),
        );
        renderWithProviders(<ExaminationForm pk={4} />, { route: "*" });
        expect(await screen.findByText("You may not change this examination.")).toBeInTheDocument();
    });
});

describe("ExaminationDetail", () => {
    it("shows the exam and the change log to staff members", async () => {
        answer(OPTIONS(), { staff: true });
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url === "/api/examinations/1/")
                return exam(1, {
                    candidate_name: "Anna Muster",
                    grade_value: "7.50",
                    event: 3,
                    event_name: "Open 2026",
                });
            return { is_staff: true, permissions: ["audit.view_logentry"] };
        });
        const { container } = renderWithProviders(
            <main>
                <ExaminationDetail pk={1} />
            </main>,
            { route: "*", user: 1 },
        );
        expect(await screen.findByText("Anna Muster")).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Edit" })).not.toBeInTheDocument();
        expect(screen.getByRole("heading", { name: "Regional" })).toBeInTheDocument();
        expect(screen.getByRole("heading", { name: "Where it took place" })).toBeInTheDocument();
        expect(screen.getByText("7.50")).toBeInTheDocument();
        await expectNoAxeViolations(container);
        expect(screen.getByText("Eva Examiner")).toBeInTheDocument();
        expect(await screen.findByRole("button", { name: /change log|log/i })).toBeInTheDocument();
    });

    it("says so if the exam is not found", async () => {
        (getRequest as Mock).mockRejectedValue({ response: { status: 404, data: {} }, isAxiosError: true });
        renderWithProviders(<ExaminationDetail pk={9} />, { route: "*" });
        expect(await screen.findByText(/does not exist/)).toBeInTheDocument();
    });
});
