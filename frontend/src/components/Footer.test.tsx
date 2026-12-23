import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Footer } from "./Footer";

describe("Footer", () => {
    it("shows the copyright, the version and links to SBEO, the authors and the imprint", () => {
        render(
            <MemoryRouter>
                <Footer />
            </MemoryRouter>,
        );
        const year = new Date().getFullYear();
        expect(screen.getByRole("contentinfo")).toHaveTextContent(
            `Copyright © 2025–${year} by SBEO and authors · v${__APP_VERSION__} · Imprint and privacy`,
        );
        expect(screen.getByRole("link", { name: "Imprint and privacy" })).toHaveAttribute("href", "/legal");
        expect(screen.getByRole("link", { name: "SBEO" })).toHaveAttribute("href", "https://sbeo.ch");
        expect(screen.getByRole("link", { name: "authors" })).toHaveAttribute(
            "href",
            "https://github.com/Swiss-Budo-Event-Organisation/SwissRef/graphs/contributors",
        );
    });
});
