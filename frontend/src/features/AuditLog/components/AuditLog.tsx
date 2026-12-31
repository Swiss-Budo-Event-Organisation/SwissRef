import DateField from "../../../components/DateField";
import { type ChangeEvent, useState } from "react";
import { Badge, Button, Col, Form, Row } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import CollapsibleCard from "../../../components/CollapsibleCard";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useCanViewLog } from "../../../hooks/usePermissions";
import { formatDateTime } from "../../../lib/helper";
import { useAuditLogQuery } from "../hooks/useAuditLogQuery";
import {
    ACTIONS,
    type AuditChange,
    type AuditEntry,
    type AuditType,
    type AuditFilter,
    formatValue,
    groupByBatch,
    NO_FILTER,
    SOURCES,
} from "../utils/AuditLog";

/** The kinds of object a log can show, by the code the server uses, with the key of their name. */
const TYPE_LABELS = {
    "auth.user": "types.user",
    "referee.referee": "types.referee",
    "accounts.account": "types.account",
    "competition.grade": "types.grade",
    "referee.examination": "types.examination",
    "helper.address": "types.address",
    "competition.event": "types.event",
    "competition.competition": "types.competition",
    "competition.accommodation": "types.accommodation",
    "competition.accommodationrequest": "types.accommodationRequest",
    "competition.invitation": "types.invitation",
    "competition.invitedreferee": "types.invitedReferee",
    "competition.application": "types.application",
    "competition.expense": "types.expense",
    "competition.expenseday": "types.expenseDay",
    "competition.expensesettings": "types.expenseSettings",
} as const satisfies Record<AuditType, string>;

const ACTION_VARIANTS: Record<string, string> = {
    created: "success",
    updated: "primary",
    archived: "secondary",
    restored: "info",
    deleted: "danger",
    anonymised: "dark",
};

function ActionBadge({ entry }: { entry: AuditEntry }) {
    const { t } = useTranslation("auditLog");
    const variant = ACTION_VARIANTS[entry.action] ?? "secondary";
    const known = (ACTIONS as readonly string[]).includes(entry.action);
    return (
        <Badge bg={variant} text={variant === "info" ? "dark" : undefined}>
            {known ? t(`actions.${entry.action as (typeof ACTIONS)[number]}`) : entry.action_display}
        </Badge>
    );
}

function ChangeText({ change }: { change: AuditChange }) {
    const { t } = useTranslation("auditLog");
    const { label } = change;
    if (change.added?.length || change.removed?.length) {
        return (
            <>
                {change.added?.length ? t("added", { label, items: change.added.join(", ") }) : null}
                {change.added?.length && change.removed?.length ? "; " : null}
                {change.removed?.length ? t("removed", { label, items: change.removed.join(", ") }) : null}
            </>
        );
    }
    const old = formatValue(change.old);
    const value = formatValue(change.new);
    if (change.field === "" || (old === "" && value === "" && !("old" in change))) return <>{label}</>;
    if (old === "") return <>{t("set", { label, new: value || t("noValue") })}</>;
    if (value === "") return <>{t("cleared", { label, old })}</>;
    return <>{t("change", { label, old, new: value })}</>;
}

function Entry({ entry }: { entry: AuditEntry }) {
    return (
        <li className="mb-2">
            <div className="d-flex flex-wrap align-items-center gap-2">
                <ActionBadge entry={entry} />
                <span>
                    <span className="text-body-secondary">{entry.target.label}</span>{" "}
                    <span className="fw-semibold">{entry.target.repr}</span>
                </span>
            </div>
            {entry.changes.length > 0 && (
                <ul className="small text-body-secondary mb-0 ps-4">
                    {entry.changes.map((change, index) => (
                        <li key={`${change.field}-${index}`}>
                            <ChangeText change={change} />
                        </li>
                    ))}
                </ul>
            )}
        </li>
    );
}

/** Whoever made the changes, or where they came from if no user did. */
function Author({ entry }: { entry: AuditEntry }) {
    const { t } = useTranslation("auditLog");
    const source = (SOURCES as readonly string[]).includes(entry.source)
        ? t(`sources.${entry.source as (typeof SOURCES)[number]}`)
        : entry.source_display;
    if (entry.actor?.repr) return <>{`${t("by", { name: entry.actor.repr })} (${source})`}</>;
    return <>{source}</>;
}

function Group({ entries }: { entries: AuditEntry[] }) {
    const first = entries[0];
    return (
        <li className="border-bottom py-2">
            <div className="small text-body-secondary mb-1">
                <time dateTime={first.created}>{formatDateTime(first.created)}</time> · <Author entry={first} />
            </div>
            <ul className="list-unstyled mb-0">
                {entries.map((entry) => (
                    <Entry entry={entry} key={entry.id} />
                ))}
            </ul>
        </li>
    );
}

type FilterProps = { filter: AuditFilter; types: readonly AuditType[]; onChange: (filter: AuditFilter) => void };

