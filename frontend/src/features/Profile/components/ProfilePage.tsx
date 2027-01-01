import type { RefereeProfileType } from "../utils/User";
import { useState } from "react";
import { Stack } from "react-bootstrap";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import i18n from "../../../i18n";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useConfirm } from "../../../hooks/useConfirm";
import { useAddressQuery } from "../../../hooks/useQueries";
import { formatDate } from "../../../lib/helper";
import { createPersonalAddress, updateAddress } from "../../../lib/requests";
import { AddressType } from "../../../lib/types";
import { useProfileQuery } from "../hooks/useUserQueries";
import { canApproveAccounts } from "../../../hooks/usePermissions";
import ProfileSection, { SectionField, SectionGroup, SectionValues } from "./ProfileSection";
import EmailStatus from "../../Accounts/components/EmailStatus";
import PushDevice from "./PushDevice";
import CalendarFeed from "./CalendarFeed";
import DeleteOwnAccount from "./DeleteOwnAccount";
import { getNotifications, NotificationChannel, NotificationKind, saveNotifications } from "../../../lib/push";
import { notificationChoices, updateUser } from "../../Accounts/utils/Accounts";
import { FieldErrors } from "../../../lib/errors";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import { affected, outdate } from "../../../lib/affected";
import { queryKeys } from "../../../lib/queryKeys";
import LoadError from "../../../components/LoadError";

/** The label of a profile field, e.g. "First name". */
const label = (name: string) => i18n.t(`common:fields.${name}` as "common:fields.first_name");

// The sections' fields, as functions so the labels follow the language.
const PERSONAL = (): SectionField[] => [
    { name: "first_name", label: label("first_name"), required: true, autoComplete: "given-name", md: 6 },
    { name: "last_name", label: label("last_name"), required: true, autoComplete: "family-name", md: 6 },
    {
        name: "dob",
        label: label("dob"),
        type: "date",
        autoComplete: "bday",
        md: 6,
        display: (value) =>
            value ? (
                formatDate(String(value))
            ) : (
                <span className="text-body-secondary">{i18n.t("common:notGiven")}</span>
            ),
    },
    { name: "judomanager_id", label: label("judomanager_id"), help: label("judomanager_idHelp"), md: 6 },
];

const ADDRESS = (): SectionField[] => [
    { name: "street", label: label("street"), autoComplete: "address-line1", md: 8 },
    { name: "house_number", label: label("house_number"), autoComplete: "off", md: 4 },
    { name: "area_code", label: label("area_code"), autoComplete: "postal-code", md: 4 },
    { name: "city", label: label("city"), autoComplete: "address-level2", md: 8 },
    { name: "country", label: label("country"), autoComplete: "country-name" },
];

const BANK = (): SectionField[] => [
    {
        name: "iban",
        label: label("iban"),
        help: label("ibanHelp"),
        autoComplete: "off",
        spellCheck: false,
        autoCapitalize: "characters",
    },
];

const SHARE_FIELDS = ["share_email", "share_phone", "share_mobile", "share_dob", "share_address"] as const;

const SHARING = (): SectionField[] =>
    SHARE_FIELDS.map((name) => ({
        name,
        label: label(name),
        type: "switch",
    }));

const APPROVALS = (): SectionField[] => [
    {
        name: "approval_notifications",
        label: i18n.t("user:profile.notifications"),
        type: "select",
        options: notificationChoices(),
        help: i18n.t("user:profile.notificationsHelp"),
        group: "approvals",
    },
];

/**
 * A switch for each kind of notification the user may choose on a channel.
 * The kinds come from the server, so a new one shows up without a change
 * here; its English name is the label until the interface has its own.
 * The field is named after the channel and the kind, as both channels may offer the same kind.
 */
const KINDS = (channel: NotificationChannel, kinds: NotificationKind[]): SectionField[] =>
    kinds.map((kind) => ({
        name: `${channel}.${kind.key}`,
        label: i18n.t(`user:notificationKinds.${kind.key}` as "user:notificationKinds.invitations", {
            defaultValue: kind.name,
        }),
        type: "switch",
        group: channel,
    }));

/** Whether each kind of a channel is chosen, by the name of its field. */
const chosen = (channel: NotificationChannel, kinds: NotificationKind[]): SectionValues =>
    Object.fromEntries(kinds.map((kind) => [`${channel}.${kind.key}`, kind.subscribed]));

