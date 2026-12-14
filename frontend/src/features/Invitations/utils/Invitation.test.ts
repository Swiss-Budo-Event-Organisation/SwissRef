import { describe, expect, it } from "vitest";
import {
    addCopyEmail,
    headReferee,
    invitationConflicts,
    InvitationForm,
    invitationPayload,
    invitedGroups,
    payloadSnapshot,
    roleOf,
    RoleOption,
    rolesFor,
    setRole,
    setTravelGroup,
    setTravelGroups,
    toggleReferee,
    travelGroupOf,
} from "./Invitation";

const form: InvitationForm = {
    referees: [
        { referee: 1, role: "referee" },
        { referee: 2, role: "referee" },
    ],
    subject: " Invitation ",
    message: "Hi",
    copyUsers: [],
    copyEmails: [],
    travelGroups: 0,
};

describe("invitation form", () => {
    it("selects referees as referees and deselects them", () => {
        expect(toggleReferee(form, 3).referees).toEqual([
            { referee: 1, role: "referee" },
            { referee: 2, role: "referee" },
            { referee: 3, role: "referee" },
        ]);
        expect(toggleReferee(form, 1).referees).toEqual([{ referee: 2, role: "referee" }]);
    });

    it("clears the head referee when deselecting them", () => {
        const withHead = setRole(form, 2, "head_referee");
        expect(headReferee(withHead)).toBe(2);
        expect(headReferee(toggleReferee(withHead, 2))).toBeNull();
        expect(headReferee(toggleReferee(withHead, 1))).toBe(2);
    });

    it("sets the role of a referee", () => {
        const changed = setRole(form, 2, "observer");
        expect(roleOf(changed, 2)).toBe("observer");
        expect(roleOf(changed, 1)).toBe("referee");
        expect(roleOf(changed, 3)).toBeNull();
        // Others may have the same role.
        expect(roleOf(setRole(changed, 1, "observer"), 2)).toBe("observer");
    });

    it("invites a referee given a role", () => {
        expect(setRole(form, 5, "candidate").referees).toContainEqual({ referee: 5, role: "candidate" });
    });

    it("keeps one head referee and makes the previous one a referee", () => {
        const first = setRole(form, 1, "head_referee");
        const second = setRole(first, 2, "head_referee");
        expect(second.referees).toEqual([
            { referee: 1, role: "referee" },
            { referee: 2, role: "head_referee" },
        ]);
        expect(headReferee(second)).toBe(2);
        // Other roles leave the head referee alone.
        expect(headReferee(setRole(second, 1, "observer"))).toBe(2);
    });

    it("sends each referee once with their role and trims the subject", () => {
        const twice = { ...form, referees: [...form.referees, { referee: 1, role: "observer" as const }] };
        expect(invitationPayload(setRole(twice, 2, "head_referee"))).toEqual({
            referees: [
                { referee: 1, role: "referee" },
                { referee: 2, role: "head_referee" },
            ],
            subject: "Invitation",
            message: "Hi",
            copy_users: [],
            copy_emails: [],
            travel_groups: 0,
        });
    });

    it("groups the invited referees by role, each by name", () => {
        const names = new Map([
            [1, "Zoe"],
            [2, "Anna"],
            [3, "Mia"],
            [4, "Ben"],
        ]);
        let invited = toggleReferee(toggleReferee(form, 3), 4);
        invited = setRole(setRole(invited, 3, "head_referee"), 4, "exam_candidate");
        expect(invitedGroups(invited, names)).toEqual([
            { role: "head_referee", label: "Head referee", referees: [{ id: 3, name: "Mia" }] },
            {
                role: "referee",
                label: "Referees",
                referees: [
                    { id: 2, name: "Anna" },
                    { id: 1, name: "Zoe" },
                ],
            },
            { role: "exam_candidate", label: "Exam candidates", referees: [{ id: 4, name: "Ben" }] },
        ]);
        expect(invitedGroups({ ...form, referees: [] }, names)).toEqual([]);
    });

    it("adds valid e-mail addresses once", () => {
        const added = addCopyEmail(form, " office@example.ch ");
        expect(added).toMatchObject({ copyEmails: ["office@example.ch"] });
        expect(addCopyEmail(added as InvitationForm, "Office@Example.ch")).toBe("This address was already added.");
        expect(addCopyEmail(form, "office@example")).toBe("Enter a valid e-mail address.");
    });

    it("compares payloads regardless of the order of choice", () => {
        const one = invitationPayload({ ...form, copyUsers: [3, 4], copyEmails: ["a@example.ch", "b@example.ch"] });
        const other = invitationPayload({
            ...form,
            referees: [...form.referees].reverse(),
            copyUsers: [4, 3],
            copyEmails: ["b@example.ch", "a@example.ch"],
        });
        expect(payloadSnapshot(one)).toBe(payloadSnapshot(other));
        expect(payloadSnapshot(one)).not.toBe(payloadSnapshot({ ...one, message: "Hello" }));
        expect(payloadSnapshot(one)).not.toBe(payloadSnapshot(invitationPayload(toggleReferee(form, 1))));
    });
});

