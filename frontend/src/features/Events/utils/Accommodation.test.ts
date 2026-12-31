import { describe, expect, it, vi, type Mock } from "vitest";
import { downloadFile } from "../../../lib/download";
import { makeEvent, makeOffer } from "../../../test/factories";
import {
    downloadExpenseForm,
    fitToOffer,
    invitedTo,
    localDay,
    offerDays,
    requestErrors,
    requestForm,
    requestInput,
    requestServerErrors,
    stay,
} from "./Accommodation";

vi.mock("../../../lib/download", () => ({ downloadFile: vi.fn() }));

const offer = makeOffer();
const t = (key: string) => key.replace("events:request.", "");
const form = { accommodation: "6", arrival: "2030-11-30", departure: "2030-12-02", remark: "" };

describe("stay", () => {
    it("writes the days there are", () => {
        expect(stay({ arrival: "2030-11-30", departure: null })).toBe("30 Nov 2030");
        expect(stay({ arrival: null, departure: null })).toBe("");
        expect(localDay(null)).toBe("");
        expect(offerDays(undefined)).toEqual({ first: undefined, last: undefined });
    });
});

describe("requestForm", () => {
    const event = { start: "2030-12-01T09:00", end: null };

    it("starts the evening before and ends on the last day", () => {
        expect(requestForm(null, event)).toMatchObject({ arrival: "2030-11-30", departure: "2030-12-01" });
    });

    it("takes over a request without an accommodation or dates", () => {
        const request = { accommodation: null, arrival: null, departure: null, remark: "x" };
        expect(requestForm(request as never, event)).toEqual({
            accommodation: "none",
            arrival: "",
            departure: "",
            remark: "x",
        });
    });

    it("moves the stay into the times of the offer", () => {
        const early = { ...form, arrival: "2030-11-01", departure: "2030-12-31" };
        expect(fitToOffer(early, offer)).toMatchObject({ arrival: "2030-11-30", departure: "2030-12-02" });
        expect(fitToOffer(early, undefined)).toBe(early);
        expect(fitToOffer(early, makeOffer({ start: null, end: null }))).toEqual(early);
    });

    it("sends no dates without an accommodation and null for empty ones", () => {
        for (const accommodation of ["", "none"]) {
            expect(requestInput({ ...form, accommodation })).toMatchObject({ accommodation: null, arrival: null });
        }
        expect(requestInput({ ...form, arrival: "", departure: "" })).toMatchObject({
            accommodation: 6,
            arrival: null,
            departure: null,
        });
    });
});

describe("requestErrors", () => {
    it("asks for a choice and nothing else without an accommodation", () => {
        expect(requestErrors({ ...form, accommodation: "" }, offer, t)).toEqual({ accommodation: "choose" });
        expect(requestErrors({ ...form, accommodation: "none", arrival: "x" }, offer, t)).toEqual({});
    });

    it.each([
        [{ arrival: "2030-11-01" }, { arrival: "notAvailable" }],
        [{ departure: "2030-12-31" }, { departure: "notAvailable" }],
        [{ arrival: "2030-12-02", departure: "2030-12-01" }, { departure: "departureBeforeArrival" }],
        [{ arrival: "", departure: "" }, {}],
    ])("checks %o", (change, expected) => {
        expect(requestErrors({ ...form, ...change }, offer, t)).toEqual(expected);
    });

    it("refuses days it can't read", () => {
        const errors = requestErrors({ ...form, arrival: "soon", departure: "later" }, offer, t);
        expect(Object.keys(errors)).toEqual(["arrival", "departure"]);
    });
});

describe("requestServerErrors", () => {
    const refusal = (status: number, data: unknown) => ({ isAxiosError: true, response: { status, data } });

    it("puts the dialog's fields apart from the rest", () => {
        const error = refusal(400, { arrival: ["Too early."], non_field_errors: ["Closed."] });
        expect(requestServerErrors(error, ["failed"])).toEqual({
            fields: { arrival: ["Too early."] },
            general: ["Closed."],
        });
    });

    it("shows the given message for other failures", () => {
        expect(requestServerErrors(refusal(500, {}), ["failed"])).toEqual({ fields: {}, general: ["failed"] });
    });
});

describe("event helpers", () => {
    it("knows whether the user is invited", () => {
        expect(invitedTo(makeEvent({ competitions: undefined }))).toBe(false);
        expect(invitedTo(makeEvent({ competitions: [] }))).toBe(false);
    });

    it.each([
        [false, false, undefined],
        [true, false, { iban: "1" }],
        [false, true, { address: "1" }],
    ])("downloads the expense form with bank details %s and addresses %s", async (iban, address, params) => {
        (downloadFile as Mock).mockClear();
        await downloadExpenseForm(1, "pdf", iban, address);
        expect(downloadFile).toHaveBeenCalledWith("/api/events/1/expenses/pdf/", "expenses.pdf", params);
    });
});
