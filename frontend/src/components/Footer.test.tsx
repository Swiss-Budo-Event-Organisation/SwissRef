import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import packageJson from "../../package.json";
import { Footer } from "./Footer";

describe("Footer", () => {
    it("shows the copyright with links to SBEO and the authors, and the version", () => {
        render(<Footer />);
        const year = new Date().getFullYear();
        expect(screen.getByRole("contentinfo")).toHaveTextContent(
            `Copyright © 2025–${year} by SBEO and authors · v${packageJson.version}`,
        );
        expect(screen.getByRole("link", { name: "SBEO" })).toHaveAttribute("href", "https://sbeo.ch");
        expect(screen.getByRole("link", { name: "authors" })).toHaveAttribute(
            "href",
            "https://github.com/Swiss-Budo-Event-Organisation/SwissRef/graphs/contributors",
        );
    });
});