/** The JudoManager ID is optional, but a number. */
function validatePersonal(values: SectionValues): FieldErrors {
    if (/^\d{0,9}$/.test(String(values.judomanager_id ?? "").trim())) return {};
    return { judomanager_id: [i18n.t("user:profile.judomanagerIdInvalid")] };
}

/** The address is optional, but once begun it needs a street and a city. */
function validateAddress(values: SectionValues): FieldErrors {
    if (!Object.values(values).some(Boolean)) return {};
    return Object.fromEntries(
        ["street", "city"].filter((name) => !values[name]).map((name) => [name, [i18n.t("form.fieldRequired")]]),
    );
}

function ProfilePage({ pk }: { pk: number }) {
    const { t } = useTranslation(["user", "accounts", "common"]);
    const queryClient = useQueryClient();
    const profileQuery = useProfileQuery(pk);
    const pushQuery = useQuery({
        queryKey: queryKeys.notifications("push"),
        queryFn: ({ signal }) => getNotifications("push", signal),
    });
    const emailQuery = useQuery({
        queryKey: queryKeys.notifications("email"),
        queryFn: ({ signal }) => getNotifications("email", signal),
    });
    // The section being edited: one at a time.
    const [editing, setEditing] = useState<string | null>(null);
    // Whether the section being edited was changed; the page asks before leaving it.
    const [dirty, setDirty] = useState(false);
    const { confirm, dialog } = useConfirm();
    useUnsavedChangesGuard(editing !== null && dirty, confirm);
    const addressId: number | undefined = profileQuery.data?.referee?.address ?? undefined;
    const addressQuery = useAddressQuery(addressId as number, addressId != null);
    if (profileQuery.isError || addressQuery.isError) {
        return (
            <LoadError
                message={t("accounts:onboarding.loadFailed")}
                onRetry={() => (profileQuery.isError ? profileQuery.refetch() : addressQuery.refetch())}
            />
        );
    }
    if (profileQuery.isLoading || profileQuery.data == null || addressQuery.isLoading) {
        return <LoadingIndicator />;
    }
    const data = profileQuery.data;
    const referee: Partial<RefereeProfileType> = data.referee ?? {};
    const address: Partial<AddressType> = addressQuery.data ?? {};

    async function refresh() {
        outdate(queryClient, affected.people());
        // Waited for, so the form closes on the saved values.
        await queryClient.invalidateQueries({ queryKey: queryKeys.fullProfiles() });
        await queryClient.invalidateQueries({ queryKey: queryKeys.addresses() });
    }

    async function save(user: object, refereeData?: object) {
        await updateUser(pk, refereeData ? { ...user, referee: refereeData } : user);
        await refresh();
    }

    async function saveChosen(channel: NotificationChannel, values: SectionValues) {
        const prefix = `${channel}.`;
        const keys = Object.keys(values).filter((name) => name.startsWith(prefix));
        if (keys.every((name) => values[name] === notificationValues[name])) return;
        const kinds = await saveNotifications(
            channel,
            keys.filter((name) => values[name] === true).map((name) => name.slice(prefix.length)),
        );
        queryClient.setQueryData(queryKeys.notifications(channel), kinds);
    }

    /** Saves the groups of the notifications that changed. */
    async function saveNotificationSettings(values: SectionValues) {
        const approvals = values.approval_notifications;
        if (approvals !== undefined && approvals !== notificationValues.approval_notifications) {
            await save({ account: { approval_notifications: approvals } });
        }
        await saveChosen("email", values);
        await saveChosen("push", values);
    }

    async function saveAddress(values: SectionValues) {
        const fields = values as AddressType;
        if (!Object.values(values).some(Boolean)) {
            // Removing the address deletes it.
            if (addressId != null) await updateUser(pk, { referee: { address: null } });
        } else if (addressId != null) {
            await updateAddress(addressId, fields);
        } else {
            await createPersonalAddress(fields);
        }
        await refresh();
    }

    const email: SectionField = {
        name: "email",
        label: label("email"),
        type: "email",
        autoComplete: "email",
        required: true,
        help: t("profile.emailHelp"),
        display: (value) => (
            <EmailStatus
                email={String(value ?? "")}
                confirmed={Boolean(data.account?.email_confirmed)}
                pending={data.account?.pending_email}
            />
        ),
    };
    /** What every section needs to take part in editing one at a time: the others wait meanwhile. */
    const titles = {
        personal: t("profile.personal"),
        contact: t("profile.contact"),
        address: t("common:fields.address"),
        bank: t("profile.bank"),
        sharing: t("profile.sharing"),
        notifications: t("profile.notificationsTitle"),
    };
    function editable(section: keyof typeof titles) {
        return {
            title: titles[section],
            editing: editing === section,
            blockedBy: editing !== null && editing !== section ? titles[editing as keyof typeof titles] : null,
            onEdit: () => setEditing(section),
            onChange: () => setDirty(true),
            onDone: () => {
                setEditing(null);
                setDirty(false);
            },
        };
    }

    // The notifications: account approvals for those who approve them, then e-mails and push.
    const approver = canApproveAccounts(data);
    const emailKinds = emailQuery.data ?? [];
    const pushKinds = pushQuery.data;
    const notificationFields: SectionField[] = [
        ...(approver ? APPROVALS() : []),
        ...KINDS("email", emailKinds),
        ...KINDS("push", pushKinds ?? []),
    ];
    const notificationValues: SectionValues = {
        ...(approver ? { approval_notifications: data.account?.approval_notifications ?? "never" } : {}),
        ...chosen("email", emailKinds),
        ...chosen("push", pushKinds ?? []),
    };
    const notificationGroups: SectionGroup[] = [
        { key: "approvals", title: t("profile.approvalsTitle") },
        { key: "email", title: t("emailNotifications.title"), help: t("emailNotifications.help") },
        { key: "push", title: t("push.title") },
    ];

    const contact: SectionField[] = [
        email,
        { name: "phone", label: label("phone"), type: "tel", autoComplete: "home tel", md: 6 },
        { name: "mobile", label: label("mobile"), type: "tel", autoComplete: "mobile tel", md: 6 },
    ];

    return (
        <>
            <p className="lead text-body-secondary text-break mb-4">
                {data.first_name} {data.last_name} ({data.username})
            </p>
            <Stack gap={2}>
                <ProfileSection
                    {...editable("personal")}
                    fields={PERSONAL()}
                    values={{
                        first_name: data.first_name,
                        last_name: data.last_name,
                        dob: referee.dob,
                        judomanager_id: String(referee.judomanager_id ?? ""),
                    }}
                    validate={validatePersonal}
                    onSave={({ first_name, last_name, dob, judomanager_id }) =>
                        save(
                            { first_name, last_name },
                            { dob: dob || null, judomanager_id: Number(judomanager_id) || null },
                        )
                    }
                />
                <ProfileSection
                    {...editable("contact")}
                    fields={contact}
                    values={{ email: data.email, phone: referee.phone, mobile: referee.mobile }}
                    onSave={({ email, phone, mobile }) => save({ email }, { phone, mobile })}
                />
                <ProfileSection
                    {...editable("address")}
                    fields={ADDRESS()}
                    values={address}
                    validate={validateAddress}
                    onSave={saveAddress}
                    summary={
                        addressQuery.data != null ? (
                            <address className="mb-0">
                                {address.street} {address.house_number}
                                <br />
                                {address.area_code} {address.city}
                                <br />
                                {address.country}
                            </address>
                        ) : (
                            <span className="text-body-secondary">{t("common:notGiven")}</span>
                        )
                    }
                />
                <ProfileSection
                    {...editable("bank")}
                    fields={BANK()}
                    values={{ iban: referee.iban }}
                    onSave={(values) => save({}, values)}
                />
                <ProfileSection
                    {...editable("sharing")}
                    fields={SHARING()}
                    values={Object.fromEntries(SHARE_FIELDS.map((name) => [name, Boolean(referee[name])]))}
                    onSave={(values) => save({}, values)}
                    footer={<p className="text-body-secondary small mt-2 mb-0">{t("common:fields.sharingHelp")}</p>}
                />
                {(notificationFields.length > 0 || pushKinds !== undefined) && (
                    <ProfileSection
                        {...editable("notifications")}
                        fields={notificationFields}
                        groups={notificationGroups}
                        switchList
                        values={notificationValues}
                        onSave={saveNotificationSettings}
                        footer={pushKinds !== undefined && <PushDevice />}
                    />
                )}
                <CalendarFeed />
                <DeleteOwnAccount name={[data.first_name, data.last_name].join(" ").trim() || data.username} />
            </Stack>
            {dialog}
        </>
    );
}

export default ProfilePage;
