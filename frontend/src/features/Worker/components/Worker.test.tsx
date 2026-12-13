import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import Worker from "./Worker";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const schedule = {
    id: 5,
    name: "nightly-clean",
    task: "accounts.tasks.clear_expired_sessions",
    enabled: true,
    schedule: "0 3 * * * (m/h/dM/MY/d) Europe/Zurich",
    last_run_at: null,
    total_run_count: 0,
    one_off: false,
};
const run = {
    id: 9,
    task_id: "abc",
    task_name: "push.tasks.notify",
    status: "FAILURE",
    worker: "w1",
    date_created: "2026-12-13T10:30:00Z",
    date_started: null,
    date_done: "2026-12-13T10:30:05Z",
    result: "",
    traceback: "Traceback: boom",
};

function open(isStaff = true) {
    (getRequest as Mock).mockResolvedValue({ is_staff: isStaff, permissions: [] });
    (api.get as Mock).mockImplementation((url: string) =>
        Promise.resolve({ data: url.includes("runs") ? { results: [run], next_before: null } : [schedule] }),
    );
    return renderWithProviders(
        <main>
            <Worker />
        </main>,
        { user: 1 },
    );
}

describe("Worker", () => {
    beforeEach(() => vi.clearAllMocks());

    it("lists periodic tasks and runs", async () => {
        const { container } = open();
        expect(await screen.findByText("nightly-clean")).toBeInTheDocument();
        expect(await screen.findByText("push.tasks.notify")).toBeInTheDocument();
        expect(screen.getByText("Failed", { selector: ".badge" })).toBeInTheDocument();
        expect(screen.getByText("Traceback: boom")).toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("is not shown to others", async () => {
        open(false);
        expect(await screen.findByText("Only staff members can see the worker.")).toBeInTheDocument();
        expect(api.get).not.toHaveBeenCalled();
    });

    it("switches a periodic task off", async () => {
        (api.patch as Mock).mockResolvedValue({ data: { ...schedule, enabled: false } });
        open();
        const sw = await screen.findByLabelText("Run nightly-clean on schedule");
        fireEvent.click(sw);
        await waitFor(() => expect(api.patch).toHaveBeenCalledWith("/api/worker/schedules/5/", { enabled: false }));
    });

    it("runs a periodic task now", async () => {
        (api.post as Mock).mockResolvedValue({ data: { task_id: "x" } });
        open();
        await userEvent.click(await screen.findByRole("button", { name: "Run nightly-clean now" }));
        await waitFor(() => expect(api.post).toHaveBeenCalledWith("/api/worker/schedules/5/run/"));
    });
});