function Filters({ filter, types, onChange }: FilterProps) {
    const { t } = useTranslation("auditLog");
    function set(name: keyof AuditFilter) {
        return (e: ChangeEvent<{ value: string }>) => onChange({ ...filter, [name]: e.target.value });
    }
    return (
        <Form as="fieldset" className="mb-3" onSubmit={(e) => e.preventDefault()}>
            <legend className="visually-hidden">{t("filter.legend")}</legend>
            <Row className="g-2 align-items-end">
                <Col xs={6} md>
                    <Form.Label htmlFor="audit-action" className="small mb-0">
                        {t("filter.action")}
                    </Form.Label>
                    <Form.Select id="audit-action" size="sm" value={filter.action} onChange={set("action")}>
                        <option value="">{t("filter.any")}</option>
                        {ACTIONS.map((action) => (
                            <option value={action} key={action}>
                                {t(`actions.${action}`)}
                            </option>
                        ))}
                    </Form.Select>
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="audit-source" className="small mb-0">
                        {t("filter.source")}
                    </Form.Label>
                    <Form.Select id="audit-source" size="sm" value={filter.source} onChange={set("source")}>
                        <option value="">{t("filter.any")}</option>
                        {SOURCES.map((source) => (
                            <option value={source} key={source}>
                                {t(`sources.${source}`)}
                            </option>
                        ))}
                    </Form.Select>
                </Col>
                {types.length > 1 && (
                    <Col xs={12} md>
                        <Form.Label htmlFor="audit-type" className="small mb-0">
                            {t("filter.type")}
                        </Form.Label>
                        <Form.Select id="audit-type" size="sm" value={filter.type} onChange={set("type")}>
                            <option value="">{t("filter.any")}</option>
                            {types.map((type) => (
                                <option value={type} key={type}>
                                    {t(TYPE_LABELS[type])}
                                </option>
                            ))}
                        </Form.Select>
                    </Col>
                )}
                <Col xs={6} md>
                    <Form.Label htmlFor="audit-since" className="small mb-0">
                        {t("filter.since")}
                    </Form.Label>
                    <DateField
                        id="audit-since"
                        size="sm"
                        onlyDays
                        value={filter.since}
                        onChange={(since) => onChange({ ...filter, since })}
                    />
                </Col>
                <Col xs={6} md>
                    <Form.Label htmlFor="audit-until" className="small mb-0">
                        {t("filter.until")}
                    </Form.Label>
                    <DateField
                        id="audit-until"
                        size="sm"
                        onlyDays
                        value={filter.until}
                        onChange={(until) => onChange({ ...filter, until })}
                    />
                </Col>
                <Col xs="auto">
                    <Button
                        variant="outline-secondary"
                        size="sm"
                        disabled={JSON.stringify(filter) === JSON.stringify(NO_FILTER)}
                        onClick={() => onChange(NO_FILTER)}
                    >
                        {t("filter.reset")}
                    </Button>
                </Col>
            </Row>
        </Form>
    );
}

function Entries({ target, types, open }: { target: string; types: readonly AuditType[]; open: boolean }) {
    const { t } = useTranslation("auditLog");
    const [filter, setFilter] = useState<AuditFilter>(NO_FILTER);
    const query = useAuditLogQuery(target, filter, open);
    const filtered = JSON.stringify(filter) !== JSON.stringify(NO_FILTER);
    const entries = query.data?.pages.flatMap((page) => page.results) ?? [];
    return (
        <>
            <Filters filter={filter} types={types} onChange={setFilter} />
            {query.isError ? (
                <LoadError message={t("loadFailed")} onRetry={() => query.refetch()} />
            ) : query.isPending ? (
                <LoadingIndicator size="md" />
            ) : entries.length === 0 ? (
                <p className="text-body-secondary mb-0" role="status">
                    {filtered ? t("emptyFiltered") : t("empty")}
                </p>
            ) : (
                <>
                    <ol className="list-unstyled mb-0">
                        {groupByBatch(entries).map((group) => (
                            <Group entries={group} key={group[0].id} />
                        ))}
                    </ol>
                    {query.hasNextPage && (
                        <Button
                            variant="outline-primary"
                            size="sm"
                            className="mt-3"
                            disabled={query.isFetchingNextPage}
                            onClick={() => query.fetchNextPage()}
                        >
                            {query.isFetchingNextPage ? t("loadingMore") : t("showMore")}
                        </Button>
                    )}
                </>
            )}
        </>
    );
}

type AuditLogProps = {
    /** The object whose log (and that of what belongs to it) is shown, e.g. "competition.event:3". */
    target: string;
    /** The kinds of object the log may hold, to filter by. */
    types: readonly AuditType[];
    className?: string;
};

/**
 * The change log of an object, for staff members only: a card collapsed
 * until opened, which then loads the last 20 changes, with older ones on
 * request.
 */
function AuditLog({ target, types, className }: AuditLogProps) {
    const { t } = useTranslation("auditLog");
    const canViewLog = useCanViewLog();
    const [open, setOpen] = useState(false);
    if (!canViewLog) return null;
    return (
        <div className={className}>
            <CollapsibleCard title={t("title")} open={open} onToggle={setOpen}>
                <Entries target={target} types={types} open={open} />
            </CollapsibleCard>
        </div>
    );
}

export default AuditLog;
