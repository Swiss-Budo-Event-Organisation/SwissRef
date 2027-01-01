import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { chooseOption, renderWithProviders } from "../../../test/utils";
import { grade, sample } from "../test/fixtures";
import { AttendanceOverviewType } from "../utils/Grades";
import AttendanceStep from "./AttendanceStep";
import GradesStep from "./GradesStep";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

let data: AttendanceOverviewType;

beforeEach(() => {
    data = sample();
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url.startsWith("/api/feedback/?")) return { count: 0, results: [] };
        if (url === "/api/competition/3/attendance/") return data;
        if (url === "/api/referees/") return [{ id: 20, user: 30, name: "Dora Dan" }];
        if (url === "/api/licenses/") return [{ id: 2, name: "Regional" }];
        throw new Error(`Unexpected request ${url}`);
    });
    (api.put as Mock).mockReset();
    (api.post as Mock).mockReset();
});

function renderAt(path: string) {
    // Both steps, as the attendance step leads to the grades.
    return renderWithProviders(
        <main>
            <AttendanceStep pk={3} />
        </main>,
        {
            path,
            route: "/competitions/3/attendance",
            routes: [
                {
                    path: "/competitions/3/attendance/grades",
                    element: (
                        <main>
                            <GradesStep pk={3} />
                        </main>
                    ),
                },
            ],
        },
    );
}

describe("attendance step", () => {
    it("has no accessibility violations", async () => {
        const { container } = renderAt("/competitions/3/attendance");
        await screen.findByRole("combobox", { name: "Attendance of Anna Arm" });
        await expectNoAxeViolations(container);
    });

    it("marks all as attended, adds a referee and continues to the grades", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockResolvedValue({ data: sample("attended") });
        const { router } = renderAt("/competitions/3/attendance");
        await user.click(await screen.findByRole("button", { name: /Mark all as attended/ }));
        expect(screen.getByRole("combobox", { name: "Attendance of Eva Exam" })).toHaveValue("attended");
        await user.selectOptions(screen.getByRole("combobox", { name: "Attendance of Hanna Head" }), "Cancelled");

        await chooseOption(user, "Add a referee who was not invited", "Dora Dan");
        await user.click(screen.getByRole("button", { name: "Add as attended" }));
        expect(screen.getByRole("row", { name: /Dora Dan/ })).toBeInTheDocument();

        await user.click(screen.getByRole("button", { name: "Save and continue to grades" }));
        await waitFor(() => expect(api.put).toHaveBeenCalled());
        expect((api.put as Mock).mock.calls[0]).toEqual([
            "/api/competition/3/attendance/",
            {
                referees: [
                    { application: 11, attendance: "attended" },
                    { application: 12, attendance: "attended" },
                    { application: 10, attendance: "cancelled" },
                ],
                add: [20],
            },
        ]);
        await waitFor(() => expect(router.state.location.pathname).toBe("/competitions/3/attendance/grades"));
    });

    it("offers only attended, no show and cancelled", async () => {
        const user = userEvent.setup();
        renderAt("/competitions/3/attendance");
        const select = await screen.findByRole("combobox", { name: "Attendance of Anna Arm" });
        const choices = within(select)
            .getAllByRole("option")
            .filter((o) => !(o as HTMLOptionElement).disabled)
            .map((o) => o.textContent);
        expect(choices).toEqual(["Attended", "No show", "Cancelled"]);
        await user.selectOptions(select, "No show");
        expect(select).toHaveValue("no_show");
    });

    it("needs a choice for everyone before saving", async () => {
        const user = userEvent.setup();
        renderAt("/competitions/3/attendance");
        await user.selectOptions(await screen.findByRole("combobox", { name: "Attendance of Anna Arm" }), "Attended");
        await user.click(screen.getByRole("button", { name: "Save and continue to grades" }));
        expect(await screen.findByRole("alert")).toHaveTextContent("Choose the attendance of Eva Exam, Hanna Head.");
        expect(api.put).not.toHaveBeenCalled();
    });
});

