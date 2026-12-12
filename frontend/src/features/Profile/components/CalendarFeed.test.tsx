import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import CalendarFeed from "./CalendarFeed";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const URL = "https://api.example.ch/api/calendar/abc.ics";
const NEW_URL = "https://api.example.ch/api/calendar/xyz.ics";

beforeEach(() => {
    (getRequest as Mock).mockResolvedValue({ enabled: false, url: null });
    (api.put as Mock).mockImplementation(async (_url: string, data: { enabled: boolean }) => ({
        data: { enabled: data.enabled, url: data.enabled ? URL : null },
    }));
    (api.post as Mock).mockResolvedValue({ data: { enabled: true, url: NEW_URL } });
});

async function open() {
    const user = userEvent.setup();
    renderWithProviders(
        <main>
            <CalendarFeed />
        </main>,
    );
    await user.click(screen.getByRole("button", { name: "Calendar feed" }));
    return user;
}

describe("CalendarFeed", () => {
    it("is off until turned on, then shows the URL", async () => {
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "Turn on calendar feed" }));

        expect(api.put).toHaveBeenCalledWith("/api/calendar/", { enabled: true });
        expect(await screen.findByLabelText("Calendar URL")).toHaveValue(URL);
        expect(screen.getByRole("button", { name: "Copy Calendar URL" })).toBeInTheDocument();
        await expectNoAxeViolations();
    });

    it("turns off again", async () => {
        (getRequest as Mock).mockResolvedValue({ enabled: true, url: URL });
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "Turn off" }));

        expect(api.put).toHaveBeenCalledWith("/api/calendar/", { enabled: false });
        expect(await screen.findByRole("button", { name: "Turn on calendar feed" })).toBeInTheDocument();
        expect(screen.queryByLabelText("Calendar URL")).not.toBeInTheDocument();
    });

    it("replaces the URL after asking", async () => {
        (getRequest as Mock).mockResolvedValue({ enabled: true, url: URL });
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "New link" }));
        expect(await screen.findByText("Create a new link?")).toBeInTheDocument();
        expect(api.post).not.toHaveBeenCalled();
        const buttons = screen.getAllByRole("button", { name: "New link" });
        await user.click(buttons[buttons.length - 1]);

        expect(api.post).toHaveBeenCalledWith("/api/calendar/reset/");
        expect(await screen.findByDisplayValue(NEW_URL)).toBeInTheDocument();
    });

    it("says when it can't be changed", async () => {
        (api.put as Mock).mockRejectedValue(new Error("offline"));
        const user = await open();
        await user.click(await screen.findByRole("button", { name: "Turn on calendar feed" }));

        expect(await screen.findByText(/could not be changed/)).toBeInTheDocument();
    });
});
