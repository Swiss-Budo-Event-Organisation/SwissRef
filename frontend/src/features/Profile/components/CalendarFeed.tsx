import { useRef } from "react";
import { Alert, Button, Form, Stack } from "react-bootstrap";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import CollapsibleCard from "../../../components/CollapsibleCard";
import CopyButton from "../../../components/CopyButton";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { CalendarFeed as Feed, getCalendarFeed, resetCalendarFeed, setCalendarFeed } from "../../../lib/calendar";
import { queryKeys } from "../../../lib/queryKeys";

/**
 * Turns the user's calendar feed on or off and shows its URL to subscribe
 * to in a calendar app. A new URL replaces the old one, which stops working.
 */
function CalendarFeed() {
    const { t } = useTranslation(["user", "common"]);
    const queryClient = useQueryClient();
    const field = useRef<HTMLInputElement>(null);
    const { confirm, dialog } = useConfirm();
    const query = useQuery({ queryKey: queryKeys.calendarFeed(), queryFn: ({ signal }) => getCalendarFeed(signal) });
    const saved = (feed: Feed) => queryClient.setQueryData(queryKeys.calendarFeed(), feed);
    const toggle = useMutation({ mutationFn: setCalendarFeed, onSuccess: saved });
    const reset = useMutation({ mutationFn: resetCalendarFeed, onSuccess: saved });
    const failed = toggle.isError || reset.isError;

    async function newLink() {
        const ok = await confirm({
            title: t("calendar.resetTitle"),
            body: <p>{t("calendar.resetBody")}</p>,
            confirmLabel: t("calendar.reset"),
            variant: "warning",
        });
        if (ok) reset.mutate();
    }

    let body;
    if (query.isError) {
        body = (
            <Alert variant="danger" className="d-flex flex-wrap align-items-center gap-2 mb-0">
                <span className="me-auto">{t("calendar.loadFailed")}</span>
                <Button variant="outline-danger" size="sm" onClick={() => query.refetch()}>
                    {t("common:actions.tryAgain")}
                </Button>
            </Alert>
        );
    } else if (query.data === undefined) {
        body = <p className="text-body-secondary mb-0">{t("calendar.loading")}</p>;
    } else if (!query.data.enabled || !query.data.url) {
        body = (
            <>
                <p className="text-body-secondary">{t("calendar.intro")}</p>
                <SubmitButton
                    type="button"
                    busy={toggle.isPending}
                    busyLabel={t("calendar.switching")}
                    onClick={() => toggle.mutate(true)}
                >
                    {t("calendar.turnOn")}
                </SubmitButton>
            </>
        );
    } else {
        const url = query.data.url;
        body = (
            <>
                <p className="text-body-secondary">{t("calendar.help")}</p>
                <Form.Group controlId="calendar-feed-url" className="mb-2">
                    <Form.Label>{t("calendar.url")}</Form.Label>
                    <Form.Control ref={field} type="text" value={url} readOnly onFocus={(e) => e.target.select()} />
                </Form.Group>
                <Stack direction="horizontal" gap={2} className="flex-wrap">
                    <CopyButton text={url} what={t("calendar.url")} target={field} />
                    <SubmitButton
                        type="button"
                        variant="outline-secondary"
                        size="sm"
                        busy={reset.isPending}
                        busyLabel={t("calendar.switching")}
                        onClick={newLink}
                    >
                        {t("calendar.reset")}
                    </SubmitButton>
                    <SubmitButton
                        type="button"
                        variant="outline-secondary"
                        size="sm"
                        busy={toggle.isPending}
                        busyLabel={t("calendar.switching")}
                        onClick={() => toggle.mutate(false)}
                    >
                        {t("calendar.turnOff")}
                    </SubmitButton>
                </Stack>
                <p className="text-body-secondary small mt-2 mb-0">{t("calendar.private")}</p>
            </>
        );
    }

    return (
        <CollapsibleCard title={t("calendar.title")} defaultOpen>
            {body}
            {failed && (
                <Alert variant="danger" className="mt-2 mb-0">
                    {t("calendar.failed")}
                </Alert>
            )}
            {dialog}
        </CollapsibleCard>
    );
}

export default CalendarFeed;
