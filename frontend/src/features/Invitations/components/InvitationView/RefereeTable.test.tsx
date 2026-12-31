import { useState } from "react";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "../../../../test/utils";
import { InvitationApplicationType, InvitationForm, RoleOption } from "../../utils/Invitation";
import RefereeTable, { Row } from "./RefereeTable";

const roles: RoleOption[] = [
    { value: "head_referee", label: "Head referee" },
    { value: "referee", label: "Referee" },
];

function application(overrides: Partial<InvitationApplicationType>): InvitationApplicationType {
    return {
        id: 1,
        user: 1,
        name: "",
        status: 0,
        status_display: "Applied",
        created: "2030-10-01T10:00:00+02:00",
        has_email: true,
        selectable: true,
        ...overrides,
    } as InvitationApplicationType;
}

const rows: Row[] = [
    {
        referee: 1,
        name: "Anna",
        license: { name: "National", level: 2 },
        place: "3000 Bern",
        application: application({ status_display: "Selected", created: "2030-10-03T10:00:00+02:00" }),
    },
    { referee: 2, name: "Ben", license: { name: "Regional", level: 1 }, place: "8000 Zurich" },
    {
        referee: 3,
        name: "Cleo",
        application: application({ created: "2030-10-02T10:00:00+02:00", account: "inactive", has_email: false }),
    },
    { referee: 4, name: "Dan", application: application({ account: "deleted" }) },
];

const initial: InvitationForm = {
    referees: [
        { referee: 2, role: "head_referee" },
        { referee: 1, role: "referee" },
    ],
    subject: "",
    message: "",
    copyUsers: [],
    copyEmails: [],
    travelGroups: 2,
};

const onRemove = vi.fn();

function Table({ list = rows }: { list?: Row[] }) {
    const [form, setForm] = useState(initial);
    return (
        <RefereeTable
            rows={list}
            roles={roles}
            observers={new Set()}
            form={form}
            setForm={setForm}
            disabled={false}
            onRemove={onRemove}
        />
    );
}

/** The names of the referees in the order shown. */
const names = () =>
    screen
        .getAllByRole("row")
        .slice(1)
        .map((row) => within(row).getByRole("checkbox").getAttribute("aria-label")!.replace("Invite ", ""));

describe("RefereeTable", () => {
    it.each([
        ["Invite", ["Anna", "Ben", "Cleo", "Dan"], ["Cleo", "Dan", "Anna", "Ben"]],
        ["Referee", ["Anna", "Ben", "Cleo", "Dan"], ["Dan", "Cleo", "Ben", "Anna"]],
        // Without a value, referees stay last in both directions.
        ["License", ["Ben", "Anna", "Cleo", "Dan"], ["Anna", "Ben", "Cleo", "Dan"]],
        ["Status", ["Cleo", "Dan", "Anna", "Ben"], ["Anna", "Cleo", "Dan", "Ben"]],
        ["City", ["Anna", "Ben", "Cleo", "Dan"], ["Ben", "Anna", "Cleo", "Dan"]],
        ["Applied on", ["Dan", "Cleo", "Anna", "Ben"], ["Anna", "Cleo", "Dan", "Ben"]],
    ])("sorts by %s and back", async (column, ascending, descending) => {
        const user = userEvent.setup();
        renderWithProviders(<Table />);
        const button = screen.getByRole("button", { name: column });
        await user.click(button);
        expect(names()).toEqual(ascending);
        expect(button.closest("th")).toHaveAttribute("aria-sort", "ascending");
        await user.click(button);
        expect(names()).toEqual(descending);
        expect(button.closest("th")).toHaveAttribute("aria-sort", "descending");
    });

    it("sorts by role and by travel group", async () => {
        const user = userEvent.setup();
        renderWithProviders(<Table />);
        await user.click(screen.getByRole("button", { name: "Role" }));
        expect(names().slice(0, 2)).toEqual(["Ben", "Anna"]);

        await user.selectOptions(screen.getByRole("combobox", { name: "Travel group of Anna" }), "G2");
        await user.selectOptions(screen.getByRole("combobox", { name: "Travel group of Ben" }), "G1");
        await user.click(screen.getByRole("button", { name: "Travel group" }));
        expect(names()).toEqual(["Ben", "Anna", "Cleo", "Dan"]);

        await user.selectOptions(screen.getByRole("combobox", { name: "Travel group of Ben" }), "–");
        expect(names()).toEqual(["Anna", "Ben", "Cleo", "Dan"]);
    });

    it("filters by name, license and city", async () => {
        const user = userEvent.setup();
        renderWithProviders(<Table />);
        const filter = screen.getByRole("searchbox", { name: "Filter by name or license" });
        await user.type(filter, "zurich");
        expect(names()).toEqual(["Ben"]);
        await user.clear(filter);
        await user.type(filter, "national");
        expect(names()).toEqual(["Anna"]);
        await user.clear(filter);
        await user.type(filter, "nobody");
        expect(screen.getByText("No referee matches the filter.")).toBeInTheDocument();
    });

    it("marks inactive and deleted accounts and does not invite them anew", () => {
        renderWithProviders(<Table />);
        expect(screen.getByText("inactive")).toBeInTheDocument();
        expect(screen.getByText("deleted")).toBeInTheDocument();
        expect(screen.getByText("no e-mail address")).toBeInTheDocument();
        expect(screen.getByRole("checkbox", { name: "Invite Cleo" })).toBeDisabled();
        expect(screen.getByRole("checkbox", { name: "Invite Dan" })).toBeDisabled();
    });

    it("removes only referees added without an application", async () => {
        const user = userEvent.setup();
        renderWithProviders(<Table />);
        expect(screen.queryByRole("button", { name: "Remove Anna" })).not.toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Remove Ben" }));
        expect(onRemove).toHaveBeenCalledWith(2);
    });

    it("says when there is nobody", () => {
        renderWithProviders(<Table list={[]} />);
        expect(screen.getByText("No applications yet. Add referees below.")).toBeInTheDocument();
    });
});
