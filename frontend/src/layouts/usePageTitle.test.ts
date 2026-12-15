import { describe, expect, it } from "vitest";
import { pageTitle, shortName, TITLE_NAME_LENGTH } from "./usePageTitle";

describe("pageTitle", () => {
    it("names the page and the app", () => {
        expect(pageTitle("/profile")).toBe("Profile – SwissRef");
        expect(pageTitle("/")).toBe("Overview – SwissRef");
    });

    it("gives both steps of the attendance the name of the flow", () => {
        expect(pageTitle("/competitions/3/attendance")).toBe("Attendance and grades – SwissRef");
        expect(pageTitle("/competitions/3/attendance/grades/")).toBe("Attendance and grades – SwissRef");
    });

    it("has a title for every page, also the worker, the history and the expenses", () => {
        expect(pageTitle("/history")).toBe("Grades and exams – SwissRef");
        expect(pageTitle("/worker/schedules")).toBe("Periodic tasks – SwissRef");
        expect(pageTitle("/worker/history")).toBe("Task runs – SwissRef");
        expect(pageTitle("/events/4/expenses")).toBe("Your expenses – SwissRef");
    });

    it("titles a path no page answers to as not found", () => {
        expect(pageTitle("/nothing/here")).toBe("Page not found – SwissRef");
    });

    it("adds the name of the event, shortened to 25 characters", () => {
        expect(pageTitle("/events/4", "Swiss Open")).toBe("Event: Swiss Open – SwissRef");
        const long = "Ostschweizer Einzelmeisterschaft";
        expect(shortName(long)).toBe("Ostschweizer Einzelmeist…");
        expect(shortName(long)).toHaveLength(TITLE_NAME_LENGTH);
        expect(shortName("  Short ")).toBe("Short");
    });
});
