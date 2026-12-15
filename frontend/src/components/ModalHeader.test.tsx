import { act, render, screen } from "@testing-library/react";
import { Modal } from "react-bootstrap";
import { afterEach, describe, expect, it } from "vitest";
import i18n from "../i18n";
import ModalHeader from "./ModalHeader";

describe("ModalHeader", () => {
    afterEach(async () => {
        await i18n.changeLanguage("en");
    });

    it("labels the close button in the language of the interface", async () => {
        await act(() => i18n.changeLanguage("de"));
        render(
            <Modal show onHide={() => {}}>
                <ModalHeader closeButton>
                    <Modal.Title>Titel</Modal.Title>
                </ModalHeader>
            </Modal>,
        );
        expect(await screen.findByRole("button", { name: "Schliessen" })).toBeInTheDocument();
    });
});
