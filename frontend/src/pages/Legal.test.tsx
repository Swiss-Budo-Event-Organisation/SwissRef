import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../lib/api";
import { LegalNoticeType } from "../lib/types";
import { expectNoAxeViolations } from "../test/axe";
import { renderWithProviders } from "../test/utils";
import Legal from "./Legal";

const NOTICE: LegalNoticeType = {
    organisation: { name: "Example Association", address: "Street 1\n3000 Bern", email: "office@example.org" },
    shop_organisation: null,
    data_location: "Switzerland",
    source_code_url: "https://example.org/source",
};

function show() {
    return renderWithProviders(
        <main>
            <Legal />
        </main>,
    );
}

describe("Legal", () => {
    afterEach(() => {
        vi.restoreAllMocks();
    });

    it("shows the operator, the data location and the source code", async () => {
        const get = vi.spyOn(api, "get").mockResolvedValue({ data: NOTICE });
        const { container } = show();

        expect(await screen.findByText("Example Association")).toBeInTheDocument();
        expect(get).toHaveBeenCalledWith("/api/legal/", expect.anything());
        expect(screen.getByText("3000 Bern")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "office@example.org" })).toHaveAttribute(
            "href",
            "mailto:office@example.org",
        );
        expect(screen.getByText("Switzerland")).toBeInTheDocument();
        expect(screen.queryByText(/shop operator/)).not.toBeInTheDocument();
        expect(screen.getByRole("link", { name: "Source code of SwissRef" })).toHaveAttribute(
            "href",
            "https://example.org/source",
        );
        expect(screen.getByRole("heading", { name: "What is sent outside SwissRef" })).toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("names the organisation running the shop, with the details set", async () => {
        const shop = {
            name: "Example Shop",
            address: "",
            email: "",
            phone: "",
            website: "shop.example.org",
            uid: "",
        };
        vi.spyOn(api, "get").mockResolvedValue({ data: { ...NOTICE, shop_organisation: shop } });
        const { container } = show();

        expect(await screen.findByRole("heading", { name: "Shop operator" })).toBeInTheDocument();
        expect(screen.getByText("Example Shop")).toBeInTheDocument();
        expect(screen.getByRole("link", { name: "shop.example.org" })).toHaveAttribute(
            "href",
            "https://shop.example.org",
        );
        expect(screen.queryByText("Phone")).not.toBeInTheDocument();
        expect(screen.getByText(/Your IBAN is not shared/)).toBeInTheDocument();
        await expectNoAxeViolations(container);
    });

    it("says which details the operator has not provided", async () => {
        vi.spyOn(api, "get").mockResolvedValue({
            data: { ...NOTICE, organisation: { name: "", address: "", email: "" }, data_location: "" },
        });
        show();

        expect(await screen.findAllByText("Not yet provided by the operator of this installation.")).toHaveLength(4);
    });

    it("keeps the privacy notice and offers to load the operator again after an error", async () => {
        const get = vi.spyOn(api, "get").mockRejectedValueOnce(new Error("offline"));
        show();

        const retry = await screen.findByRole("button", { name: "Try again" });
        expect(screen.getByRole("heading", { name: "Privacy notice" })).toBeInTheDocument();
        get.mockResolvedValue({ data: NOTICE });
        await userEvent.click(retry);

        expect(await screen.findByText("Example Association")).toBeInTheDocument();
    });
});
