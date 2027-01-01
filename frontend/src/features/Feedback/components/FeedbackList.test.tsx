import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import ContestFeedbackEdit from "../../../pages/ContestFeedbackEdit";
import FeedbackList from "./FeedbackList";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const entry = {
    id: 5,
    competition: 3,
    event: 1,
    event_name: "Swiss Open",
    referee: 20,
    referee_name: "Dora Dan",
    author_name: "Hanna Head",
    mat: 2,
    contest_number: 14,
    contest_label: "",
    score: 5,
    penalty: null,
    positioning: null,
    voice: null,
    gestures: null,
    teamwork: null,
    overall: null,
    comment: "Calm and clear.",
    created: "2027-01-01T10:00:00Z",
    can_edit: true,
    can_delete: true,
};

let entries: (typeof entry)[];

beforeEach(() => {
    entries = [entry];
    (api.patch as Mock).mockReset().mockResolvedValue({});
    (api.delete as Mock).mockReset().mockResolvedValue({});
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url === "/api/feedback/?page_size=200&event=1") return { count: entries.length, results: entries };
        if (url === "/api/feedback/5/") return entry;
        if (url === "/api/feedback/form/?competition=3") {
            return {
                competition: 3,
                event: 1,
                event_name: "Swiss Open",
                start: "2027-01-01T09:00:00Z",
                referees: [{ id: 20, name: "Dora Dan" }],
            };
        }
        throw new Error(`Unexpected request ${url}`);
    });
});

const renderList = () =>
    renderWithProviders(
        <main>
            <h1>Swiss Open</h1>
            <FeedbackList filter={{ event: 1 }} />
        </main>,
        { user: 7, toasts: true },
    );

describe("FeedbackList", () => {
    it("shows what was rated and deletes after asking", async () => {
        const { container } = renderList();
        await userEvent.click(await screen.findByRole("button", { name: "Contest feedback (1)" }));
        expect(screen.getByRole("heading", { name: "Dora Dan" })).toBeInTheDocument();
        expect(screen.getByText("Between Right, hesitant and Right")).toBeInTheDocument();
        expect(screen.queryByText("Voice")).not.toBeInTheDocument();
        expect(screen.getByText(/Mat 2 · Contest number 14 · By Hanna Head/)).toBeInTheDocument();
        await expectNoAxeViolations(container);

        await userEvent.click(screen.getByRole("button", { name: /^Delete/ }));
        const dialog = await screen.findByRole("dialog", { name: "Delete the feedback on Dora Dan?" });
        expect(api.delete).not.toHaveBeenCalled();
        entries = [];
        await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
        await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/api/feedback/5/"));
        await waitFor(() => expect(screen.queryByRole("heading", { name: "Dora Dan" })).not.toBeInTheDocument());
    });

    it("shows nothing without entries", async () => {
        entries = [];
        renderList();
        await waitFor(() => expect(getRequest).toHaveBeenCalled());
        expect(screen.queryByRole("button", { name: /Contest feedback/ })).not.toBeInTheDocument();
    });
});

describe("ContestFeedbackEdit", () => {
    it("starts from the entry and sends cleared ratings as null", async () => {
        renderWithProviders(
            <main>
                <ContestFeedbackEdit />
            </main>,
            {
                user: 7,
                toasts: true,
                path: "/feedback/5/edit",
                route: "/feedback/:pk/edit",
                routes: [{ path: "/events/1", element: <p>Event page</p> }],
            },
        );
        expect(await screen.findByRole("radio", { name: "Dora Dan" })).toBeChecked();
        expect(screen.getByLabelText("Mat")).toHaveValue("2");
        expect(screen.getByLabelText("Comment")).toHaveValue("Calm and clear.");
        await userEvent.click(screen.getByRole("button", { name: /^Clear ?Score$/ }));
        await userEvent.click(screen.getByRole("button", { name: "Save" }));

        expect(await screen.findByText("Event page")).toBeInTheDocument();
        expect(api.patch).toHaveBeenCalledWith(
            "/api/feedback/5/",
            expect.objectContaining({ referee: 20, score: null, mat: 2, comment: "Calm and clear." }),
        );
    });
});
