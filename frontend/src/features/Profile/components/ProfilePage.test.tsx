import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import api, { getRequest } from "../../../lib/api";
import { expectNoAxeViolations } from "../../../test/axe";
import { renderWithProviders } from "../../../test/utils";
import ProfilePage from "./ProfilePage";

vi.mock("../../../lib/api", () => {
    const api = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
    return { default: api, api, getRequest: vi.fn() };
});

const profile = {
    id: 9,
    username: "nina",
    first_name: "Nina",
    last_name: "Newbie",
    email: "nina@example.com",
    is_staff: false,
    permissions: [],
    account: { onboarded: true, email_confirmed: true, approval_notifications: "never" },
    referee: {
        address: 12,
        phone: "031 000 00 00",
        mobile: "",
        dob: "1990-04-01",
        iban: "CH00 0000 0000 0000 0000 0",
        share_email: true,
        share_phone: false,
        judomanager_id: null,
        share_mobile: false,
        share_dob: false,
        share_address: false,
    },
};
const home = {
    id: 12,
    street: "Main Street",
    house_number: "4",
    area_code: "3000",
    city: "Bern",
    country: "Switzerland",
};

let responses: Record<string, unknown>;

/** The kinds of push notification offered, as the server lists them. */
function kinds(subscribed: string[] = [], keys = ["invitations", "applications", "attendance"]) {
    return keys.map((key) => ({ key, name: `Name of ${key}`, description: "", subscribed: subscribed.includes(key) }));
}

beforeEach(() => {
    responses = {
        "/api/user/9/": profile,
        "/api/address/12/": home,
        "/api/licenses/": [],
        "/api/notifications/push/": kinds(),
        "/api/notifications/email/": kinds([], ["attendance", "weekly_invitations", "due_invitations"]),
        "/api/calendar/": { enabled: false, url: null },
    };
    (getRequest as Mock).mockImplementation(async (url: string) => {
        if (!(url in responses)) throw new Error(`Unexpected request ${url}`);
        return responses[url];
    });
    (api.patch as Mock).mockResolvedValue({ data: {} });
    (api.post as Mock).mockResolvedValue({ data: {} });
    (api.put as Mock).mockResolvedValue({ data: kinds(["applications"]) });
});

function renderPage() {
    const { router } = renderWithProviders(<ProfilePage pk={9} />, {
        path: "/profile",
        routes: [
            { path: "/events", element: <h1>Events</h1> },
            { path: "/logout", element: <h1>Logged out</h1> },
        ],
        toasts: true,
    });
    return router;
}

/** The card of a section, found by its edit button. */
async function section(title: string) {
    const pen = await screen.findByRole("button", { name: `Edit ${title}` });
    return within(pen.closest(".card") as HTMLElement);
}

