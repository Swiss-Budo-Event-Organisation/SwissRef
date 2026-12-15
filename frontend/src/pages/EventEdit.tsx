import { useRecordTitle } from "../layouts/usePageTitle";
import { useTranslation } from "react-i18next";
import NotFound from "../components/NotFound";
import QueryStatus from "../components/QueryStatus";
import EventApplications from "../features/Events/components/EventApplications";
import EventForm from "../features/Events/components/EventForm";
import RetireEvent, { ArchivedEvent } from "../features/Events/components/RetireEvent";
import { EventStatus } from "../features/Events/utils/EventForm";
import { useEditableEventQuery } from "../features/Events/hooks/useEventFormQueries";
import { usePkParam } from "../hooks/usePkParam";

function EventEditor({ pk }: { pk: number }) {
    const { t } = useTranslation(["common", "events"]);
    const query = useEditableEventQuery(pk);
    useRecordTitle(query.data?.name);
    return (
        <QueryStatus
            query={query}
            title={t("titles.editEvent")}
            loadError={t("events:edit.loadError")}
            forbidden={t("events:edit.forbidden")}
        >
            {(event) =>
                event.status === EventStatus.ARCHIVED ? (
                    <ArchivedEvent event={event} />
                ) : (
                    <>
                        <EventForm event={event} />
                        {/* Not part of the form above: its Save buttons don't apply here. */}
                        <section className="border-top pt-4 mb-5">
                            <h2 className="h4 mb-1">{t("events:edit.applications")}</h2>
                            <p className="text-body-secondary mb-3">
                                <i className="bi bi-info-circle" aria-hidden="true" />{" "}
                                {t("events:edit.savedImmediately")}
                            </p>
                            <EventApplications eventId={pk} competitions={event.competitions} />
                        </section>
                        <RetireEvent event={event} />
                    </>
                )
            }
        </QueryStatus>
    );
}

function EventEdit() {
    const id = usePkParam();
    if (id === undefined) return <NotFound />;
    // A new key resets the form when switching to another event.
    return <EventEditor key={id} pk={id} />;
}

export default EventEdit;
