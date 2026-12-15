import { describe, expect, it } from "vitest";
import { shouldRetry } from "./queryClient";

const failed = (status: number) => ({ response: { status } });

describe("shouldRetry", () => {
    it.each([401, 403, 404, 429])("does not retry a %i", (status) => {
        expect(shouldRetry(0, failed(status))).toBe(false);
    });

    it("retries a server error three times", () => {
        expect(shouldRetry(0, failed(503))).toBe(true);
        expect(shouldRetry(2, failed(500))).toBe(true);
        expect(shouldRetry(3, failed(500))).toBe(false);
    });

    it("retries when there was no answer", () => {
        expect(shouldRetry(1, new Error("Network Error"))).toBe(true);
    });
});