describe("roles for a referee", () => {
    const roles: RoleOption[] = [
        { value: "head_referee", label: "Head referee" },
        { value: "observer", label: "Observer" },
        { value: "referee", label: "Referee" },
    ];
    const observers = new Set([1]);
    const values = (options: RoleOption[]) => options.map((r) => r.value);

    it("offers the observer role only to members of an observer group", () => {
        expect(values(rolesFor(roles, observers, 1, "referee"))).toEqual(["head_referee", "observer", "referee"]);
        expect(values(rolesFor(roles, observers, 2, "referee"))).toEqual(["head_referee", "referee"]);
        expect(values(rolesFor(roles, observers, 2, null))).toEqual(["head_referee", "referee"]);
    });

    it("keeps the observer role of a referee who is one already", () => {
        expect(values(rolesFor(roles, observers, 2, "observer"))).toEqual(["head_referee", "observer", "referee"]);
    });
});

describe("invitation conflicts", () => {
    const conflicts = [{ referee: 8, name: "Jane Roe", appointments: [] }];
    const refusal = (status: number, data: unknown) => ({ response: { status, data } });

    it("reads the conflicts of the refusal", () => {
        expect(invitationConflicts(refusal(409, { code: "invitation_conflicts", conflicts }))).toEqual(conflicts);
    });

    it("is null for other refusals", () => {
        expect(invitationConflicts(refusal(409, { code: "event_archived", detail: "Archived" }))).toBeNull();
        expect(invitationConflicts(refusal(400, { code: "invitation_conflicts", conflicts }))).toBeNull();
        expect(invitationConflicts(new Error("Network Error"))).toBeNull();
    });

    it("leaves the acknowledgement out of the snapshot", () => {
        const payload = invitationPayload(form);
        expect(payloadSnapshot({ ...payload, acknowledge_conflicts: true })).toBe(payloadSnapshot(payload));
    });
});

describe("travel groups", () => {
    it("puts referees into groups and sends them", () => {
        const grouped = setTravelGroup(setTravelGroups(form, 2), 1, 2);
        expect(travelGroupOf(grouped, 1)).toBe(2);
        expect(travelGroupOf(grouped, 2)).toBeNull();
        expect(invitationPayload(grouped)).toMatchObject({
            referees: [
                { referee: 1, role: "referee", travel_group: 2 },
                { referee: 2, role: "referee" },
            ],
            travel_groups: 2,
        });
    });

    it("takes referees out of groups that no longer exist", () => {
        const grouped = setTravelGroup(setTravelGroups(form, 3), 1, 3);
        const fewer = setTravelGroups(grouped, 2);
        expect(travelGroupOf(fewer, 1)).toBeNull();
        expect(setTravelGroups(form, 99).travelGroups).toBe(20);
        expect(setTravelGroups(form, -1).travelGroups).toBe(0);
    });

    it("keeps the group when the role changes", () => {
        const grouped = setTravelGroup(setTravelGroups(form, 1), 1, 1);
        expect(travelGroupOf(setRole(grouped, 1, "observer"), 1)).toBe(1);
    });
});
