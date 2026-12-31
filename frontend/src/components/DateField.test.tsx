import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { Form } from "react-bootstrap";
import { afterEach, describe, expect, it, vi } from "vitest";
import i18n from "../i18n";
import { expectNoAxeViolations } from "../test/axe";
import { renderWithProviders } from "../test/utils";
import DateField from "./DateField";
import DateTimeField from "./DateTimeField";

const picker = () => document.querySelector('input[type="date"]') as HTMLInputElement;

afterEach(async () => {
    await i18n.changeLanguage("en");
});

describe("DateField", () => {
    it.each([
        ["en", "31/12/2026"],
        ["de", "31.12.2026"],
        ["fr", "31.12.2026"],
    ] as const)("writes the day as %s does", async (language, written) => {
        await i18n.changeLanguage(language);
        renderWithProviders(<DateField aria-label="Day" defaultValue="2026-12-31" />);
        expect(screen.getByLabelText("Day")).toHaveValue(written);
    });

    it("sends the day, or the text naming none, with its form", async () => {
        const user = userEvent.setup();
        renderWithProviders(
            <form aria-label="Form">
                <DateField aria-label="Day" name="day" />
            </form>,
        );
        const sent = () => new FormData(screen.getByRole("form") as HTMLFormElement).get("day");
        const field = screen.getByLabelText("Day");
        await user.type(field, "1/2/2027");
        expect(sent()).toBe("2027-02-01");
        await user.clear(field);
        await user.type(field, "31/2/2027");
        expect(sent()).toBe("31/2/2027");
    });

    it("tells a filter only of days, and points out other text once the field is left", async () => {
        const user = userEvent.setup();
        const onChange = vi.fn();
        renderWithProviders(
            <main>
                <DateField aria-label="Day" value="" onChange={onChange} onlyDays />
            </main>,
        );
        const field = screen.getByLabelText("Day");
        await user.type(field, "31/12");
        expect(field).not.toHaveAttribute("aria-invalid");
        await user.tab();
        expect(field).toHaveAccessibleDescription(/^Enter the date as \d{2}\/\d{2}\/\d{4}\.$/);
        expect(onChange).not.toHaveBeenCalled();
        await expectNoAxeViolations();
        await user.type(field, "/2026");
        expect(onChange).toHaveBeenLastCalledWith("2026-12-31");
    });

    it("takes over a day picked from the calendar or set from outside", async () => {
        const user = userEvent.setup();
        function Outside() {
            const [value, setValue] = useState("");
            return (
                <>
                    <DateField aria-label="Day" value={value} onChange={setValue} />
                    <button onClick={() => setValue("2030-01-02")}>Set</button>
                </>
            );
        }
        renderWithProviders(<Outside />);
        const field = screen.getByLabelText("Day");
        await user.type(field, "5");
        await user.click(screen.getByRole("button", { name: "Set" }));
        expect(field).toHaveValue("02/01/2030");
        await user.clear(field);
        fireEvent.change(picker(), { target: { value: "2030-03-04" } });
        expect(field).toHaveValue("04/03/2030");
    });
});

describe("DateTimeField", () => {
    it("joins the date and the time, incomplete while one is missing", async () => {
        const user = userEvent.setup();
        const onChange = vi.fn();
        function Field() {
            // As in FormField, whose group gives its id to controls without one.
            const [value, setValue] = useState("");
            return (
                <Form.Group controlId="opens">
                    <DateTimeField
                        value={value}
                        onChange={(next) => {
                            onChange(next);
                            setValue(next);
                        }}
                    />
                </Form.Group>
            );
        }
        renderWithProviders(<Field />);
        expect(document.querySelectorAll("#opens")).toHaveLength(1);
        const date = screen.getByPlaceholderText("31/12/2026");
        await user.type(date, "1/12/2030");
        expect(onChange).toHaveBeenLastCalledWith("2030-12-01T");
        await user.type(screen.getByLabelText("Time"), "09:30");
        expect(onChange).toHaveBeenLastCalledWith("2030-12-01T09:30");
        await user.clear(date);
        await user.clear(screen.getByLabelText("Time"));
        expect(onChange).toHaveBeenLastCalledWith("");
    });
});
