import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError, AxiosResponse } from "axios";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { logInAs, renderWithProviders } from "../../../test/utils";
import { pendingFeedback, queueFeedback, sendFeedback } from "../utils/Outbox";
import { clearFeedback } from "../utils/OutboxStorage";
import FeedbackForm from "./FeedbackForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const post = api.post as Mock;

const refused = (status: number, detail: string) =>
    new AxiosError(detail, undefined, undefined, undefined, { status, data: { detail } } as AxiosResponse);

beforeEach(() => {
    localStorage.clear();
    post.mockReset().mockResolvedValue({ data: {} });
    window.scrollTo = vi.fn();
    (getRequest as Mock).mockResolvedValue({
        competition: 3,
        event: 1,
        event_name: "Swiss Open",
        start: "2027-01-01T09:00:00Z",
        referees: [{ id: 20, name: "Dora Dan" }],
    });
});

async function renderForm() {
    const view = renderWithProviders(
        <main>
            <FeedbackForm competition={3} />
        </main>,
        { user: 7, toasts: true, path: "/competitions/3/feedback" },
    );
    await screen.findByRole("radio", { name: "Dora Dan" });
    return view;
}

const save = () => userEvent.click(screen.getByRole("button", { name: "Save feedback" }));

describe("FeedbackForm", () => {
    it("starts unrated and rates and clears a criterion", async () => {
        const { container } = await renderForm();
        const score = screen.getByRole("slider", { name: "Score" });
        expect(score).toHaveAttribute("aria-valuetext", "Not rated");
        expect(screen.getByRole("slider", { name: "Teamwork" })).toBeInTheDocument();
        expect(screen.queryByText(/optional/i)).not.toBeInTheDocument();

        fireEvent.change(score, { target: { value: "5" } });
        expect(score).toHaveAttribute("aria-valuetext", "Between Right, hesitant and Right");
        await userEvent.click(screen.getByRole("button", { name: /^Clear ?Score$/ }));
        expect(score).toHaveAttribute("aria-valuetext", "Not rated");

        // The middle, which is shown while unrated, can be chosen by keyboard.
        const penalty = screen.getByRole("slider", { name: "Penalty (shido)" });
        fireEvent.keyDown(penalty, { key: "Enter" });
        expect(penalty).toHaveAttribute("aria-valuetext", "Just right");
        await expectNoAxeViolations(container);
    });

    it("asks for the referee and something to save", async () => {
        await renderForm();
        await userEvent.type(screen.getByLabelText("Mat"), "x");
        await save();
        expect(screen.getByText("Choose a referee.")).toBeInTheDocument();
        expect(screen.getByText("Rate at least one criterion or write a comment.")).toBeInTheDocument();
        expect(screen.getByText("Enter the mat as a number.")).toBeInTheDocument();
        expect(post).not.toHaveBeenCalled();
    });

    it("sends the entry and keeps referee and mat for the next contest", async () => {
        await renderForm();
        await userEvent.click(screen.getByRole("radio", { name: "Dora Dan" }));
        await userEvent.type(screen.getByLabelText("Mat"), "2");
        await userEvent.type(screen.getByLabelText("Contest number"), "14");
        fireEvent.change(screen.getByRole("slider", { name: "Score" }), { target: { value: "6" } });
        await userEvent.type(screen.getByLabelText("Comment"), "Calm and clear.");
        await save();

        await screen.findByText("Feedback on Dora Dan saved.");
        expect(post).toHaveBeenCalledWith(
            "/api/feedback/",
            expect.objectContaining({
                competition: 3,
                referee: 20,
                mat: 2,
                contest_number: 14,
                score: 6,
                comment: "Calm and clear.",
            }),
            expect.anything(),
        );
        expect(post.mock.calls[0][1]).not.toHaveProperty("penalty");
        expect(screen.getByRole("radio", { name: "Dora Dan" })).toBeChecked();
        expect(screen.getByLabelText("Mat")).toHaveValue("2");
        expect(screen.getByLabelText("Contest number")).toHaveValue("");
        expect(screen.getByLabelText("Comment")).toHaveValue("");
        expect(pendingFeedback()).toEqual([]);
    });

    it("keeps the entry on the device without network and sends it later", async () => {
        post.mockRejectedValueOnce(new AxiosError("Network Error"));
        await renderForm();
        await userEvent.click(screen.getByRole("radio", { name: "Dora Dan" }));
        await userEvent.type(screen.getByLabelText("Comment"), "Late matte.");
        await save();

        await screen.findByText("1 feedback is waiting to be sent.");
        const [entry] = pendingFeedback();
        await userEvent.click(screen.getByRole("button", { name: "Send now" }));
        await waitFor(() => expect(pendingFeedback()).toEqual([]));
        // The same id, so the server does not add it twice.
        expect(post.mock.calls[1][1].client_id).toBe(entry.input.client_id);
        expect(screen.queryByText(/waiting to be sent/)).not.toBeInTheDocument();
    });

    it("shows an entry the server refused until it is discarded", async () => {
        post.mockRejectedValueOnce(refused(403, "You may not give feedback at this event."));
        await renderForm();
        await userEvent.click(screen.getByRole("radio", { name: "Dora Dan" }));
        await userEvent.type(screen.getByLabelText("Comment"), "Kept text.");
        await save();

        await screen.findByText(/was not accepted: You may not give feedback at this event\./);
        await sendFeedback();
        expect(post).toHaveBeenCalledTimes(1);
        await userEvent.click(screen.getByRole("button", { name: "Discard" }));
        expect(pendingFeedback()).toEqual([]);
    });
});

