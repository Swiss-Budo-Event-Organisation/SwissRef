import { screen } from "@testing-library/react";
import { describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import AttendanceStep from "./AttendanceStep";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

describe("the attendance for viewers", () => {
    it("shows who attended and offers no changes", async () => {
        (getRequest as Mock).mockResolvedValue({
            read_only: true,
            competition: { id: 3, event: 1, event_name: "Swiss Open", start: "2020-12-01T09:00" },
            referees: [
                { application: 9, name: "Jane Roe", role_display: "Referee", attendance: "no_show" },
                { application: 10, name: "John Doe", role_display: "Referee", attendance: null },
            ],
        });
        const { container } = renderWithProviders(<AttendanceStep pk={3} />);

        expect(await screen.findByRole("row", { name: /Jane Roe Referee No show/ })).toBeInTheDocument();
        expect(screen.getByRole("row", { name: /John Doe Referee Not recorded/ })).toBeInTheDocument();
        expect(screen.queryByRole("radio")).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: /save|continue/i })).not.toBeInTheDocument();
        await expectNoAxeViolations(container);
    });
});
