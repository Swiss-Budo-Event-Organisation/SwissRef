import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { ExamType } from "../../../lib/types";
import { FeedbackType } from "../../Feedback/utils/Feedback";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { grade } from "../test/fixtures";
import GradesHistory from "./GradesHistory";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const LICENSES = [
    { id: 1, name: "Regional" },
    { id: 2, name: "National B", parent: 1 },
];

function exam(overrides: Partial<ExamType> = {}): ExamType {
    return { id: 1, candidate: 8, license: 1, date: "2029-05-01", passed: true, ...overrides };
}

function given(overrides: Partial<FeedbackType> = {}): FeedbackType {
    return {
        id: 1,
        competition: 3,
        event: 1,
        event_name: "Swiss Open",
        event_start: "2030-12-01T09:00",
        referee: 8,
        referee_name: "Anna Arm",
        author_name: "Olga Observer",
        mat: 1,
        contest_number: null,
        contest_label: "",
        comment: "",
        score: 6,
        penalty: null,
        positioning: null,
        voice: null,
        gestures: null,
        teamwork: null,
        overall: null,
        created: "2030-12-01T11:00",
        can_edit: false,
        can_delete: false,
        ...overrides,
    };
}

let responses: Record<string, unknown>;

beforeEach(() => {
    vi.clearAllMocks();
    responses = {
        "/api/examinations/user/": [],
        "/api/grades/user/": [],
        "/api/feedback/user/": [],
        "/api/licenses/": LICENSES,
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        const answer = responses[url];
        if (answer instanceof Error) throw answer;
        return answer;
    });
});

function renderHistory() {
    return renderWithProviders(
        <main>
            <h1>Grades and exams</h1>
            <GradesHistory user={8} />
        </main>,
        { routes: [{ path: "/events/:pk", element: <h1>Event page</h1> }] },
    );
}

function section(name: string) {
    return within(screen.getByRole("region", { name }));
}

/** The texts of the entries shown in a section. */
function exams() {
    return section("Examinations")
        .queryAllByRole("button", { name: /^Details of/ })
        .map((b) => b.getAttribute("aria-label"));
}

function grades() {
    return section("Grades")
        .queryAllByRole("listitem")
        .map((item) => within(item).queryByRole("link")?.textContent ?? "Examination");
}