describe("grades step", () => {
    beforeEach(() => {
        data = sample("attended");
    });

    it("has no accessibility violations", async () => {
        const { container } = renderAt("/competitions/3/attendance/grades");
        await screen.findByRole("heading", { name: "Exam candidates" });
        await expectNoAxeViolations(container);
    });

    it("warns when the licenses could not be loaded", async () => {
        const original = (getRequest as Mock).getMockImplementation()!;
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url.startsWith("/api/feedback/?")) return { count: 0, results: [] };
            if (url === "/api/licenses/") throw new Error("Network error");
            return original(url);
        });
        renderAt("/competitions/3/attendance/grades");
        expect(await screen.findByText(/The licenses could not be loaded/)).toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });

    it("lists exam candidates apart and tabs through the fields and the notes", async () => {
        const user = userEvent.setup();
        renderAt("/competitions/3/attendance/grades");
        const referees = within(await screen.findByRole("region", { name: "Referees" }));
        const candidates = within(screen.getByRole("region", { name: "Exam candidates" }));
        expect(referees.getByText("Anna Arm")).toBeInTheDocument();
        expect(referees.getByText(/You can't grade yourself/)).toBeInTheDocument();
        expect(candidates.getByText("Eva Exam")).toBeInTheDocument();

        await user.click(screen.getByLabelText("Grade of Anna Arm"));
        // The notes are reached with the keyboard as well (WCAG 2.1.1).
        await user.tab();
        expect(screen.getByRole("button", { name: "Notes for Anna Arm" })).toHaveFocus();
        // The next row only has its notes, the user can't grade themselves.
        await user.tab();
        expect(document.activeElement).toHaveAccessibleName(/^Notes for/);
        await user.tab();
        expect(screen.getByLabelText("Grade of Eva Exam")).toHaveFocus();
        await user.tab();
        expect(screen.getByLabelText("Exam result of Eva Exam")).toHaveFocus();
    });

    it("saves grades, the exam result and notes from the modal", async () => {
        const user = userEvent.setup();
        (api.post as Mock).mockResolvedValue({ data });
        renderAt("/competitions/3/attendance/grades");
        await user.type(await screen.findByLabelText("Grade of Anna Arm"), "8.75");
        await user.keyboard("{Alt>}n{/Alt}");
        const dialog = await screen.findByRole("dialog", { name: "Notes for Anna Arm" });
        await user.type(within(dialog).getByLabelText("Note to Anna Arm"), "Well done");
        await user.click(within(dialog).getByRole("button", { name: "Apply" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());

        await user.type(screen.getByLabelText("Grade of Eva Exam"), "7");
        await user.selectOptions(screen.getByLabelText("Exam result of Eva Exam"), "Passed");
        await user.click(screen.getByRole("button", { name: "Save grades" }));

        await waitFor(() => expect(api.post).toHaveBeenCalled());
        const [url, payload] = (api.post as Mock).mock.calls[0];
        expect(url).toBe("/api/grades/");
        expect(payload.competition).toBe(3);
        expect(payload.referees).toEqual([
            { application: 11, grade: "8.75", feedback_note: "Well done", admin_note: "" },
            {
                application: 12,
                grade: "7",
                feedback_note: "",
                admin_note: "",
                exam: { license: 2, passed: true },
            },
            { application: 10, admin_note: "" },
        ]);
    });

    it("asks for the exam result and valid grades before saving", async () => {
        const user = userEvent.setup();
        renderAt("/competitions/3/attendance/grades");
        await user.type(await screen.findByLabelText("Grade of Anna Arm"), "11");
        expect(screen.getByText("Enter a grade from 1 to 10.")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Save grades" }));
        const alert = await screen.findByRole("alert");
        expect(alert).toHaveTextContent("Correct the grades");
        expect(alert).toHaveTextContent("Enter the exam result of Eva Exam.");
        expect(api.put).not.toHaveBeenCalled();
    });

    it("sends back to the attendance while nobody attended", async () => {
        data = sample();
        renderAt("/competitions/3/attendance/grades");
        expect(await screen.findByRole("link", { name: "Confirm the attendance first." })).toBeInTheDocument();
    });
});

describe("leaving a step with changes", () => {
    it("offers to save and open the grades", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockResolvedValue({ data: sample("attended") });
        const { router } = renderAt("/competitions/3/attendance");
        await user.click(await screen.findByRole("button", { name: /Mark all as attended/ }));
        await user.click(screen.getByRole("link", { name: "2. Grades" }));

        const dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Save and open grades" }));
        await waitFor(() => expect(router.state.location.pathname).toBe("/competitions/3/attendance/grades"));
        expect(api.put).toHaveBeenCalledWith("/api/competition/3/attendance/", expect.anything());
    });

    it("stays when saving fails", async () => {
        const user = userEvent.setup();
        (api.put as Mock).mockRejectedValue(new Error("offline"));
        const { router } = renderAt("/competitions/3/attendance");
        await user.click(await screen.findByRole("button", { name: /Mark all as attended/ }));
        await user.click(screen.getByRole("link", { name: "2. Grades" }));
        const dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Save and open grades" }));
        expect(await screen.findByRole("alert")).toHaveTextContent("The attendance could not be saved.");
        expect(router.state.location.pathname).toBe("/competitions/3/attendance");
    });

    it("still discards on request", async () => {
        const user = userEvent.setup();
        const { router } = renderAt("/competitions/3/attendance");
        await user.click(await screen.findByRole("button", { name: /Mark all as attended/ }));
        await user.click(screen.getByRole("link", { name: "2. Grades" }));
        const dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        await user.click(within(dialog).getByRole("button", { name: "Discard changes" }));
        await waitFor(() => expect(router.state.location.pathname).toBe("/competitions/3/attendance/grades"));
        expect(api.put).not.toHaveBeenCalled();
    });

    it("offers to save the grades before going back", async () => {
        const user = userEvent.setup();
        data = sample("attended");
        renderAt("/competitions/3/attendance/grades");
        await user.type(await screen.findByLabelText("Grade of Anna Arm"), "8");
        await user.click(screen.getByRole("link", { name: "1. Attendance" }));
        const dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        expect(within(dialog).getByRole("button", { name: "Save and open attendance" })).toBeInTheDocument();
    });
});

describe("exam results for non-examiners", () => {
    it("shows the result read only", async () => {
        data = sample("attended");
        data.examinable_licenses = [];
        renderAt("/competitions/3/attendance/grades");
        const candidates = within(await screen.findByRole("region", { name: "Exam candidates" }));
        expect(candidates.queryByLabelText("Exam result of Eva Exam")).not.toBeInTheDocument();
        // The license names load on their own, so the text names the license once they are there.
        expect(await candidates.findByText(/Only examiners of Regional can/)).toBeInTheDocument();
    });
});

describe("notes of exam candidates", () => {
    it("are those of the grade, besides the license", async () => {
        const user = userEvent.setup();
        data = sample("attended");
        renderAt("/competitions/3/attendance/grades");
        await user.click(await screen.findByRole("button", { name: "Notes for Eva Exam" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Notes for Eva Exam" }));
        expect(dialog.getByLabelText("Note to Eva Exam")).toBeInTheDocument();
        expect(dialog.getByLabelText("Administrative note")).toBeInTheDocument();
        expect(dialog.getByLabelText("License")).toBeInTheDocument();
        expect(dialog.queryByLabelText("Note to the candidate")).not.toBeInTheDocument();
        expect(dialog.queryByLabelText("Internal note")).not.toBeInTheDocument();
    });
});

describe("grades recorded more than four weeks ago", () => {
    it("are read only, without the administrative note", async () => {
        const user = userEvent.setup();
        data = sample("attended");
        data.referees[0] = { ...data.referees[0], can_grade: false, locked: true, grade: grade({ grade: "8.00" }) };
        renderAt("/competitions/3/attendance/grades");
        expect(await screen.findByText("(read only: recorded more than four weeks ago)")).toBeInTheDocument();
        expect(screen.queryByLabelText("Grade of Anna Arm")).not.toBeInTheDocument();
        expect(screen.getByLabelText("Grade of Eva Exam")).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Notes for Anna Arm" }));
        const dialog = within(await screen.findByRole("dialog", { name: "Notes for Anna Arm" }));
        expect(dialog.queryByLabelText("Administrative note")).not.toBeInTheDocument();
        expect(dialog.queryByLabelText("Note to Anna Arm")).not.toBeInTheDocument();
    });
});

describe("observers", () => {
    beforeEach(() => {
        data = { ...sample("attended"), can_confirm_attendance: false, can_edit_admin_note: false };
    });

    it("go straight to the grades, without the attendance step", async () => {
        renderAt("/competitions/3/attendance");
        expect(await screen.findByRole("heading", { name: "Exam candidates" })).toBeInTheDocument();
        expect(screen.queryByRole("navigation", { name: "Steps" })).not.toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Back to attendance" })).not.toBeInTheDocument();
    });

    it("wait for the attendance while nobody attended", async () => {
        data = { ...sample(), can_confirm_attendance: false };
        renderAt("/competitions/3/attendance/grades");
        expect(await screen.findByText(/The head referee or an admin confirms it first\./)).toBeInTheDocument();
        expect(screen.queryByRole("link", { name: "Confirm the attendance first." })).not.toBeInTheDocument();
    });
});

describe("head referees who may not grade", () => {
    beforeEach(() => {
        data = { ...sample("attended"), can_enter_grades: false };
    });

    it("are sent back from the grades to the attendance", async () => {
        renderAt("/competitions/3/attendance/grades");
        expect(await screen.findByRole("combobox", { name: "Attendance of Anna Arm" })).toBeInTheDocument();
        expect(screen.queryByText("You can't grade yourself.")).not.toBeInTheDocument();
    });

    it("only save the attendance and see no grades step", async () => {
        renderAt("/competitions/3/attendance");
        await screen.findByRole("combobox", { name: "Attendance of Anna Arm" });
        expect(screen.queryByRole("link", { name: /Grades/ })).not.toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Save" })).toBeInTheDocument();
    });
});
