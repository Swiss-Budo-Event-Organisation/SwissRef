import { describe, expect, it } from "vitest";
import { competition, grid, row } from "../test/fixtures";
import { fill, groupBy, isPicked, overlaps, parseIds, payload, pickCounts, rowWarning, toggled } from "./Assignment";

describe("overlaps", () => {
    it("is true for times that intersect", () => {
        const [a, b] = grid().competitions;
        expect(overlaps(a, b)).toBe(true);
    });

    it("is false when one competition starts as the other ends", () => {
        const a = competition({ start: "2030-03-14T09:00:00Z", end: "2030-03-14T12:00:00Z" });
        const b = competition({ start: "2030-03-14T12:00:00Z", end: "2030-03-14T15:00:00Z" });
        expect(overlaps(a, b)).toBe(false);
    });
});

describe("toggled and isPicked", () => {
    const anna = row({ picked: [1] });

    it("picks and unpicks over what is saved", () => {
        const picked = toggled(anna, 2, new Map());
        expect(isPicked(anna, 2, picked)).toBe(true);
        const unpicked = toggled(anna, 1, picked);
        expect(isPicked(anna, 1, unpicked)).toBe(false);
        expect(isPicked(anna, 2, unpicked)).toBe(true);
    });

    it("drops a change that restores the saved pick", () => {
        const once = toggled(anna, 2, new Map());
        expect(toggled(anna, 2, once).size).toBe(0);
    });
});

describe("rowWarning", () => {
    const { competitions, referees } = grid();

    it("is null for a referee picked once or never", () => {
        expect(rowWarning(referees[1], competitions, new Map())).toBeNull();
        expect(rowWarning(row({ picked: [1] }), competitions, new Map())).toBeNull();
    });

    it("lists the competitions and the overlapping pairs of a double pick", () => {
        const warning = rowWarning(referees[0], competitions, new Map())!;
        expect(warning.picked.map((c) => c.id)).toEqual([1, 2]);
        expect(warning.overlapping).toHaveLength(1);
    });

    it("warns about a double pick without overlap too", () => {
        const late = [
            competitions[0],
            competition({ id: 3, start: "2030-03-14T15:00:00Z", end: "2030-03-14T18:00:00Z" }),
        ];
        const warning = rowWarning(row({ picked: [1, 3] }), late, new Map())!;
        expect(warning.overlapping).toHaveLength(0);
    });

    it("counts an overlapping appointment outside the grid", () => {
        const outside = {
            competition: 99,
            event: 5,
            event_name: "Zurich Cup",
            start: "2030-03-14T09:30:00+01:00",
            end: "2030-03-14T11:00:00+01:00",
            status: 2,
            status_display: "Invited",
        };
        const warning = rowWarning(row({ picked: [1], outside_appointments: [outside] }), competitions, new Map());
        expect(warning?.outside).toHaveLength(1);
        expect(rowWarning(row({ picked: [], outside_appointments: [outside] }), competitions, new Map())).toBeNull();
    });
});

describe("fill", () => {
    it("tells whether enough referees are picked", () => {
        const c = competition({ needed: 2 });
        expect([0, 2, 3].map((n) => fill(c, n))).toEqual(["open", "full", "over"]);
        expect(fill(competition({ needed: null }), 5)).toBe("unknown");
    });
});

describe("pickCounts and payload", () => {
    const { competitions, referees } = grid();

    it("count and send all picks, with the changes", () => {
        const changes = toggled(referees[1], 1, new Map());
        expect(pickCounts(referees, competitions, changes)).toEqual(
            new Map([
                [1, 2],
                [2, 1],
            ]),
        );
        expect(payload(referees, competitions, changes)).toEqual({ competitions: { 1: [1, 2], 2: [1] } });
    });
});

describe("parseIds and groupBy", () => {
    it("reads ids from the address and drops the rest", () => {
        expect(parseIds("3,1,x,3,-2,")).toEqual([3, 1]);
        expect(parseIds(null)).toEqual([]);
    });

    it("groups in order of appearance", () => {
        expect([...groupBy([1, 2, 3, 4], (n) => n % 2)]).toEqual([
            [1, [1, 3]],
            [0, [2, 4]],
        ]);
    });
});