describe("ProfilePage", () => {
    it("shows the whole profile", async () => {
        renderPage();
        expect(await screen.findByText("nina@example.com")).toBeInTheDocument();
        // Not by colour alone: an icon goes with the status.
        expect(screen.getByText("Confirmed").querySelector(".bi-check-circle")).toBeInTheDocument();
        // As the language writes it, not as the API sends it.
        expect(screen.getByText("1 Apr 1990")).toBeInTheDocument();
        expect(screen.getByText("031 000 00 00")).toBeInTheDocument();
        expect(screen.getByText(/Main Street 4/)).toBeInTheDocument();
        expect(screen.getByText("CH00 0000 0000 0000 0000 0")).toBeInTheDocument();
        const sharing = await section("Visible to other users");
        expect(sharing.getAllByText("Yes")).toHaveLength(1);
        expect(sharing.getAllByText("No")).toHaveLength(4);
    });

    it("collapses the sections and opens them again", async () => {
        const user = userEvent.setup();
        renderPage();
        const toggle = await screen.findByRole("button", { name: "Bank details" });
        expect(toggle).toHaveAttribute("aria-expanded", "true");
        // Grades and examinations have a page of their own.
        expect(screen.queryByRole("button", { name: "Examinations" })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Grades" })).not.toBeInTheDocument();
        await user.click(toggle);
        expect(toggle).toHaveAttribute("aria-expanded", "false");
        await user.click(toggle);
        expect(toggle).toHaveAttribute("aria-expanded", "true");

        // The pen opens a collapsed section to edit it.
        const contact = screen.getByRole("button", { name: "Contact" });
        await user.click(contact);
        expect(contact).toHaveAttribute("aria-expanded", "false");
        await user.click(screen.getByRole("button", { name: "Edit Contact" }));
        expect(contact).toHaveAttribute("aria-expanded", "true");
        expect(screen.getByLabelText("Phone number")).toBeInTheDocument();
    });

    it("edits one section at a time", async () => {
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("button", { name: "Edit Contact" }));
        const bankPen = screen.getByRole("button", { name: "Edit Bank details" });
        expect(bankPen).toHaveAttribute("aria-disabled", "true");
        expect(bankPen).toHaveAccessibleDescription("Save or cancel “Contact” first.");
        await user.click(bankPen);

        // The pen leads back to the section being edited.
        expect(screen.getByLabelText(/E-mail address/)).toHaveFocus();
        expect(screen.queryByLabelText("IBAN")).not.toBeInTheDocument();

        // Once the contact is saved, the bank details may be edited.
        await user.click(screen.getByRole("button", { name: "Save" }));
        await user.click(await screen.findByRole("button", { name: "Edit Bank details" }));
        expect(await screen.findByLabelText("IBAN")).toBeInTheDocument();
    });

    it("shows the account approvals only to those who may approve accounts", async () => {
        // Staff status alone doesn't count.
        responses["/api/user/9/"] = { ...profile, is_staff: true };
        renderPage();
        const notifications = await section("Notifications");
        expect(await notifications.findByRole("heading", { name: "Push notifications" })).toBeInTheDocument();
        expect(notifications.queryByRole("heading", { name: "Account approvals" })).not.toBeInTheDocument();
        expect(notifications.queryByText("E-mail me when accounts await approval")).not.toBeInTheDocument();
    });

    it("starts with every section open", async () => {
        renderPage();
        await section("Notifications");
        for (const title of [
            "Personal details",
            "Contact",
            "Address",
            "Bank details",
            "Visible to other users",
            "Notifications",
            "Delete account",
        ]) {
            expect(screen.getByRole("button", { name: title })).toHaveAttribute("aria-expanded", "true");
        }
    });

    it("saves the e-mail setting of approvers", async () => {
        responses["/api/user/9/"] = { ...profile, permissions: ["accounts.approve_account"] };
        const user = userEvent.setup();
        renderPage();
        const notifications = await section("Notifications");
        expect(notifications.getByRole("heading", { name: "Account approvals" })).toBeInTheDocument();
        expect(notifications.getByText("Never")).toBeInTheDocument();
        await user.click(notifications.getByRole("button", { name: "Edit Notifications" }));
        await user.selectOptions(
            notifications.getByLabelText("E-mail me when accounts await approval"),
            "Daily digest",
        );
        await user.click(notifications.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/user/9/", { account: { approval_notifications: "daily" } });
        // The notifications that weren't changed aren't saved again.
        expect(api.put).not.toHaveBeenCalled();
    });

    it("takes the date of birth in the format of the language and refuses other text", async () => {
        const user = userEvent.setup();
        renderPage();
        const personal = await section("Personal details");
        await user.click(personal.getByRole("button", { name: "Edit Personal details" }));
        const dob = personal.getByLabelText("Date of birth");
        expect(dob).toHaveValue("01/04/1990");
        await user.clear(dob);
        await user.type(dob, "1990");
        await user.click(personal.getByRole("button", { name: "Save" }));
        expect(dob).toHaveAccessibleDescription(/^Enter the date as \d{2}\/\d{2}\/\d{4}\.$/);
        expect(api.patch).not.toHaveBeenCalled();
        await user.clear(dob);
        await user.type(dob, "2/5/1991");
        await user.click(personal.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith(
            "/api/user/9/",
            expect.objectContaining({ referee: { dob: "1991-05-02", judomanager_id: null } }),
        );
    });

    it("edits the phone numbers", async () => {
        const user = userEvent.setup();
        renderPage();
        const contact = await section("Contact");
        await user.click(contact.getByRole("button", { name: "Edit Contact" }));
        expect(contact.getByLabelText("Phone number")).toHaveValue("031 000 00 00");
        await user.type(contact.getByLabelText("Mobile phone number"), "079 000 00 00");
        await user.click(contact.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/user/9/", {
            email: "nina@example.com",
            referee: { phone: "031 000 00 00", mobile: "079 000 00 00" },
        });
        expect(await contact.findByRole("button", { name: "Edit Contact" })).toBeInTheDocument();
        expect(contact.queryByRole("textbox")).not.toBeInTheDocument();
    });

    it("can't remove the e-mail address, only replace it", async () => {
        const user = userEvent.setup();
        renderPage();
        const contact = await section("Contact");
        await user.click(contact.getByRole("button", { name: "Edit Contact" }));
        await user.clear(contact.getByLabelText(/E-mail address/));
        await user.click(contact.getByRole("button", { name: "Save" }));

        expect(await contact.findByText("This field is required.")).toBeInTheDocument();
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("shows the new address waiting for confirmation", async () => {
        responses["/api/user/9/"] = {
            ...profile,
            account: { ...profile.account, pending_email: "nina@new.example.com" },
        };
        renderPage();
        expect(await screen.findByText("nina@example.com")).toBeInTheDocument();
        expect(
            screen.getByText("nina@new.example.com replaces it once you confirm it with the link we sent there."),
        ).toBeInTheDocument();
    });

    it("requires the name", async () => {
        const user = userEvent.setup();
        renderPage();
        const personal = await section("Personal details");
        await user.click(personal.getByRole("button", { name: "Edit Personal details" }));
        await user.clear(personal.getByLabelText(/First name/));
        await user.click(personal.getByRole("button", { name: "Save" }));

        expect(await personal.findByText("This field is required.")).toBeInTheDocument();
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("shows the errors of the server", async () => {
        (api.patch as Mock).mockRejectedValue(
            Object.assign(new Error("Bad request"), {
                isAxiosError: true,
                response: { status: 400, data: { referee: { iban: ["Enter a valid IBAN."] } } },
            }),
        );
        const user = userEvent.setup();
        renderPage();
        const bank = await section("Bank details");
        await user.click(bank.getByRole("button", { name: "Edit Bank details" }));
        await user.click(bank.getByRole("button", { name: "Save" }));

        expect(await bank.findByText("Enter a valid IBAN.")).toBeInTheDocument();
        expect(bank.getByLabelText("IBAN")).toHaveClass("is-invalid");
    });

    it("saves the JudoManager ID as a number and refuses other text", async () => {
        const user = userEvent.setup();
        renderPage();
        const personal = await section("Personal details");
        await user.click(personal.getByRole("button", { name: "Edit Personal details" }));
        const id = personal.getByLabelText("JudoManager ID");
        await user.type(id, "12a");
        await user.click(personal.getByRole("button", { name: "Save" }));
        expect(await personal.findByText("Enter digits only.", { selector: ".invalid-feedback" })).toBeInTheDocument();
        expect(api.patch).not.toHaveBeenCalled();

        await user.clear(id);
        await user.type(id, "4711");
        await user.click(personal.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith(
            "/api/user/9/",
            expect.objectContaining({ referee: expect.objectContaining({ judomanager_id: 4711 }) }),
        );
    });

    it("changes what other users may see", async () => {
        const user = userEvent.setup();
        renderPage();
        const sharing = await section("Visible to other users");
        await user.click(sharing.getByRole("button", { name: "Edit Visible to other users" }));
        await user.click(sharing.getByLabelText("My e-mail address"));
        await user.click(sharing.getByLabelText("My address"));
        await user.click(sharing.getByRole("button", { name: "Save" }));

        expect(api.patch).toHaveBeenCalledWith("/api/user/9/", {
            referee: {
                share_email: false,
                share_phone: false,
                share_mobile: false,
                share_dob: false,
                share_address: true,
            },
        });
    });

    it("confirms the save", async () => {
        const user = userEvent.setup();
        renderPage();
        const bank = await section("Bank details");
        await user.click(bank.getByRole("button", { name: "Edit Bank details" }));
        await user.click(bank.getByRole("button", { name: "Save" }));
        expect(await screen.findByText("“Bank details” was saved.")).toBeInTheDocument();
    });

    it("asks before leaving a section with changes", async () => {
        const user = userEvent.setup();
        const router = renderPage();
        const bank = await section("Bank details");
        await user.click(bank.getByRole("button", { name: "Edit Bank details" }));
        await user.type(bank.getByLabelText("IBAN"), "1");
        await router.navigate("/events");

        const dialog = await screen.findByRole("dialog", { name: "Leave without saving?" });
        expect(router.state.location.pathname).toBe("/profile");
        await user.click(within(dialog).getByRole("button", { name: "Discard changes" }));
        expect(await screen.findByRole("heading", { name: "Events" })).toBeInTheDocument();
    });

    it("leaves an unchanged section without asking", async () => {
        const user = userEvent.setup();
        const router = renderPage();
        await user.click(await screen.findByRole("button", { name: "Edit Bank details" }));
        await router.navigate("/events");
        expect(await screen.findByRole("heading", { name: "Events" })).toBeInTheDocument();
    });

    it("discards changes on cancel", async () => {
        const user = userEvent.setup();
        renderPage();
        const bank = await section("Bank details");
        await user.click(bank.getByRole("button", { name: "Edit Bank details" }));
        await user.clear(bank.getByLabelText("IBAN"));
        await user.click(bank.getByRole("button", { name: "Cancel" }));

        expect(bank.getByText("CH00 0000 0000 0000 0000 0")).toBeInTheDocument();
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("updates the address", async () => {
        const user = userEvent.setup();
        renderPage();
        const address = await section("Address");
        await user.click(address.getByRole("button", { name: "Edit Address" }));
        expect(address.getByLabelText("Street")).toHaveValue("Main Street");
        await user.clear(address.getByLabelText("City"));
        await user.click(address.getByRole("button", { name: "Save" }));
        expect(await address.findByText("This field is required.")).toBeInTheDocument();

        await user.type(address.getByLabelText("City"), "Biel");
        await user.click(address.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/address/12/", {
            street: "Main Street",
            house_number: "4",
            area_code: "3000",
            city: "Biel",
            country: "Switzerland",
        });
    });

    it("requires the street and the city of the address", async () => {
        const user = userEvent.setup();
        renderPage();
        const address = await section("Address");
        await user.click(address.getByRole("button", { name: "Edit Address" }));
        await user.clear(address.getByLabelText("Street"));
        await user.clear(address.getByLabelText("City"));
        await user.click(address.getByRole("button", { name: "Save" }));
        expect(await address.findAllByText("This field is required.")).toHaveLength(2);
        expect(address.getByLabelText("Street")).toHaveAttribute("aria-invalid", "true");
        expect(address.getByLabelText("City")).toHaveAttribute("aria-invalid", "true");
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("saves the address without house number, postal code and country", async () => {
        const user = userEvent.setup();
        renderPage();
        const address = await section("Address");
        await user.click(address.getByRole("button", { name: "Edit Address" }));
        for (const field of ["House number", "Postal code", "Country"]) {
            await user.clear(address.getByLabelText(field));
        }
        await user.click(address.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/address/12/", {
            street: "Main Street",
            house_number: "",
            area_code: "",
            city: "Bern",
            country: "",
        });
        expect(address.queryByText("This field is required.")).not.toBeInTheDocument();
    });

    it("removes the address once all its fields are emptied", async () => {
        const user = userEvent.setup();
        renderPage();
        const address = await section("Address");
        await user.click(address.getByRole("button", { name: "Edit Address" }));
        for (const field of ["Street", "House number", "Postal code", "City", "Country"]) {
            await user.clear(address.getByLabelText(field));
        }
        await user.click(address.getByRole("button", { name: "Save" }));
        expect(api.patch).toHaveBeenCalledWith("/api/user/9/", { referee: { address: null } });
    });

    it("creates an address for users without one", async () => {
        responses["/api/user/9/"] = { ...profile, referee: { ...profile.referee, address: null } };
        const user = userEvent.setup();
        renderPage();
        const address = await section("Address");
        expect(address.getByText("Not given")).toBeInTheDocument();
        await user.click(address.getByRole("button", { name: "Edit Address" }));
        await user.type(address.getByLabelText("Street"), "Lake Road");
        await user.type(address.getByLabelText("City"), "Thun");
        await user.click(address.getByRole("button", { name: "Save" }));

        expect(api.post).toHaveBeenCalledWith("/api/address/", {
            street: "Lake Road",
            house_number: "",
            area_code: "",
            city: "Thun",
            country: "",
            personal: true,
        });
    });

    it("names the section on its visible Edit button", async () => {
        renderPage();
        const edit = await screen.findByRole("button", { name: "Edit Personal details" });
        expect(edit).toHaveTextContent(/^Edit Personal details$/);
        // Only "Edit" is visible, the section is for screen readers.
        expect(within(edit).getByText("Personal details")).toHaveClass("visually-hidden");
    });

    it("offers to try again when the profile could not be loaded", async () => {
        delete responses["/api/user/9/"];
        const user = userEvent.setup();
        renderPage();
        expect(await screen.findByText("Your profile could not be loaded.")).toBeInTheDocument();
        expect(screen.queryByRole("status", { name: /Loading/ })).not.toBeInTheDocument();

        responses["/api/user/9/"] = profile;
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText("nina@example.com")).toBeInTheDocument();
    });

    it("offers to try again when the address could not be loaded", async () => {
        delete responses["/api/address/12/"];
        const user = userEvent.setup();
        renderPage();
        expect(await screen.findByText("Your profile could not be loaded.")).toBeInTheDocument();

        responses["/api/address/12/"] = home;
        await user.click(screen.getByRole("button", { name: "Try again" }));
        expect(await screen.findByText(/Main Street 4/)).toBeInTheDocument();
    });

    it("asks the browser for the right phone numbers and leaves the IBAN alone", async () => {
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("button", { name: "Edit Contact" }));
        expect(screen.getByLabelText("Phone number")).toHaveAttribute("autocomplete", "home tel");
        expect(screen.getByLabelText("Mobile phone number")).toHaveAttribute("autocomplete", "mobile tel");
        await user.click(screen.getByRole("button", { name: "Cancel" }));
        await user.click(screen.getByRole("button", { name: "Edit Bank details" }));
        const iban = screen.getByLabelText("IBAN");
        expect(iban).toHaveAttribute("autocomplete", "off");
        expect(iban).toHaveAttribute("spellcheck", "false");
        expect(iban).toHaveAttribute("autocapitalize", "characters");
    });

    it("deletes the own account once its name is typed, then logs out", async () => {
        (api.post as Mock).mockResolvedValue({ status: 204 });
        const user = userEvent.setup();
        renderPage();
        await user.click(await screen.findByRole("button", { name: "Delete account" }));
        expect(screen.getByText(/Your grades and exams are deleted then too/)).toBeInTheDocument();
        await user.click(screen.getByRole("button", { name: "Delete my account" }));
        const modal = await screen.findByRole("dialog", { name: "Delete your account?" });
        const dialog = within(modal);
        await expectNoAxeViolations(modal);
        const button = dialog.getByRole("button", { name: "Delete" });
        await user.type(dialog.getByLabelText("Type Nina Newbie to confirm"), "nina");
        expect(button).toBeDisabled();
        expect(dialog.queryByLabelText("Tell the user by e-mail")).not.toBeInTheDocument();
        await user.clear(dialog.getByLabelText("Type Nina Newbie to confirm"));
        await user.type(dialog.getByLabelText("Type Nina Newbie to confirm"), "Nina Newbie");
        await user.click(button);

        expect(await screen.findByRole("heading", { name: "Logged out" })).toBeInTheDocument();
        expect(api.post).toHaveBeenCalledWith("/api/user/delete/", { confirm: "Nina Newbie" });
    });
});

describe("ProfilePage notifications", () => {
    it("shows the e-mails and push notifications in one section, each under its heading", async () => {
        renderPage();
        const notifications = await section("Notifications");
        const headings = await notifications.findAllByRole("heading", { level: 3 });
        expect(headings.map((heading) => heading.textContent)).toEqual(["E-mail reminders", "Push notifications"]);
        expect(notifications.getByText("The e-mails go to your e-mail address.")).toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "Push notifications" })).not.toBeInTheDocument();
        expect(screen.queryByRole("button", { name: "E-mail reminders" })).not.toBeInTheDocument();
    });

    it("lists the notifications as ticked or unticked items when not editing", async () => {
        responses["/api/notifications/push/"] = kinds(["invitations"]);
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "Push notifications" });
        const items = notifications.getAllByRole("listitem");
        expect(items.length).toBeGreaterThan(0);
        expect(items.some((item) => item.textContent?.endsWith(": Yes"))).toBe(true);
        expect(items.some((item) => item.textContent?.endsWith(": No"))).toBe(true);
        expect(notifications.queryByText("Yes")).not.toBeInTheDocument();
    });

    it("saves which push notifications the user gets", async () => {
        responses["/api/notifications/push/"] = kinds(["invitations"]);
        const user = userEvent.setup();
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "Push notifications" });
        await user.click(notifications.getByRole("button", { name: "Edit Notifications" }));
        expect(notifications.queryByLabelText("When an account awaits approval")).not.toBeInTheDocument();
        expect(notifications.getByLabelText("When I am invited to a competition")).toBeChecked();
        await user.click(notifications.getByLabelText("When I am invited to a competition"));
        await user.click(notifications.getByLabelText("When someone else changes the status of my application"));
        await user.click(notifications.getByRole("button", { name: "Save" }));

        expect(api.put).toHaveBeenCalledWith("/api/notifications/push/", { subscribed: ["applications"] });
        expect(api.put).toHaveBeenCalledTimes(1);
        expect(api.patch).not.toHaveBeenCalled();
    });

    it("keeps a kind offered on both channels apart", async () => {
        responses["/api/notifications/push/"] = kinds(["attendance"]);
        const user = userEvent.setup();
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "Push notifications" });
        await user.click(notifications.getByRole("button", { name: "Edit Notifications" }));
        const [email, push] = notifications.getAllByLabelText(/attendance at a competition I lead/);
        expect(email).not.toBeChecked();
        expect(push).toBeChecked();
        await user.click(email);
        await user.click(notifications.getByRole("button", { name: "Save" }));

        expect(api.put).toHaveBeenCalledWith("/api/notifications/email/", { subscribed: ["attendance"] });
        expect(api.put).toHaveBeenCalledTimes(1);
    });

    it("offers what the server offers, e.g. those about accounts to approvers", async () => {
        responses["/api/notifications/push/"] = kinds([], ["invitations", "pending_accounts", "new_kind"]);
        const user = userEvent.setup();
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "Push notifications" });
        await user.click(notifications.getByRole("button", { name: "Edit Notifications" }));
        expect(notifications.getByLabelText("When an account awaits approval")).not.toBeChecked();
        // A kind the interface doesn't know yet shows its name from the server.
        expect(notifications.getByLabelText("Name of new_kind")).not.toBeChecked();
    });

    it("saves the e-mail reminders", async () => {
        (api.put as Mock).mockResolvedValue({
            data: kinds(["weekly_invitations"], ["attendance", "weekly_invitations", "due_invitations"]),
        });
        const user = userEvent.setup();
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "E-mail reminders" });
        await user.click(notifications.getByRole("button", { name: "Edit Notifications" }));
        await user.click(notifications.getByLabelText("A summary of the competitions I am invited to this week"));
        await user.click(notifications.getByRole("button", { name: "Save" }));

        expect(api.put).toHaveBeenCalledWith("/api/notifications/email/", { subscribed: ["weekly_invitations"] });
        expect(api.put).toHaveBeenCalledTimes(1);
    });

    it("has no e-mail heading while the server offers no e-mails", async () => {
        responses["/api/notifications/email/"] = [];
        renderPage();
        const notifications = await section("Notifications");
        await notifications.findByRole("heading", { name: "Push notifications" });
        expect(screen.queryByText("E-mail reminders")).not.toBeInTheDocument();
    });

    it("tells when the browser can't receive them", async () => {
        renderPage();
        const notifications = await section("Notifications");
        expect(await notifications.findByText(/this browser can't receive push notifications/)).toBeInTheDocument();
        expect(notifications.queryByRole("button", { name: "Turn on for this device" })).not.toBeInTheDocument();
    });
});