describe("GradesHistory", () => {
    it("says when there are no grades and examinations yet", async () => {
        renderHistory();
        expect(await screen.findByText("No examinations yet.")).toBeInTheDocument();
        expect(await screen.findByText("No grades yet.")).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("shows a loading indicator while they load", () => {
        (getRequest as Mock).mockReturnValue(new Promise(() => {}));
        renderHistory();
        expect(screen.getAllByRole("status")[0]).toHaveTextContent("Loading…");
    });

    it("links each grade to its event and names the exams held outside an event", async () => {
        responses["/api/grades/user/"] = [
            grade(),
            grade({
                id: 6,
                event: null,
                event_name: null,
                event_start: null,
                grade: null,
                entered_by_name: null,
                feedback_note: "Well prepared.",
            }),
        ];
        const { router } = renderHistory();

        // Entered later on the same day, the grade of the exam comes first.
        const [outside, atEvent] = await section("Grades").findAllByRole("listitem");
        expect(atEvent).toHaveTextContent("1 Dec 2030 · Entered by Hanna Head");
        expect(atEvent).toHaveTextContent("Grade 8.50");
        // Nothing to edit without the permission.
        expect(within(atEvent).queryByRole("textbox")).not.toBeInTheDocument();
        expect(within(atEvent).queryByRole("button")).not.toBeInTheDocument();

        expect(within(outside).getByText("Examination")).toBeInTheDocument();
        expect(within(outside).queryByRole("link")).not.toBeInTheDocument();
        // A grade with notes only shows no grade.
        expect(outside).not.toHaveTextContent("Grade");
        expect(outside).toHaveTextContent("Note from the head referee: Well prepared.");
        await expectNoAxeViolations();

        await userEvent.click(within(atEvent).getByRole("link", { name: "Swiss Open" }));
        expect(await screen.findByRole("heading", { name: "Event page" })).toBeInTheDocument();
        expect(router.state.location.pathname).toBe("/events/1");
    });

    it("keeps each date in one piece, so that the name beside it wraps instead", async () => {
        responses["/api/grades/user/"] = [grade()];
        responses["/api/feedback/user/"] = [
            given({ event: 2, event_name: "Bern Cup", event_start: "2029-11-03T09:00" }),
        ];
        responses["/api/examinations/user/"] = [exam()];
        renderHistory();

        const dates = [
            await section("Grades").findByText("1 Dec 2030"),
            section("Grades").getByText("3 Nov 2029"),
            await section("Examinations").findByText("(1 May 2029)"),
        ];
        await userEvent.click(section("Grades").getByRole("button", { name: /Contest feedback/ }));
        dates.push(section("Grades").getByText(/^1 Dec 2030, /));

        for (const date of dates) expect(date).toHaveClass("text-nowrap");
    });

    it("shows the notes read only, the personal note next to the note from the head referee", async () => {
        responses["/api/grades/user/"] = [
            grade({
                feedback_note: "Clear signals.",
                personal_note: "Watch the corners",
                can_edit_personal_note: true,
            }),
        ];
        renderHistory();
        const [item] = await section("Grades").findAllByRole("listitem");
        expect(item).toHaveTextContent("Note from the head referee: Clear signals.");
        expect(item).toHaveTextContent("Your personal note: Watch the corners");
        expect(within(item).queryByRole("textbox")).not.toBeInTheDocument();
        expect(within(item).getByRole("button", { name: "Edit personal note for Swiss Open" })).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("edits the personal note in a modal", async () => {
        responses["/api/grades/user/"] = [grade({ id: 4, personal_note: "Watch", can_edit_personal_note: true })];
        (api.patch as Mock).mockResolvedValue({ data: grade({ id: 4, personal_note: "Watch the corners" }) });
        const user = userEvent.setup();
        renderHistory();
        await user.click(await screen.findByRole("button", { name: "Edit personal note for Swiss Open" }));

        const dialog = within(await screen.findByRole("dialog", { name: "Personal note for Swiss Open" }));
        const note = dialog.getByLabelText("Personal note");
        expect(note).toHaveValue("Watch");
        expect(dialog.getByRole("button", { name: "Save" })).toBeDisabled();
        await user.type(note, " the corners");
        await user.click(dialog.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/grades/user/4/", { personal_note: "Watch the corners" });
        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });

    it("adds a personal note to a grade without one", async () => {
        responses["/api/grades/user/"] = [grade({ id: 4, personal_note: "", can_edit_personal_note: true })];
        (api.patch as Mock).mockResolvedValue({ data: grade({ id: 4, personal_note: "Good day" }) });
        const user = userEvent.setup();
        renderHistory();
        const [item] = await section("Grades").findAllByRole("listitem");
        expect(item).not.toHaveTextContent("Your personal note");
        await user.click(within(item).getByRole("button", { name: "Add personal note for Swiss Open" }));
        const dialog = within(await screen.findByRole("dialog"));
        await user.type(dialog.getByLabelText("Personal note"), "Good day");
        await user.click(dialog.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/grades/user/4/", { personal_note: "Good day" });
    });

    it("keeps the personal note when the modal is cancelled", async () => {
        responses["/api/grades/user/"] = [grade({ id: 4, personal_note: "Watch", can_edit_personal_note: true })];
        const user = userEvent.setup();
        renderHistory();
        await user.click(await screen.findByRole("button", { name: "Edit personal note for Swiss Open" }));
        const dialog = within(await screen.findByRole("dialog"));
        await user.type(dialog.getByLabelText("Personal note"), " more");
        await user.click(dialog.getByRole("button", { name: "Cancel" }));

        await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        expect(api.patch).not.toHaveBeenCalled();
        expect(section("Grades").getByRole("listitem")).toHaveTextContent("Your personal note: Watch");
    });

    it("shows the error in the modal when the personal note could not be saved", async () => {
        responses["/api/grades/user/"] = [grade({ id: 4, personal_note: "", can_edit_personal_note: true })];
        (api.patch as Mock).mockRejectedValue(new Error("Network Error"));
        const user = userEvent.setup();
        renderHistory();
        await user.click(await screen.findByRole("button", { name: "Add personal note for Swiss Open" }));
        const dialog = within(await screen.findByRole("dialog"));
        await user.type(dialog.getByLabelText("Personal note"), "Good day");
        await user.click(dialog.getByRole("button", { name: "Save" }));
        expect(await dialog.findByRole("alert")).toHaveTextContent("Personal note could not be saved.");
        expect(screen.getByRole("dialog")).toBeInTheDocument();
    });

    it("offers to load them again when they could not be loaded", async () => {
        responses["/api/grades/user/"] = new Error("Network Error");
        responses["/api/examinations/user/"] = new Error("Network Error");
        const user = userEvent.setup();
        renderHistory();
        expect(await screen.findByText("Your grades could not be loaded.")).toBeInTheDocument();
        expect(await screen.findByText("Your examinations could not be loaded.")).toBeInTheDocument();

        responses["/api/grades/user/"] = [grade()];
        responses["/api/examinations/user/"] = [exam()];
        for (const button of screen.getAllByRole("button", { name: "Try again" })) await user.click(button);
        expect(await screen.findByRole("link", { name: "Swiss Open" })).toBeInTheDocument();
        expect(await screen.findByRole("button", { name: "Details of Regional (1 May 2029)" })).toBeInTheDocument();
        expect(screen.queryByText("Your grades could not be loaded.")).not.toBeInTheDocument();
    });

    describe("filter", () => {
        beforeEach(() => {
            responses["/api/examinations/user/"] = [
                exam({ id: 1, license: 1, date: "2029-05-01" }),
                exam({ id: 2, license: 2, date: "2031-03-02", passed: false, feedback_note: "Work on the timing." }),
            ];
            responses["/api/grades/user/"] = [
                grade({ id: 5, event_name: "Swiss Open", event_start: "2030-12-01T09:00" }),
                grade({
                    id: 6,
                    event: 2,
                    event_name: "Zürich Cup",
                    event_start: "2031-02-10T09:00",
                    feedback_note: "Clear signals.",
                }),
            ];
        });

        it("shows the latest first, with the number shown", async () => {
            renderHistory();
            await section("Grades").findAllByRole("listitem");
            await section("Examinations").findAllByRole("button", { name: /^Details of/ });
            expect(exams()).toEqual(["Details of National B (2 Mar 2031)", "Details of Regional (1 May 2029)"]);
            expect(grades()).toEqual(["Zürich Cup", "Swiss Open"]);
            expect(screen.getByRole("region", { name: "Grades" })).toHaveTextContent("2 of 2");
        });

        it("searches the event, the license and the notes, ignoring accents", async () => {
            const user = userEvent.setup();
            renderHistory();
            await section("Grades").findAllByRole("listitem");
            const search = screen.getByRole("searchbox", { name: "Search" });

            await user.type(search, "zurich");
            expect(grades()).toEqual(["Zürich Cup"]);
            expect(screen.getByRole("region", { name: "Grades" })).toHaveTextContent("1 of 2");
            expect(section("Examinations").getByText("Nothing matches the filter.")).toBeInTheDocument();

            await user.clear(search);
            await user.type(search, "national");
            expect(exams()).toEqual(["Details of National B (2 Mar 2031)"]);
            expect(section("Grades").getByText("Nothing matches the filter.")).toBeInTheDocument();

            await user.clear(search);
            await user.type(search, "timing");
            expect(exams()).toEqual(["Details of National B (2 Mar 2031)"]);
            await user.clear(search);
            await user.type(search, "signals");
            expect(grades()).toEqual(["Zürich Cup"]);
        });

        it("shows one kind and one year, and resets the filter", async () => {
            const user = userEvent.setup();
            renderHistory();
            await section("Grades").findAllByRole("listitem");
            expect(screen.queryByRole("button", { name: "Reset filter" })).not.toBeInTheDocument();

            await user.selectOptions(screen.getByLabelText("Show"), "Examinations only");
            expect(screen.queryByRole("region", { name: "Grades" })).not.toBeInTheDocument();
            expect(exams()).toHaveLength(2);

            await user.selectOptions(screen.getByLabelText("Show"), "Grades only");
            expect(screen.queryByRole("region", { name: "Examinations" })).not.toBeInTheDocument();

            const year = screen.getByLabelText("Year");
            expect(
                within(year)
                    .getAllByRole("option")
                    .map((o) => o.textContent),
            ).toEqual(["Any year", "2031", "2030", "2029"]);
            await user.selectOptions(year, "2030");
            expect(grades()).toEqual(["Swiss Open"]);
            await expectNoAxeViolations();

            await user.click(screen.getByRole("button", { name: "Reset filter" }));
            expect(grades()).toEqual(["Zürich Cup", "Swiss Open"]);
            expect(exams()).toHaveLength(2);
            expect(screen.getByLabelText("Year")).toHaveValue("");
        });
    });

    describe("contest feedback", () => {
        beforeEach(() => {
            responses["/api/grades/user/"] = [grade()];
            responses["/api/feedback/user/"] = [
                given({ id: 1, comment: "Calm and clear." }),
                given({ id: 2, contest_number: 12 }),
                given({ id: 3, event: 2, event_name: "Bern Cup", event_start: "2029-03-04T09:00" }),
            ];
        });

        async function entries() {
            return (await section("Grades").findAllByRole("link")).map((link) => link.closest("li")!);
        }

        it("shows it under the grade of its event, closed until opened", async () => {
            renderHistory();
            const [atGraded] = await entries();
            expect(atGraded).toHaveTextContent("Swiss Open");
            expect(atGraded).toHaveTextContent("Grade 8.50");
            expect(atGraded).not.toHaveTextContent("Calm and clear.");
            expect(atGraded).not.toHaveTextContent("No grade given");

            const toggle = within(atGraded).getByRole("button", { name: /^Contest feedback \(2\) ?for Swiss Open$/ });
            expect(toggle).toHaveAttribute("aria-expanded", "false");
            await userEvent.click(toggle);

            expect(toggle).toHaveAttribute("aria-expanded", "true");
            expect(atGraded).toHaveTextContent("Calm and clear.");
            expect(atGraded).toHaveTextContent("Contest number 12");
            await expectNoAxeViolations();
        });

        it("shows an event without a grade as such", async () => {
            renderHistory();
            const [, ungraded] = await entries();
            expect(ungraded).toHaveTextContent("Bern Cup 4 Mar 2029No grade given");
            expect(ungraded).not.toHaveTextContent("8.50");
            expect(
                within(ungraded).getByRole("button", { name: /^Contest feedback \(1\) ?for Bern Cup$/ }),
            ).toBeInTheDocument();
            expect(section("Grades").getByText("2 of 2")).toBeInTheDocument();
        });

        it("does not say there are no grades when there is only feedback", async () => {
            responses["/api/grades/user/"] = [];
            renderHistory();
            expect(await entries()).toHaveLength(2);
            expect(screen.queryByText("No grades yet.")).not.toBeInTheDocument();
        });

        it("searches the feedback and filters it by year and kind", async () => {
            const user = userEvent.setup();
            renderHistory();
            await entries();

            await user.type(screen.getByLabelText("Search"), "calm");
            expect(grades()).toEqual(["Swiss Open"]);
            await user.clear(screen.getByLabelText("Search"));
            await user.selectOptions(screen.getByLabelText("Year"), "2029");
            expect(grades()).toEqual(["Bern Cup"]);
            await user.selectOptions(screen.getByLabelText("Show"), "exams");
            expect(screen.queryByRole("button", { name: /Contest feedback/ })).not.toBeInTheDocument();
        });

        it("keeps the grades and offers to try again when it could not be loaded", async () => {
            responses["/api/feedback/user/"] = new Error("Network Error");
            renderHistory();
            expect(await screen.findByText("The contest feedback could not be loaded.")).toBeInTheDocument();
            expect(grades()).toEqual(["Swiss Open"]);

            responses["/api/feedback/user/"] = [given()];
            await userEvent.click(screen.getByRole("button", { name: "Try again" }));
            expect(await screen.findByRole("button", { name: /^Contest feedback \(1\)/ })).toBeInTheDocument();
        });
    });
});
