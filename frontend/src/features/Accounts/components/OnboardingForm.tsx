import DateField from "../../../components/DateField";
import { invalidDateMessage, isDay } from "../../../lib/helper";
import type { RefereeProfileType } from "../../Profile/utils/User";
import { FormEvent, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQueryClient } from "@tanstack/react-query";
import { Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import FormField from "../../../components/FormField";
import LoadingIndicator from "../../../components/LoadingIndicator";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useProfileQuery } from "../../Profile/hooks/useUserQueries";
import { useAddressQuery } from "../../../hooks/useQueries";
import { createPersonalAddress, updateAddress } from "../../../lib/requests";
import { AddressType } from "../../../lib/types";
import { updateUser } from "../utils/Accounts";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { affected, outdate } from "../../../lib/affected";
import { queryKeys } from "../../../lib/queryKeys";
import LoadError from "../../../components/LoadError";
import ErrorSummary from "../../../components/ErrorSummary";

type OptionalField = {
    name: "phone" | "mobile" | "dob" | "iban";
    type: string;
    autoComplete?: string;
    spellCheck?: boolean;
    autoCapitalize?: string;
};

const OPTIONAL: OptionalField[] = [
    { name: "phone", type: "tel", autoComplete: "home tel" },
    { name: "mobile", type: "tel", autoComplete: "mobile tel" },
    { name: "dob", type: "date", autoComplete: "bday" },
    { name: "iban", type: "text", autoComplete: "off", spellCheck: false, autoCapitalize: "characters" },
];

const SHARING = ["share_email", "share_phone", "share_mobile", "share_dob", "share_address"] as const;

const ADDRESS: { name: keyof AddressType; md: number; autoComplete: string; required?: boolean }[] = [
    { name: "street", md: 8, autoComplete: "address-line1", required: true },
    { name: "house_number", md: 4, autoComplete: "off" },
    { name: "area_code", md: 4, autoComplete: "postal-code" },
    { name: "city", md: 8, autoComplete: "address-level2", required: true },
    { name: "country", md: 12, autoComplete: "country-name" },
];

/**
 * The first step after the first login: the name is required, everything
 * else may be left empty and added later.
 */
