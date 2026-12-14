import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import EventGrades from "./EventGrades";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const URL = "/api/grades/public/?event=1&page_size=200";

function publicGrade(overrides = {}) {
    return {
        id: 5,
        event: 1,
        event_name: "Swiss Open",
        event_start: "2030-12-01T09:00",
        referee: 8,
        referee_name: "Anna Arm",
        grade: "8.50",
        ...overrides,
    };
}

function renderGrades() {
    return renderWithProviders(
        <main>
            <EventGrades event={1} />
        </main>,
        { toasts: true },
    );
}

function answer(results: unknown) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url !== URL) throw new Error(`Unexpected request ${url}`);
        if (results instanceof Error) throw results;
        return { count: 0, next: null, previous: null, results };
    });
}

describe("EventGrades", () => {
    beforeEach(() => vi.clearAllMocks());

    it("shows a loading indicator until the grades are there", async () => {
        let resolve: (value: unknown) => void = () => {};
        (getRequest as Mock).mockReturnValue(new Promise((done) => (resolve = done)));
        renderGrades();
        expect(screen.getByRole("status")).toHaveTextContent("Loading…");
        resolve({ results: [publicGrade()] });
        expect(await screen.findByRole("heading", { level: 2, name: "Grades" })).toBeInTheDocument();
        expect(screen.queryByRole("status")).not.toBeInTheDocument();
    });

    it("shows nothing before there are grades", async () => {
        answer([]);
        const { container } = renderGrades();
        await waitFor(() => expect(getRequest).toHaveBeenCalled());
        await waitFor(() => expect(screen.queryByRole("status")).not.toBeInTheDocument());
        expect(container.querySelector("main")).toBeEmptyDOMElement();
    });

    it("lists who got which grade, without notes", async () => {
        answer([publicGrade(), publicGrade({ id: 6, referee: 9, referee_name: "Eva Exam", grade: "7.00" })]);
        renderGrades();

        const [anna, eva] = await screen.findAllByRole("listitem");
        expect(anna).toHaveTextContent("Anna ArmGrade 8.50");
        expect(eva).toHaveTextContent("Eva ExamGrade 7.00");
        expect(screen.queryByRole("button")).not.toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("offers to load the grades again when they could not be loaded", async () => {
        answer(new Error("Network Error"));
        const user = userEvent.setup();
        renderGrades();

        expect(await screen.findByText("The grades of the event could not be loaded.")).toBeInTheDocument();
        answer([publicGrade()]);
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText("Anna Arm")).toBeInTheDocument();
        expect(screen.queryByText("The grades of the event could not be loaded.")).not.toBeInTheDocument();
    });
});
