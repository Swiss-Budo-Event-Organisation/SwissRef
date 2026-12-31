import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { WorkerHistory, WorkerSchedules } from "./Worker";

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

function open(page: "schedules" | "history" = "schedules", isStaff = true) {
    (getRequest as Mock).mockResolvedValue({
        is_staff: isStaff,
        permissions: isStaff ? ["errorlog.manage_tasks"] : [],
    });
    (api.get as Mock).mockImplementation((url: string) =>
        Promise.resolve({ data: url.includes("runs") ? { results: [run], next_before: null } : [schedule] }),
    );
    return renderWithProviders(<main>{page === "schedules" ? <WorkerSchedules /> : <WorkerHistory />}</main>, {
        user: 1,
    });
}

describe("Worker", () => {
    beforeEach(() => vi.clearAllMocks());

    it("lists the periodic tasks, not the runs", async () => {
        const { container } = open("schedules");
        expect(await screen.findByText("nightly-clean")).toBeInTheDocument();
        expect(screen.queryByText("push.tasks.notify")).not.toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("lists the runs with their error, not the periodic tasks", async () => {
        const { container } = open("history");
        expect(await screen.findByText("push.tasks.notify")).toBeInTheDocument();
        expect(screen.getByText("Failed", { selector: ".badge" })).toBeInTheDocument();
        expect(screen.getByText("Traceback: boom")).toBeInTheDocument();
        expect(screen.queryByText("nightly-clean")).not.toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("filters the runs by name and date", async () => {
        open("history");
        await screen.findByText("push.tasks.notify");
        await userEvent.type(screen.getByLabelText("Task name"), "notify");
        fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-12-01" } });
        fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-12-13" } });
        await waitFor(() =>
            expect(api.get).toHaveBeenLastCalledWith(
                "/api/worker/runs/",
                expect.objectContaining({
                    params: { limit: "20", search: "notify", since: "2026-12-01", until: "2026-12-13T23:59:59" },
                }),
            ),
        );
        await userEvent.click(screen.getByRole("button", { name: "Reset" }));
        await waitFor(() =>
            expect(api.get).toHaveBeenLastCalledWith(
                "/api/worker/runs/",
                expect.objectContaining({ params: { limit: "20" } }),
            ),
        );
    });

    it.each(["schedules", "history"] as const)("is not shown to others (%s)", async (page) => {
        open(page, false);
        expect(await screen.findByText("Only System Administrators can see the worker.")).toBeInTheDocument();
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
