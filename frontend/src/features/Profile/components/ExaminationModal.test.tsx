import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import ExaminationItem from "../../Grades/components/ExaminationItem";
import { grade } from "../../Grades/test/fixtures";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const exams = [
    {
        id: 1,
        candidate: 3,
        license: 10,
        chief_examiner: 7,
        date: "2024-05-01",
        address: 5,
        grade: 4,
        grade_value: "5.50",
        passed: true,
        // Never sent to the candidate, but not shown either.
        admin_note: "Committee only",
        feedback_note: "Well done",
    },
    {
        id: 2,
        candidate: 3,
        license: 11,
        date: "2025-03-02",
        passed: false,
        admin_note: "Hidden remark",
    },
];

/** The grade linked to the first exam, given at the Swiss Open. */
const linkedGrade = grade({
    id: 4,
    referee: 3,
    referee_name: "Carla Candidate",
    grade: "5.50",
    feedback_note: "Well done",
    personal_note: "Watch the corners",
    can_edit_personal_note: true,
    examinations: [{ id: 1, license: 10, license_name: "Regional", date: "2024-05-01", passed: true }],
});

let responses: Record<string, unknown>;
const baseResponses: Record<string, unknown> = {
    "/api/licenses/": [
        { id: 10, name: "Regional", parent: null },
        { id: 11, name: "National", parent: 10 },
    ],
    "/api/referees/": [{ id: 7, name: "Anna Examiner" }],
    "/api/address/5/": { street: "Hauptstrasse", house_number: "1", area_code: "3000", city: "Bern", country: "CH" },
    "/api/grades/user/": [linkedGrade],
};

function renderCard() {
    return renderWithProviders(
        <main>
            {exams.map((exam) => (
                <ExaminationItem key={exam.id} exam={exam} />
            ))}
        </main>,
    );
}

describe("ExaminationModal", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        responses = { ...baseResponses };
        (getRequest as Mock).mockImplementation(async (url: string) => {
            if (url in responses) return responses[url];
            throw new Error(`unexpected ${url}`);
        });
    });

    it("shows what the candidate may see of an exam", async () => {
        const user = userEvent.setup();
        renderCard();
        const buttons = await screen.findAllByRole("button", { name: /details/i });
        expect(buttons).toHaveLength(2);
        // The examiner, address and grade are only loaded once a modal is opened.
        expect(getRequest).not.toHaveBeenCalledWith("/api/referees/", expect.anything());
        expect(getRequest).not.toHaveBeenCalledWith("/api/grades/user/", expect.anything());

        await user.click(buttons[0]);
        const dialog = await screen.findByRole("dialog", { name: "Regional" });
        expect(within(dialog).getByText("1 May 2024")).toBeInTheDocument();
        expect(await within(dialog).findByText("Anna Examiner")).toBeInTheDocument();
        expect(await within(dialog).findByText("Hauptstrasse 1, 3000 Bern, CH")).toBeInTheDocument();
        expect(within(dialog).getByText(/passed/i)).toBeInTheDocument();
        expect(within(dialog).queryByText("Committee only")).not.toBeInTheDocument();

        // The linked grade, laid out as in the other grade lists.
        const linked = within(await within(dialog).findByRole("region", { name: "Linked grade" }));
        expect(linked.getByRole("link", { name: "Swiss Open" })).toHaveAttribute("href", "/events/1");
        expect(linked.getByText("1 Dec 2030").parentElement).toHaveTextContent("1 Dec 2030 · Entered by Hanna Head");
        expect(linked.getByText("5.50")).toBeInTheDocument();
        expect(linked.getByText("Counts for the exam: Regional")).toBeInTheDocument();
        expect(linked.getByText("Well done")).toBeInTheDocument();
        expect(linked.getByText("Watch the corners")).toBeInTheDocument();
        // Shown once, in the grade, not again as rows of the exam.
        expect(within(dialog).getAllByText("5.50")).toHaveLength(1);
        expect(within(dialog).getAllByText("Well done")).toHaveLength(1);
        await expectNoAxeViolations();

        await user.click(within(dialog).getByText("Close", { selector: "button" }));
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });

    it("shows a failed exam without examiner or address", async () => {
        const user = userEvent.setup();
        renderCard();
        const buttons = await screen.findAllByRole("button", { name: /details/i });
        await user.click(buttons[1]);
        const dialog = await screen.findByRole("dialog", { name: "National" });
        expect(within(dialog).getByText(/failed/i)).toBeInTheDocument();
        expect(within(dialog).queryByText("Hidden remark")).not.toBeInTheDocument();
        expect(within(dialog).queryByText("Note")).not.toBeInTheDocument();
        expect(within(dialog).queryByRole("region", { name: "Linked grade" })).not.toBeInTheDocument();
        // Without a linked grade, the grades are not loaded.
        expect(getRequest).not.toHaveBeenCalledWith("/api/grades/user/", expect.anything());
    });

    it("shows the grade of the exam when the linked grade is not in the user's grades", async () => {
        responses["/api/grades/user/"] = [];
        const user = userEvent.setup();
        renderCard();
        const buttons = await screen.findAllByRole("button", { name: /details/i });
        await user.click(buttons[0]);
        const dialog = await screen.findByRole("dialog", { name: "Regional" });
        await waitFor(() => expect(getRequest).toHaveBeenCalledWith("/api/grades/user/", expect.anything()));
        expect(within(dialog).getByText("5.50")).toBeInTheDocument();
        expect(within(dialog).getByText("Well done")).toBeInTheDocument();
        expect(within(dialog).queryByRole("region", { name: "Linked grade" })).not.toBeInTheDocument();
    });

    it("edits the personal note of the linked grade and returns to the exam", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { ...linkedGrade, personal_note: "Watch the corners, too" } });
        const user = userEvent.setup();
        renderCard();
        const buttons = await screen.findAllByRole("button", { name: /details/i });
        await user.click(buttons[0]);
        const dialog = await screen.findByRole("dialog", { name: "Regional" });
        await user.click(await within(dialog).findByRole("button", { name: "Edit personal note for Swiss Open" }));

        const noteDialog = within(await screen.findByRole("dialog", { name: "Personal note for Swiss Open" }));
        await user.type(noteDialog.getByLabelText("Personal note"), ", too");
        await user.click(noteDialog.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/grades/user/4/", { personal_note: "Watch the corners, too" });
        expect(await screen.findByRole("dialog", { name: "Regional" })).toBeInTheDocument();
    });
});
