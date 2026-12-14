import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { grade } from "../test/fixtures";
import { GradeType } from "../utils/Grades";
import ShowGrade from "./ShowGrade";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

async function openGrade(value: GradeType) {
    const user = userEvent.setup();
    renderWithProviders(
        <main>
            <ShowGrade grade={value} title="Swiss Open" />
        </main>,
        { toasts: true },
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show the grade" }));
    return { user, dialog: within(await screen.findByRole("dialog", { name: "Grade for Swiss Open" })) };
}

describe("ShowGrade", () => {
    beforeEach(() => vi.clearAllMocks());

    it("shows the grade with the notes the user may read", async () => {
        const { dialog } = await openGrade(
            grade({
                feedback_note: "Clear signals.",
                admin_note: "Ready for National B.",
                examinations: [
                    { id: 1, license: 2, license_name: "National B", date: "2030-12-01", passed: true },
                    { id: 2, license: 3, license_name: "National A", date: "2030-12-01", passed: false },
                ],
            }),
        );
        expect(dialog.getByText("8.50", { selector: "strong" })).toBeInTheDocument();
        expect(dialog.getByText("Entered by Hanna Head")).toBeInTheDocument();
        expect(dialog.getByText("Counts for the exams: National B, National A")).toBeInTheDocument();
        expect(dialog.getByText("Clear signals.")).toBeInTheDocument();
        expect(dialog.getByText("Administrative note:").parentElement).toHaveTextContent(
            "Administrative note: Ready for National B.",
        );
        // Read only without the permission.
        expect(dialog.queryByRole("textbox")).not.toBeInTheDocument();
        expect(dialog.queryByRole("button", { name: /note/ })).not.toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("shows a grade with notes only", async () => {
        const { dialog } = await openGrade(grade({ grade: null, entered_by_name: null }));
        // No grade to show.
        expect(dialog.queryByText("Grade")).not.toBeInTheDocument();
        expect(dialog.queryByText(/Entered by/)).not.toBeInTheDocument();
        expect(dialog.queryByText(/Note from the head referee/)).not.toBeInTheDocument();
    });

    it("edits the personal note in its own modal and returns to the grade", async () => {
        (api.patch as Mock).mockResolvedValue({ data: grade({ personal_note: "Watch the corners" }) });
        const { user, dialog } = await openGrade(grade({ personal_note: "", can_edit_personal_note: true }));
        expect(dialog.queryByRole("textbox")).not.toBeInTheDocument();
        await user.click(dialog.getByRole("button", { name: "Add personal note for Swiss Open" }));

        const edit = within(await screen.findByRole("dialog", { name: "Personal note for Swiss Open" }));
        const note = edit.getByLabelText("Personal note");
        expect(note).toHaveAccessibleDescription("Only you can see it.");
        await user.type(note, "Watch the corners");
        await user.click(edit.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/grades/user/5/", { personal_note: "Watch the corners" });
        expect(await screen.findByText("Personal note saved.")).toBeInTheDocument();
        expect(await screen.findByRole("dialog", { name: "Grade for Swiss Open" })).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("closes", async () => {
        const { user, dialog } = await openGrade(grade());
        await user.click(dialog.getAllByRole("button", { name: "Close" }).slice(-1)[0]);
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(screen.getByRole("button", { name: "Show the grade" })).toBeInTheDocument();
    });
});
