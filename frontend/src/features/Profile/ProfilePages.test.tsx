import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getRequest } from "../../lib/api";
import { expectNoAxeViolations } from "../../test/axe";
import { events, expectAccessiblePage, logIn, mockAppRequests, renderApp, responses } from "../../test/app";

vi.mock("../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

beforeEach(mockAppRequests);

describe("the profile pages", () => {
    it("shows the profile", async () => {
        logIn();
        renderApp("/profile");
        expect(await screen.findByText("John Doe (john)")).toBeInTheDocument();
        // The name is a subtitle, not a second heading; the cards are sections below the title.
        expect(screen.getAllByRole("heading", { level: 1 }).map((heading) => heading.textContent)).toEqual(["Profile"]);
        expect(screen.getByRole("heading", { level: 2, name: "Address" })).toHaveClass("card-title");
        expect(screen.queryByRole("heading", { level: 3 })).not.toBeInTheDocument();
    });

    it("shows the grades and exams on a page of their own", async () => {
        logIn();
        renderApp("/history");
        expect(await screen.findByRole("heading", { level: 1, name: "Grades and exams" })).toBeInTheDocument();
        expect(await screen.findByText("(1 May 2024)")).toBeInTheDocument();
        expect(screen.getByText(", passed")).toBeInTheDocument();
        expect(screen.getByRole("searchbox", { name: "Search" })).toBeInTheDocument();
    });

    it("shows the invitation of invited applications in a read-only window", async () => {
        const previous = { ...responses };
        const application = { id: 20, user: 7, created: "2030-10-01T10:00", modified: "2030-10-01T10:00", status: 2 };
        responses["/api/applications/"] = {
            count: 2,
            next: null,
            previous: null,
            results: [
                {
                    ...application,
                    competition: 3,
                    has_invitation: true,
                    competition_overview: {
                        id: 3,
                        event: { ...events[0] },
                        start: "2030-12-01T09:00",
                        info: "Seniors",
                    },
                },
                {
                    ...application,
                    id: 21,
                    competition: 4,
                    status: 0,
                    has_invitation: false,
                    competition_overview: {
                        id: 4,
                        event: { ...events[1] },
                        start: "2030-11-01T09:00",
                        info: "Juniors",
                    },
                },
            ],
        };
        responses["/api/applications/20/invitation/"] = {
            subject: "Invitation Swiss Open",
            message: "Line one\nLine two",
            sent: "2030-11-01T10:00:00+01:00",
            sender: "Ina Vitor",
            is_update: true,
            event_name: "Swiss Open",
            location: "Dojo Bern",
            address: "Main Street 1, 3000 Bern",
            start: "2030-12-01T09:00",
            end: "2030-12-01T17:00",
            info: "Seniors",
            groups: [
                { role: "head_referee", label: "Head referee", referees: ["Ben Bein"] },
                { role: "referee", label: "Referees", referees: ["Anna Arm", "John Doe"] },
                { role: "observer", label: "Observers", referees: ["Olga Obs"] },
            ],
            role: "observer",
            role_display: "Observer",
        };
        try {
            logIn();
            renderApp("/applications");
            const user = userEvent.setup();
            // Only the invited application has the eye.
            const [eye, ...others] = await screen.findAllByRole("button", { name: "Show the invitation" });
            expect(others).toHaveLength(0);
            expect(getRequest).not.toHaveBeenCalledWith("/api/applications/20/invitation/", expect.anything());

            await user.click(eye);
            const dialog = within(await screen.findByRole("dialog"));
            expect(await dialog.findByText("Invitation Swiss Open")).toBeInTheDocument();
            expect(dialog.getByText(/by Ina Vitor/)).toBeInTheDocument();
            expect(dialog.getByText(/This is an update/)).toBeInTheDocument();
            expect(dialog.getByText(/Line one/)).toBeInTheDocument();
            expect(dialog.getByText("Your role:")).toHaveTextContent("Your role: Observer");
            expect(dialog.getByText(/Invited referees \(4\)/)).toBeInTheDocument();
            expect(
                dialog.getAllByRole("list").map((list) => [list.getAttribute("aria-labelledby"), list.textContent]),
            ).toEqual([
                ["invited-head_referee", "Ben Bein"],
                ["invited-referee", "Anna ArmJohn Doe"],
                ["invited-observer", "Olga Obs"],
            ]);
            expect(dialog.getByRole("list", { name: "Observers" })).toHaveTextContent("Olga Obs");
            await expectNoAxeViolations();
            // Read only.
            expect(dialog.queryByRole("textbox")).not.toBeInTheDocument();

            await user.click(dialog.getAllByRole("button", { name: "Close" })[0]);
            await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
        } finally {
            Object.keys(responses).forEach((key) => delete responses[key]);
            Object.assign(responses, previous);
        }
    });
});

describe("accessibility", () => {
    const pages: [string, boolean, { name: string; level?: number }][] = [
        ["/profile", true, { name: "Profile", level: 1 }],
        ["/applications", true, { name: "My applications", level: 1 }],
    ];

    it.each(pages)("finds no axe violations on %s", expectAccessiblePage);
});
