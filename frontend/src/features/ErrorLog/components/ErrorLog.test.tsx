import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import type { ErrorEntry } from "../utils/ErrorLog";
import { matches } from "../utils/ErrorLog";
import ErrorDetail from "./ErrorDetail";
import { ErrorLog } from "./ErrorLog";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

function entry(id: number, extra: Partial<ErrorEntry> = {}): ErrorEntry {
    return {
        id,
        occurred_at: "2026-12-13T10:30:00Z",
        method: "POST",
        endpoint: `/api/things/${id}/`,
        error_type: "ValueError",
        summary: `broken ${id}`,
        user: { id: 1, repr: "flo" },
        read_at: null,
        read_by: null,
        ...extra,
    };
}

function open(ui: React.ReactElement, isStaff = true) {
    (getRequest as Mock).mockResolvedValue({
        is_staff: isStaff,
        permissions: isStaff ? ["errorlog.view_errorlog"] : [],
    });
    return renderWithProviders(<main>{ui}</main>, { user: 1 });
}

describe("ErrorLog list", () => {
    beforeEach(() => vi.clearAllMocks());

    it("lists the errors without payload and stack", async () => {
        (api.get as Mock).mockResolvedValue({ data: { results: [entry(2), entry(1)], next_before: null } });
        const { container } = open(<ErrorLog />);
        expect(await screen.findByText("POST /api/things/2/")).toBeInTheDocument();
        expect(screen.getAllByText("Unread", { selector: ".badge" })).toHaveLength(2);
        expect(screen.getAllByRole("link")[0]).toHaveAttribute("href", "/errors/2");
        await expectNoAxeViolations(container);
    });

    it("refuses users who are no system administrators", async () => {
        open(<ErrorLog />, false);
        expect(await screen.findByText(/Only System Administrators/)).toBeInTheDocument();
        expect(api.get).not.toHaveBeenCalled();
    });

    it("filters in the browser and asks the server for more when fewer than three show", async () => {
        const user = userEvent.setup();
        (api.get as Mock).mockImplementation((_url: string, config: { params: Record<string, string> }) =>
            Promise.resolve({
                data: config.params.search
                    ? { results: [entry(30, { endpoint: "/api/old/", summary: "needle" })], next_before: null }
                    : { results: [entry(2, { summary: "needle two" }), entry(1)], next_before: 1 },
            }),
        );
        open(<ErrorLog />);
        await screen.findByText("POST /api/things/2/");
        await user.type(screen.getByLabelText("Search"), "needle");
        // The loaded error shows at once; the one the server found is added.
        expect(await screen.findByText("POST /api/old/")).toBeInTheDocument();
        expect(screen.getByText("POST /api/things/2/")).toBeInTheDocument();
        expect(screen.queryByText("POST /api/things/1/")).not.toBeInTheDocument();
        await waitFor(() =>
            expect(api.get).toHaveBeenCalledWith(
                "/api/errors/",
                expect.objectContaining({ params: expect.objectContaining({ search: "needle", limit: "20" }) }),
            ),
        );
    });

    it("loads more with the button", async () => {
        const user = userEvent.setup();
        (api.get as Mock)
            .mockResolvedValueOnce({ data: { results: [entry(5)], next_before: 5 } })
            .mockResolvedValueOnce({ data: { results: [entry(4)], next_before: null } });
        open(<ErrorLog />);
        await screen.findByText("POST /api/things/5/");
        await user.click(screen.getByRole("button", { name: "Show older errors" }));
        expect(await screen.findByText("POST /api/things/4/")).toBeInTheDocument();
        expect(api.get).toHaveBeenLastCalledWith(
            "/api/errors/",
            expect.objectContaining({ params: expect.objectContaining({ before: "5" }) }),
        );
    });
});

describe("matches", () => {
    it("filters by text, state and day", () => {
        const read = entry(1, { read_at: "2026-12-14T00:00:00Z" });
        const base = { search: "", status: "" as const, since: "", until: "" };
        expect(matches(read, { ...base, search: "FLO" })).toBe(true);
        expect(matches(read, { ...base, status: "unread" })).toBe(false);
        expect(matches(read, { ...base, status: "read" })).toBe(true);
        expect(matches(read, { ...base, since: "2999-01-01" })).toBe(false);
        expect(matches(read, { ...base, until: "2000-01-01" })).toBe(false);
    });
});

describe("ErrorDetail", () => {
    beforeEach(() => vi.clearAllMocks());
    const detail = { ...entry(7), message: "boom", payload: { a: 1 }, error_stack: "Traceback: boom" };

    it("shows payload and stack and marks the error as read once", async () => {
        const user = userEvent.setup();
        (api.get as Mock).mockResolvedValue({ data: detail });
        (api.post as Mock).mockResolvedValue({
            data: { ...detail, read_at: "2026-12-14T08:00:00Z", read_by: { id: 1, repr: "flo" } },
        });
        const { container } = open(<ErrorDetail pk={7} />);
        expect(await screen.findByText("Traceback: boom")).toBeInTheDocument();
        expect(screen.getByText(/"a": 1/)).toBeInTheDocument();
        await expectNoAxeViolations(container);
        (api.get as Mock).mockResolvedValue({
            data: { ...detail, read_at: "2026-12-14T08:00:00Z", read_by: { id: 1, repr: "flo" } },
        });
        await user.click(screen.getByRole("button", { name: "Mark as read" }));
        expect(await screen.findByText(/Marked as read by flo/)).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Mark as read" })).not.toBeInTheDocument();
    });
});