function OnboardingForm({ pk }: { pk: number }) {
    const { t } = useTranslation(["accounts", "common"]);
    const profile = useProfileQuery(pk);
    const queryClient = useQueryClient();
    const navigate = useNavigate();
    const [errors, setErrors] = useState<FieldErrors>({});
    const [saving, setSaving] = useState(false);
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    const addressId: number | undefined = profile.data?.referee?.address ?? undefined;
    const address = useAddressQuery(addressId as number, addressId != null);

    if (profile.isError || address.isError) {
        return (
            <LoadError
                message={t("onboarding.loadFailed")}
                onRetry={() => (profile.isError ? profile.refetch() : address.refetch())}
            />
        );
    }
    if (profile.isLoading || profile.data == null || address.isLoading) return <LoadingIndicator />;
    const data = profile.data;
    const referee: Partial<RefereeProfileType> = data.referee ?? {};
    const current: Partial<AddressType> = address.data ?? {};

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const text = (name: string) => String(form.get(name) ?? "").trim();
        const required = { first_name: text("first_name"), last_name: text("last_name") };
        const addressData = Object.fromEntries(ADDRESS.map(({ name }) => [name, text(name)])) as AddressType;
        // The address is optional, but once begun it needs a street and a city.
        const hasAddress = Object.values(addressData).some(Boolean);
        const missing = [
            ...Object.entries(required),
            ...(hasAddress
                ? ADDRESS.filter((field) => field.required).map(({ name }) => [name, addressData[name]])
                : []),
        ].filter(([, value]) => !value);
        const dob = text("dob");
        const unreadable = dob !== "" && !isDay(dob);
        if (missing.length || unreadable) {
            setErrors({
                ...Object.fromEntries(missing.map(([name]) => [name, [t("common:form.fieldRequired")]])),
                ...(unreadable ? { dob: [invalidDateMessage()] } : {}),
            });
            return;
        }
        const refereeData: Record<string, string | boolean | null> = {};
        for (const { name } of OPTIONAL) refereeData[name] = text(name);
        refereeData.dob = refereeData.dob || null;
        for (const name of SHARING) refereeData[name] = form.get(name) === "on";
        setSaving(true);
        try {
            if (hasAddress) {
                if (addressId != null) await updateAddress(addressId, addressData);
                else await createPersonalAddress(addressData);
            }
            await updateUser(pk, { ...required, referee: refereeData, account: { onboarded: true } });
            outdate(queryClient, affected.people());
            await queryClient.invalidateQueries({ queryKey: queryKeys.fullProfiles() });
            await queryClient.invalidateQueries({ queryKey: queryKeys.addresses() });
            navigate("/");
        } catch (error) {
            setErrors(fieldErrors(error));
        } finally {
            setSaving(false);
        }
    }

    return (
        <>
            <h1>
                {data.first_name ? t("onboarding.welcomeName", { name: data.first_name }) : t("onboarding.welcome")}
            </h1>
            <p className="text-body-secondary">{t("onboarding.intro")}</p>
            <Form ref={formRef} onSubmit={handleSubmit} noValidate>
                <ErrorSummary messages={errors.general} />
                <Row xs={1} md={2}>
                    <FormField
                        id="onboarding-first_name"
                        label={t("common:fields.first_name")}
                        errors={errors.first_name}
                        required
                    >
                        <Form.Control
                            name="first_name"
                            defaultValue={data.first_name}
                            autoComplete="given-name"
                            required
                            isInvalid={Boolean(errors.first_name)}
                            disabled={saving}
                        />
                    </FormField>
                    <FormField
                        id="onboarding-last_name"
                        label={t("common:fields.last_name")}
                        errors={errors.last_name}
                        required
                    >
                        <Form.Control
                            name="last_name"
                            defaultValue={data.last_name}
                            autoComplete="family-name"
                            required
                            isInvalid={Boolean(errors.last_name)}
                            disabled={saving}
                        />
                    </FormField>
                    {OPTIONAL.map(({ name, type, autoComplete, spellCheck, autoCapitalize }) => (
                        <FormField
                            key={name}
                            id={`onboarding-${name}`}
                            label={t(`common:fields.${name}`)}
                            errors={errors[name]}
                            help={name === "iban" ? t("common:fields.ibanHelp") : undefined}
                        >
                            {type === "date" ? (
                                <DateField
                                    name={name}
                                    autoComplete={autoComplete}
                                    defaultValue={referee[name] ?? ""}
                                    isInvalid={Boolean(errors[name])}
                                    disabled={saving}
                                />
                            ) : (
                                <Form.Control
                                    name={name}
                                    type={type}
                                    autoComplete={autoComplete}
                                    spellCheck={spellCheck}
                                    autoCapitalize={autoCapitalize}
                                    defaultValue={referee[name] ?? ""}
                                    isInvalid={Boolean(errors[name])}
                                    disabled={saving}
                                />
                            )}
                        </FormField>
                    ))}
                </Row>
                <fieldset className="mb-3">
                    <legend className="h6">{t("common:fields.address")}</legend>
                    <Row>
                        {ADDRESS.map(({ name, md, autoComplete, required }) => (
                            <FormField
                                key={name}
                                id={`onboarding-${name}`}
                                label={t(`common:fields.${name}`)}
                                md={md}
                                errors={errors[name]}
                            >
                                <Form.Control
                                    name={name}
                                    autoComplete={autoComplete}
                                    defaultValue={current[name] ?? ""}
                                    required={required}
                                    isInvalid={Boolean(errors[name])}
                                    disabled={saving}
                                />
                            </FormField>
                        ))}
                    </Row>
                    <Form.Text muted>{t("common:fields.addressHelp")}</Form.Text>
                </fieldset>
                <fieldset className="mb-3">
                    <legend className="h6">{t("common:fields.sharing")}</legend>
                    {SHARING.map((name) => (
                        <Form.Check
                            key={name}
                            type="switch"
                            id={`onboarding-${name}`}
                            name={name}
                            label={t(`common:fields.${name}`)}
                            defaultChecked={Boolean(referee[name])}
                            disabled={saving}
                        />
                    ))}
                    <Form.Text muted>{t("common:fields.sharingHelp")}</Form.Text>
                </fieldset>
                <SubmitButton busy={saving} busyLabel={t("common:saving")}>
                    {t("onboarding.submit")}
                </SubmitButton>
            </Form>
        </>
    );
}

export default OnboardingForm;
