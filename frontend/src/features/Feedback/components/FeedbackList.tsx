import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { toast } from "react-toastify";
import CollapsibleCard from "../../../components/CollapsibleCard";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { useConfirm } from "../../../hooks/useConfirm";
import { errorMessages } from "../../../lib/errors";
import { formatDateTime } from "../../../lib/helper";
import { queryKeys } from "../../../lib/queryKeys";
import { CRITERIA, deleteFeedback, FeedbackFilter, FeedbackType, listFeedback, ratingText } from "../utils/Feedback";

type EntryProps = {
    entry: FeedbackType;
    /** The entry is about the user, who needn't be named. */
    ownEntry: boolean;
    onDelete: () => void;
};

/** One entry: the referee, the contest, what was rated and the comment. */
function Entry({ entry, ownEntry, onDelete }: EntryProps) {
    const { t } = useTranslation(["feedback", "common"]);
    const contest = [
        entry.mat !== null && `${t("mat")} ${entry.mat}`,
        entry.contest_number !== null && `${t("contestNumber")} ${entry.contest_number}`,
        entry.contest_label,
    ].filter(Boolean);
    const about = <span className="visually-hidden"> {t("about", { referee: entry.referee_name })}</span>;
    return (
        <li className="border-bottom py-2">
            {!ownEntry && <h3 className="h6 mb-0">{entry.referee_name}</h3>}
            <p className="small text-body-secondary mb-1">
                {[
                    ...contest,
                    t("by", { author: entry.author_name ?? t("unknownAuthor") }),
                    formatDateTime(entry.created),
                ].join(" · ")}
            </p>
            <dl className="row small mb-1">
                {CRITERIA.map((criterion) => {
                    const value = entry[criterion.name];
                    return (
                        value !== null && (
                            <div key={criterion.name} className="col-12 col-md-6 d-flex gap-2">
                                <dt>{t(`criteria.${criterion.name}`)}</dt>
                                <dd className="mb-0">{ratingText(t, criterion, value)}</dd>
                            </div>
                        )
                    );
                })}
            </dl>
            {entry.comment && <p className="mb-1 text-break text-pre-line">{entry.comment}</p>}
            {(entry.can_edit || entry.can_delete) && (
                <div className="d-flex gap-2">
                    {entry.can_edit && (
                        <Link to={`/feedback/${entry.id}/edit`} className="btn btn-sm btn-outline-primary">
                            {t("common:actions.edit")}
                            {about}
                        </Link>
                    )}
                    {entry.can_delete && (
                        <Button variant="outline-danger" size="sm" onClick={onDelete}>
                            {t("common:actions.delete")}
                            {about}
                        </Button>
                    )}
                </div>
            )}
        </li>
    );
}

type EntriesProps = {
    entries: FeedbackType[];
    ownEntry?: boolean;
};

/** The entries one below the other, with the buttons to change them. */
export function FeedbackEntries({ entries, ownEntry = false }: EntriesProps) {
    const { t } = useTranslation(["feedback", "common"]);
    const queryClient = useQueryClient();
    const { confirm, dialog } = useConfirm();
    const remove = useMutation({
        mutationFn: deleteFeedback,
        onSuccess: () => {
            toast.success(t("deleted"));
            return queryClient.invalidateQueries({ queryKey: ["feedback"] });
        },
        onError: (error) => errorMessages(error, t("deleteFailed")).forEach((message) => toast.error(message)),
    });

    async function askToDelete(entry: FeedbackType) {
        const sure = await confirm({
            title: t("deleteTitle", { referee: entry.referee_name }),
            body: t("deleteBody"),
            confirmLabel: t("common:actions.delete"),
        });
        if (sure) remove.mutate(entry.id);
    }

    return (
        <>
            <ul className="list-unstyled mb-0">
                {entries.map((entry) => (
                    <Entry key={entry.id} entry={entry} ownEntry={ownEntry} onDelete={() => askToDelete(entry)} />
                ))}
            </ul>
            {dialog}
        </>
    );
}

type Props = {
    filter: FeedbackFilter;
    className?: string;
};

/**
 * The contest feedback the user may read that matches the filter, in a card
 * that starts closed; shown once there is any.
 */
function FeedbackList({ filter, className = "mt-4" }: Props) {
    const { t } = useTranslation("feedback");
    const query = useQuery({
        queryKey: queryKeys.feedbackList(filter),
        queryFn: ({ signal }) => listFeedback(filter, signal),
        // Entries arrive from phones at any time.
        staleTime: 0,
    });

    if (query.isPending) return <LoadingIndicator size="md" />;
    if (query.isError) {
        return <LoadError className={className} message={t("listFailed")} onRetry={() => query.refetch()} />;
    }
    const { count, results } = query.data;
    if (count === 0) return null;
    return (
        <div className={className}>
            <CollapsibleCard title={`${t("title")} (${count})`}>
                <FeedbackEntries entries={results} />
                {count > results.length && (
                    <p className="small text-body-secondary mt-2 mb-0">{t("latestOnly", { shown: results.length })}</p>
                )}
            </CollapsibleCard>
        </div>
    );
}

export default FeedbackList;
