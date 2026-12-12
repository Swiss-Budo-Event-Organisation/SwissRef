import { ChangeEvent, FormEvent, useRef, useState } from "react";
import { Alert, Button, Card, Form } from "react-bootstrap";
import { Link, useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { extractDay } from "../../../lib/helper";
import { useConfirm } from "../../../hooks/useConfirm";
import { useUnsavedChangesGuard } from "../../../hooks/useUnsavedChangesGuard";
import SubmitButton from "../../../components/SubmitButton";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { useLicenseQuery, useRefereesQuery } from "../../../hooks/useQueries";
import { errorDetail, httpStatus, responseData } from "../../../lib/errors";
import { useCategoriesQuery, useLocationsQuery, useSaveEventMutation } from "../hooks/useEventFormQueries";
import {
    AccommodationForm,
    buildEventPayload,
    CompetitionDayForm,
    EditableEventType,
    emptyAccommodation,
    emptyCompetitionDay,
    emptyErrors,
    emptyEventForm,
    eventToForm,
    EventForm as EventFormState,
    EventFormErrors,
    EventStatus,
    formChanged,
    hasErrors,
    invitedDaysWithChangedCategories,
    nextCompetitionDay,
    parseServerErrors,
    SELECTABLE_STATUSES,
    STATUS_NAMES,
    validateEventForm,
} from "../utils/EventForm";
import AccommodationFields from "./AccommodationFields";
import CompetitionDayFields from "./CompetitionDayFields";
import LocationFields from "./LocationFields";
import FormField from "../../../components/FormField";
import { summaryItems } from "../utils/EventFormSummary";

/** Where to go after saving: the event's detail page or its edit page. */
type NextPage = "detail" | "edit";

type SaveRequest = { payload: ReturnType<typeof buildEventPayload>; next: NextPage };

type Props = {
    /** The event to edit; without it a new event is created. */
    event?: EditableEventType;
};

function EventForm({ event }: Props) {
    const { t } = useTranslation(["events", "common"]);
    const editing = event !== undefined;
    /** The form as last loaded or saved, to tell whether leaving would lose changes. */
    const [initial, setInitial] = useState<EventFormState>(() => (event ? eventToForm(event) : emptyEventForm()));
    const [form, setForm] = useState<EventFormState>(initial);
    const [errors, setErrors] = useState<EventFormErrors>(emptyErrors);
    const navigate = useNavigate();
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, hasErrors(errors));

    // Ask before leaving with unsaved changes, but not on the way out after saving.
    const { confirm, dialog } = useConfirm();
    const { allowLeaving } = useUnsavedChangesGuard(formChanged(initial, form), confirm, undefined, {
        title: t("form.discardTitle"),
        body: t("form.discardBody"),
    });

    const locations = useLocationsQuery();
    const categories = useCategoriesQuery();
    const referees = useRefereesQuery();
    const licenses = useLicenseQuery();

    // Without any locations there is nothing to choose from.
    const noLocations = locations.isSuccess && locations.data.length === 0;
    const locationMode = noLocations ? "new" : form.locationMode;

    const mutation = useSaveEventMutation<SaveRequest>(event?.id, {
        onSuccess: (saved, { next }) => {
            toast.success(editing ? t("form.saved", { name: saved.name }) : t("form.created", { name: saved.name }));
            if (next === "edit" && editing) {
                // Stay here; new days now have an id.
                const reloaded = eventToForm(saved);
                setInitial(reloaded);
                setForm(reloaded);
                setErrors(emptyErrors());
            } else {
                allowLeaving();
                navigate(next === "detail" ? `/events/${saved.id}` : `/events/${saved.id}/edit`);
            }
        },
        onError: (error) => {
            const status = httpStatus(error);
            if (status === 400) {
                setErrors(parseServerErrors(responseData(error)));
            } else if (status === 403) {
                const fallback = editing ? t("form.forbiddenEdit") : t("form.forbiddenCreate");
                setErrors({ ...emptyErrors(), general: [errorDetail(error) ?? fallback] });
            } else {
                setErrors({ ...emptyErrors(), general: [t("form.saveFailed")] });
            }
        },
    });

    const queries = [locations, categories, referees, licenses];
    if (queries.some((q) => q.isLoading)) return <LoadingIndicator />;
    if (queries.some((q) => q.isError)) {
        return <Alert variant="danger">{t("form.loadFailed")}</Alert>;
    }

    const disabled = mutation.isPending;
    const options = {
        categories: categories.data ?? [],
        referees: referees.data ?? [],
        licenses: licenses.data ?? [],
    };

    const update = (patch: Partial<EventFormState>) => setForm((prev) => ({ ...prev, ...patch }));
    const eventField = (field: "name" | "info" | "status") => ({
        value: form[field],
        onChange: (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
            update({ [field]: e.target.value }),
        isInvalid: Boolean(errors.event[field]),
        disabled,
    });

    function updateDay(index: number, patch: Partial<CompetitionDayForm>) {
        setForm((prev) => ({
            ...prev,
            competitions: prev.competitions.map((day, i) => (i === index ? { ...day, ...patch } : day)),
        }));
    }

    function insertDayAfter(index: number) {
        setForm((prev) => {
            const competitions = [...prev.competitions];
            competitions.splice(index + 1, 0, nextCompetitionDay(prev.competitions[index]));
            return { ...prev, competitions };
        });
        // Errors are stored by position, so they no longer line up.
        setErrors((prev) => ({ ...prev, competitions: {} }));
    }

    function addDay() {
        setForm((prev) => {
            const last = prev.competitions[prev.competitions.length - 1];
            const day = last ? nextCompetitionDay(last) : emptyCompetitionDay();
            return { ...prev, competitions: [...prev.competitions, day] };
        });
    }

    function removeDay(index: number) {
        setForm((prev) => ({ ...prev, competitions: prev.competitions.filter((_, i) => i !== index) }));
        setErrors((prev) => ({ ...prev, competitions: {} }));
    }

    function updateAccommodation(index: number, patch: Partial<AccommodationForm>) {
        setForm((prev) => ({
            ...prev,
            accommodations: prev.accommodations.map((a, i) => (i === index ? { ...a, ...patch } : a)),
        }));
    }

    function addAccommodation() {
        setForm((prev) => ({ ...prev, accommodations: [...prev.accommodations, emptyAccommodation()] }));
    }

    function removeAccommodation(index: number) {
        setForm((prev) => ({ ...prev, accommodations: prev.accommodations.filter((_, i) => i !== index) }));
        setErrors((prev) => ({ ...prev, accommodations: {} }));
    }

    async function handleSubmit(e: FormEvent) {
        e.preventDefault();
        const current = { ...form, locationMode };
        const found = validateEventForm(current);
        setErrors(found);
        if (hasErrors(found)) return;
        // Each submit button names the page to show after saving.
        const submitter = (e.nativeEvent as SubmitEvent).submitter;
        const next: NextPage = submitter?.dataset.next === "edit" ? "edit" : "detail";
        const changed = invitedDaysWithChangedCategories(event, initial, current);
        if (changed.length > 0) {
            const confirmed = await confirm({
                title: t("form.categoriesChangedTitle"),
                body: t("form.categoriesChangedBody", {
                    days: changed.map((day) => extractDay(day.date)).join(", "),
                }),
                confirmLabel: t("form.categoriesChangedConfirm"),
                variant: "primary",
            });
            if (!confirmed) return;
        }
        mutation.mutate({ payload: buildEventPayload(current), next });
    }

    const items = summaryItems(errors, form, locationMode);
    // An archived event keeps its status unless another one is chosen.
    const statusOptions =
        form.status === String(EventStatus.ARCHIVED)
            ? [...SELECTABLE_STATUSES, EventStatus.ARCHIVED]
            : SELECTABLE_STATUSES;

    return (
        <Form ref={formRef} noValidate onSubmit={handleSubmit} className="mb-5">
            <h1 className="mb-4">
                {editing ? t("form.editTitle", { name: event.name }) : t("common:titles.newEvent")}
            </h1>

            {(errors.general.length > 0 || items.length > 0) && (
                <Alert variant="danger" tabIndex={-1} data-error-summary>
                    {errors.general.map((message) => (
                        <div key={message}>{message}</div>
                    ))}
                    {items.length > 0 && (
                        <>
                            <div className="fw-semibold">{t("form.correct", { count: items.length })}</div>
                            <ul className="mb-0">
                                {items.map(({ key, target, text }) => (
                                    <li key={key}>
                                        {target ? (
                                            <Button
                                                variant="link"
                                                className="alert-link p-0 align-baseline text-start"
                                                onClick={() => document.getElementById(target)?.focus()}
                                            >
                                                {text}
                                            </Button>
                                        ) : (
                                            text
                                        )}
                                    </li>
                                ))}
                            </ul>
                        </>
                    )}
                </Alert>
            )}

            <Card className="mb-4" as="section" aria-label={t("form.event")}>
                <Card.Header as="h2" className="h6">
                    {t("form.event")}
                </Card.Header>
                <Card.Body>
                    <FormField id="event-name" label={t("form.name")} required errors={errors.event.name}>
                        <Form.Control type="text" placeholder={t("form.namePlaceholder")} {...eventField("name")} />
                    </FormField>
                    <FormField id="event-info" label={t("day.info")} errors={errors.event.info}>
                        <Form.Control as="textarea" rows={3} {...eventField("info")} />
                    </FormField>
                    <FormField
                        id="event-status"
                        label={t("form.status")}
                        errors={errors.event.status}
                        help={t("form.statusHelp")}
                    >
                        <Form.Select {...eventField("status")}>
                            {statusOptions.map((value) => (
                                <option key={value} value={String(value)}>
                                    {t(`eventStatus.${STATUS_NAMES[value]}`)}
                                </option>
                            ))}
                        </Form.Select>
                    </FormField>

                    <LocationFields
                        form={form}
                        setForm={setForm}
                        errors={errors}
                        locations={locations.data ?? []}
                        locationMode={locationMode}
                        noLocations={noLocations}
                        disabled={disabled}
                    />
                </Card.Body>
            </Card>

            <h2 className="h4 mb-3">{t("form.days")}</h2>
            {form.competitions.map((day, index) => (
                <CompetitionDayFields
                    key={day.key}
                    day={day}
                    index={index}
                    errors={errors.competitions[index] ?? {}}
                    options={options}
                    disabled={disabled}
                    canRemove={form.competitions.length > 1}
                    onChange={(patch) => updateDay(index, patch)}
                    onCopy={() => insertDayAfter(index)}
                    onRemove={() => removeDay(index)}
                />
            ))}
            <Button variant="outline-primary" className="mb-4" onClick={addDay} disabled={disabled}>
                <i className="bi bi-plus-lg" aria-hidden="true" /> {t("form.addDay")}
            </Button>

            <h2 className="h4 mb-2">{t("accommodation.heading")}</h2>
            <p className="text-body-secondary">{t("accommodation.intro")}</p>
            {form.accommodations.map((accommodation, index) => (
                <AccommodationFields
                    key={accommodation.key}
                    accommodation={accommodation}
                    index={index}
                    errors={errors.accommodations[index] ?? {}}
                    disabled={disabled}
                    onChange={(patch) => updateAccommodation(index, patch)}
                    onRemove={() => removeAccommodation(index)}
                />
            ))}
            <Button variant="outline-primary" className="mb-4" onClick={addAccommodation} disabled={disabled}>
                <i className="bi bi-plus-lg" aria-hidden="true" /> {t("accommodation.add")}
            </Button>

            <div className="d-flex flex-wrap justify-content-end gap-2 border-top pt-3">
                <Link to={editing ? `/events/${event.id}` : "/events"} className="btn btn-secondary me-auto">
                    {t("common:actions.cancel")}
                </Link>
                <Button type="submit" variant="outline-primary" disabled={disabled} data-next="edit">
                    {t("form.saveAndContinue")}
                </Button>
                <SubmitButton busy={disabled} busyLabel={t("common:saving")} data-next="detail">
                    {t("common:actions.save")}
                </SubmitButton>
            </div>
            {dialog}
        </Form>
    );
}

export default EventForm;
