import { fireEvent, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import { NO_FILTER, PastEventsFilterType } from "../utils/PastEvents";
import PastEventFilterForm from "./PastEventFilterForm";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const categories = [
    { id: 1, name: "National", parent: null },
    { id: 2, name: "Region 1", parent: 1 },
];

function answer(value: unknown) {
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (url !== "/api/categories/") throw new Error(`Unexpected request ${url}`);
        if (value instanceof Error) throw value;
        return value;
    });
}

function renderForm(active: PastEventsFilterType | null = null) {
    const onFilter = vi.fn();
    renderWithProviders(
        <main>
            <PastEventFilterForm onFilter={onFilter} active={active} />
        </main>,
    );
    const form = () => within(screen.getByRole("form", { name: "Advanced filter" }));
    return { onFilter, form, user: userEvent.setup() };
}

describe("PastEventFilterForm", () => {
    beforeEach(() => {
        vi.clearAllMocks();
        answer(categories);
    });

    it("starts collapsed without a filter", () => {
        renderForm();
        expect(screen.getByRole("button", { name: "Advanced filter" })).toHaveAttribute("aria-expanded", "false");
    });

    it("applies the fields filled in", async () => {
        const { onFilter, form, user } = renderForm();
        await user.click(screen.getByRole("button", { name: "Advanced filter" }));
        expect(form().queryByRole("button", { name: "Reset" })).not.toBeInTheDocument();

        fireEvent.change(form().getByLabelText("Starting from"), { target: { value: "01/01/2030" } });
        fireEvent.change(form().getByLabelText("Starting until"), { target: { value: "30/06/2030" } });
        // Each date limits the other.
        const [from, until] = document.querySelectorAll('input[type="date"]');
        expect(from).toHaveAttribute("max", "2030-06-30");
        expect(until).toHaveAttribute("min", "2030-01-01");
        await user.type(form().getByLabelText("Location"), "Bern");
        // Before the category menu opens: its items lack a role="menu" parent (see MultiSelectDropdown.test.tsx).
        await expectNoAxeViolations();
        await user.click(await form().findByRole("button", { name: "Category" }));
        await user.click(screen.getByRole("option", { name: "Region 1" }));

        await user.click(form().getByRole("button", { name: "Apply filter" }));
        expect(onFilter).toHaveBeenLastCalledWith({
            start_after: "2030-01-01",
            start_before: "2030-06-30",
            location: "Bern",
            category: [2],
        });
    });

    it("applies no filter when every field is empty", async () => {
        const { onFilter, form, user } = renderForm();
        await user.type(form().getByLabelText("Location"), "   ");
        await user.click(form().getByRole("button", { name: "Apply filter" }));
        expect(onFilter).toHaveBeenLastCalledWith(null);
    });

    it("starts from the filter applied and resets it", async () => {
        const active = { ...NO_FILTER, location: "Bern", category: [1] };
        const { onFilter, form, user } = renderForm(active);
        expect(screen.getByRole("button", { name: "Advanced filter" })).toHaveAttribute("aria-expanded", "true");
        expect(form().getByLabelText("Location")).toHaveValue("Bern");
        expect(await form().findByRole("button", { name: "Category" })).toHaveTextContent("National");

        await user.click(form().getByRole("button", { name: "Reset" }));
        expect(onFilter).toHaveBeenLastCalledWith(null);
        expect(form().getByLabelText("Location")).toHaveValue("");
        expect(form().getByRole("button", { name: "Category" })).toHaveTextContent("Any category");
    });

    it("offers to load the categories again when they could not be loaded", async () => {
        answer(new Error("Network Error"));
        const { form, user } = renderForm();
        expect(await form().findByText("The categories could not be loaded.")).toBeInTheDocument();
        // The other fields still filter.
        expect(form().getByRole("button", { name: "Apply filter" })).toBeEnabled();

        answer(categories);
        await user.click(form().getByRole("button", { name: "Try again" }));
        expect(await form().findByRole("button", { name: "Category" })).toBeInTheDocument();
    });
});
