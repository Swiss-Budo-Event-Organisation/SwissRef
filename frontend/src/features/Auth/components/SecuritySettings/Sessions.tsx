import { useState } from "react";
import { Badge, ListGroup } from "react-bootstrap";
import CollapsibleCard from "../../../../components/CollapsibleCard";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import LoadError from "../../../../components/LoadError";
import LoadingIndicator from "../../../../components/LoadingIndicator";
import SubmitButton from "../../../../components/SubmitButton";
import { endOtherSessions, endSessions, errorMessage, UserSession } from "../../../../lib/allauth";
import { formatDateTime } from "../../../../lib/helper";
import { describeUserAgent } from "../../../../lib/userAgent";
import { useReloadSessions, useSessionsQuery } from "../../hooks/useSessionsQuery";
import { Confirm, date } from "./shared";

/** Logins from before the list was kept have no address. */
const UNKNOWN_IP = "0.0.0.0";

function useDeviceName() {
    const { t } = useTranslation("auth");
    return (session: UserSession) => {
        const { browser, system } = describeUserAgent(session.user_agent);
        if (browser && system) return t("security.sessions.device", { browser, system });
        return browser ?? system ?? t("security.sessions.unknownDevice");
    };
}

function Session({ session, confirm }: { session: UserSession; confirm: Confirm }) {
    const { t } = useTranslation(["auth", "common"]);
    const reload = useReloadSessions();
    const name = useDeviceName()(session);
    const [busy, setBusy] = useState(false);

    async function end() {
        if (
            !(await confirm({
                title: t("security.sessions.endTitle", { name }),
                body: t("security.sessions.endBody"),
                confirmLabel: t("security.sessions.end"),
            }))
        )
            return;
        setBusy(true);
        try {
            const res = await endSessions([session.id]);
            if (res.status === 200) toast.success(t("security.sessions.ended", { name }));
            else toast.error(errorMessage(res, t("security.sessions.endFailed")));
        } catch {
            toast.error(t("security.sessions.endFailed"));
        } finally {
            setBusy(false);
            reload();
        }
    }

    const ip = session.ip && session.ip !== UNKNOWN_IP ? session.ip : null;
    return (
        <ListGroup.Item as="li" className="d-flex flex-wrap align-items-center gap-2">
            <div className="me-auto">
                <strong>{name}</strong>{" "}
                {session.is_current && (
                    <Badge bg="info" text="dark">
                        {t("security.sessions.current")}
                    </Badge>
                )}
                <div className="small text-body-secondary">
                    {session.is_current
                        ? t("security.sessions.inUse")
                        : t("security.sessions.lastUsed", {
                              used: formatDateTime(new Date(session.last_seen_at * 1000)),
                          })}{" "}
                    {ip
                        ? t("security.sessions.statusWithIp", { created: date(session.created_at), ip })
                        : t("security.sessions.status", { created: date(session.created_at) })}
                </div>
            </div>
            {!session.is_current && (
                <SubmitButton
                    type="button"
                    size="sm"
                    variant="outline-danger"
                    busy={busy}
                    busyLabel={t("security.sessions.loggingOut")}
                    onClick={end}
                    aria-label={t("security.sessions.endName", {
                        name,
                        used: formatDateTime(new Date(session.last_seen_at * 1000)),
                    })}
                >
                    {t("security.sessions.end")}
                </SubmitButton>
            )}
        </ListGroup.Item>
    );
}

/**
 * Where the user is logged in. Each other session can be logged out, or all
 * of them at once; this device gets new tokens then.
 */
function Sessions({ confirm }: { confirm: Confirm }) {
    const { t } = useTranslation(["auth", "common"]);
    const query = useSessionsQuery();
    const reload = useReloadSessions();
    const [busy, setBusy] = useState(false);

    async function endOthers() {
        if (
            !(await confirm({
                title: t("security.sessions.confirmTitle"),
                body: t("security.sessions.confirmBody"),
                confirmLabel: t("security.sessions.logOut"),
            }))
        )
            return;
        setBusy(true);
        try {
            const res = await endOtherSessions();
            if (res.status === 200) toast.success(t("security.sessions.done"));
            else toast.error(errorMessage(res, t("security.sessions.failed")));
        } catch {
            toast.error(t("security.sessions.failed"));
        } finally {
            setBusy(false);
            reload();
        }
    }

    // This device first, then the most recent logins.
    const sessions = [...(query.data ?? [])].sort(
        (a, b) => Number(b.is_current) - Number(a.is_current) || b.created_at - a.created_at,
    );
    const others = sessions.filter((session) => !session.is_current).length;

    return (
        <CollapsibleCard title={t("security.sessions.title")} defaultOpen>
            <p>{t("security.sessions.intro")}</p>
            {query.isError && !query.isFetching ? (
                <LoadError message={t("security.sessions.loadFailed")} onRetry={() => query.refetch()} />
            ) : query.data === undefined ? (
                <LoadingIndicator />
            ) : (
                <ListGroup as="ul" className="mb-3" aria-label={t("security.sessions.title")}>
                    {sessions.map((session) => (
                        <Session key={session.id} session={session} confirm={confirm} />
                    ))}
                </ListGroup>
            )}
            <SubmitButton
                type="button"
                variant="outline-danger"
                busy={busy}
                busyLabel={t("security.sessions.loggingOut")}
                onClick={endOthers}
                disabled={query.data !== undefined && others === 0}
            >
                {t("security.sessions.logOut")}
            </SubmitButton>
        </CollapsibleCard>
    );
}

export default Sessions;