describe("FeedbackForm with many referees", () => {
    it("searches the referee by name and keeps them for the next contest", async () => {
        (getRequest as Mock).mockResolvedValue({
            competition: 3,
            event: 1,
            event_name: "Swiss Open",
            start: "2027-01-01T09:00:00Z",
            referees: Array.from({ length: 25 }, (_, i) => ({ id: i + 1, name: `Referee ${i + 1}` })),
        });
        const { container } = renderWithProviders(
            <main>
                <FeedbackForm competition={3} />
            </main>,
            { user: 7, toasts: true, path: "/competitions/3/feedback" },
        );
        await userEvent.click(await screen.findByRole("button", { name: "Referee" }));
        expect(screen.queryByRole("radio")).not.toBeInTheDocument();
        await userEvent.type(screen.getByRole("combobox"), "17");
        await expectNoAxeViolations(container);
        await userEvent.click(screen.getByRole("option", { name: "Referee 17" }));
        await userEvent.type(screen.getByLabelText("Comment"), "Good.");
        await save();

        await screen.findByText("Feedback on Referee 17 saved.");
        expect(post.mock.calls[0][1].referee).toBe(17);
        expect(screen.getByRole("button", { name: "Referee: Referee 17" })).toBeInTheDocument();
    });
});

describe("Outbox", () => {
    const entry = (client_id: string) => ({
        referee: "Dora Dan",
        input: {
            client_id,
            competition: 3,
            referee: 20,
            mat: null,
            contest_number: null,
            contest_label: "",
            comment: "x",
        },
    });

    beforeEach(() => logInAs(7));

    it("stops at a busy server and keeps the order", async () => {
        queueFeedback(entry("a"));
        queueFeedback(entry("b"));
        post.mockRejectedValueOnce(refused(503, "Busy"));
        await sendFeedback();
        expect(post).toHaveBeenCalledTimes(1);
        expect(pendingFeedback().map((pending) => pending.input.client_id)).toEqual(["a", "b"]);
    });

    it("keeps each user's entries apart and removes them on logout", async () => {
        queueFeedback(entry("a"));
        logInAs(8);
        expect(pendingFeedback()).toEqual([]);
        await sendFeedback();
        expect(post).not.toHaveBeenCalled();
        logInAs(7);
        clearFeedback();
        expect(pendingFeedback()).toEqual([]);
    });
});
