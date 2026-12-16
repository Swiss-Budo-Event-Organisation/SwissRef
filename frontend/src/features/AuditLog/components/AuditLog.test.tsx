import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { type AuditEntry, EVENT_LOG_TYPES } from "../utils/AuditLog";
import AuditLog from "./AuditLog";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

function entry(id: number, extra: Partial<AuditEntry> = {}): AuditEntry {
    return {
        id,
        created: "2026-12-13T10:30:00Z",
        action: "updated",
        action_display: "Updated",
        target: { type: "competition.event", label: "Event", id: "3", repr: "Open 2027" },
        related: null,
        actor: { id: 7, repr: "Anna Muster" },
        source: "api",
        source_display: "App",
        task: "",
        batch_id: `batch-${id}`,
        changes: [{ field: "name", label: "Name", old: "Open", new: "Open 2027" }],
        ...extra,
    };
}

function open(isStaff = true) {
    (getRequest as Mock).mockResolvedValue({ is_staff: isStaff, permissions: isStaff ? ["audit.view_logentry"] : [] });
    return renderWithProviders(
        <main>
            <AuditLog target="competition.event:3" types={EVENT_LOG_TYPES} />
        </main>,
        { user: 1 },
    );
}

const logRequests = () => (api.get as Mock).mock.calls.filter(([url]) => url === "/api/log/");

beforeEach(() => {
    (api.get as Mock).mockReset();
    (api.get as Mock).mockResolvedValue({ data: { results: [entry(2), entry(1)], next_before: null } });
});

describe("AuditLog", () => {
    it("is for staff members only", async () => {
        open(false);
        await vi.waitFor(() => expect(getRequest).toHaveBeenCalled());
        expect(screen.queryByRole("button", { name: "Change log" })).not.toBeInTheDocument();
    });

    it("loads nothing until it is opened", async () => {
        const user = userEvent.setup();
        open();
        const toggle = await screen.findByRole("button", { name: "Change log" });
        expect(toggle).toHaveAttribute("aria-expanded", "false");
        expect(logRequests()).toHaveLength(0);

        await user.click(toggle);
        expect(await screen.findAllByText("Open 2027")).not.toHaveLength(0);
        expect(logRequests()).toHaveLength(1);
        expect(logRequests()[0][1].params).toMatchObject({ target: "competition.event:3", limit: "20" });
        await expectNoAxeViolations();
    });

    it("shows who changed what", async () => {
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        expect(await screen.findAllByText("Name: Open → Open 2027")).toHaveLength(2);
        expect(screen.getAllByText(/by Anna Muster \(App\)/)).toHaveLength(2);
        expect(screen.getAllByText("Updated").length).toBeGreaterThan(0);
    });

    it("groups the entries of one request", async () => {
        (api.get as Mock).mockResolvedValue({
            data: {
                results: [
                    entry(3, {
                        batch_id: "same",
                        action: "created",
                        target: { type: "competition.competition", label: "Competition", id: "9", repr: "Day 1" },
                        changes: [{ field: "referees", label: "Referees", old: null, new: 4 }],
                    }),
                    entry(2, { batch_id: "same" }),
                    entry(1),
                ],
                next_before: null,
            },
        });
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        const items = (await screen.findAllByText(/by Anna Muster/)).length;
        expect(items).toBe(2); // two groups, three entries
        expect(screen.getByText("Referees: 4")).toBeInTheDocument();
        expect(screen.getByText("Day 1")).toBeInTheDocument();
    });

    it("names the system when no user made the change", async () => {
        (api.get as Mock).mockResolvedValue({
            data: {
                results: [entry(1, { actor: null, source: "task", source_display: "Background task" })],
                next_before: null,
            },
        });
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        // The filter has the source too; the entry shows it in place of a user.
        const shown = await screen.findAllByText(/Background task/);
        expect(shown.some((element) => element.tagName !== "OPTION")).toBe(true);
        expect(screen.queryByText(/by /)).not.toBeInTheDocument();
    });

    it("shows older changes on request", async () => {
        (api.get as Mock)
            .mockResolvedValueOnce({ data: { results: [entry(6), entry(5)], next_before: 5 } })
            .mockResolvedValueOnce({ data: { results: [entry(4)], next_before: null } });
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        await user.click(await screen.findByRole("button", { name: "Show older changes" }));

        expect(logRequests()[1][1].params).toMatchObject({ before: "5" });
        expect(await screen.findAllByText("Name: Open → Open 2027")).toHaveLength(3);
        expect(screen.queryByRole("button", { name: "Show older changes" })).not.toBeInTheDocument();
    });

    it("filters the entries", async () => {
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        await screen.findAllByText("Open 2027");
        (api.get as Mock).mockResolvedValue({ data: { results: [], next_before: null } });

        await user.selectOptions(screen.getByLabelText("Action"), "deleted");
        await user.selectOptions(screen.getByLabelText("Object"), "competition.competition");
        await user.type(screen.getByLabelText("Until"), "2026-12-31");

        expect(await screen.findByText("No changes match the filter.")).toBeInTheDocument();
        expect(logRequests()[logRequests().length - 1][1].params).toMatchObject({
            action: "deleted",
            type: "competition.competition",
            until: "2026-12-31T23:59:59",
        });
        await user.click(screen.getByRole("button", { name: "Reset filter" }));
        expect(await screen.findByText("No changes recorded.")).toBeInTheDocument();
    });

    it("says when the log can't be loaded, and tries again", async () => {
        (api.get as Mock).mockRejectedValueOnce(new Error("offline"));
        const user = userEvent.setup();
        open();
        await user.click(await screen.findByRole("button", { name: "Change log" }));
        const alert = await screen.findByRole("alert");
        expect(within(alert).getByText("The change log could not be loaded.")).toBeInTheDocument();
        await user.click(within(alert).getByRole("button", { name: "Try again" }));
        expect(await screen.findAllByText("Open 2027")).not.toHaveLength(0);
    });
});
