import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { expectNoAxeViolations } from "../test/axe";
import { renderWithProviders } from "../test/utils";
import BackButton from "./BackButton";

describe("BackButton", () => {
    it("is a link styled as a button that leads to the page it names", async () => {
        const { container } = renderWithProviders(
            <main>
                <BackButton to="/events">Back to the events</BackButton>
            </main>,
        );
        const back = screen.getByRole("link", { name: "Back to the events" });
        expect(back).toHaveAttribute("href", "/events");
        expect(back).toHaveClass("btn", "btn-outline-secondary");
        await expectNoAxeViolations(container);
    });
});
