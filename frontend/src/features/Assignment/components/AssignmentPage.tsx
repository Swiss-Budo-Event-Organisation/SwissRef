import { useState } from "react";
import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Navigate, useSearchParams } from "react-router-dom";
import QueryStatus from "../../../components/QueryStatus";
import { useRefereesQuery } from "../../../hooks/useQueries";
import { extractDay } from "../../../lib/helper";
import { queryKeys } from "../../../lib/queryKeys";
import { useAssignmentOptionsQuery, useAssignmentQuery } from "../hooks/useAssignmentQueries";
import { parseIds } from "../utils/Assignment";
import AssignmentGrid from "./AssignmentGrid";

/** The grid of the competitions picked in the address: referees in rows, competitions in columns. */
function AssignmentPage() {
    const { t } = useTranslation(["assignment", "common"]);
    const [params] = useSearchParams();
    const ids = parseIds(params.get("competitions"));
    const [added, setAdded] = useState<number[]>([]);
    const [addedGroups, setAddedGroups] = useState<number[]>([]);
    const query = useAssignmentQuery(ids, added, addedGroups);
    const referees = useRefereesQuery();
    const options = useAssignmentOptionsQuery();
    if (ids.length === 0) return <Navigate to="/assignment" replace />;
    const title = t("common:titles.assignmentGrid");
    const days = query.data ? [...new Set(query.data.competitions.map((c) => extractDay(c.start)))] : [];

    return (
        <QueryStatus query={query} title={title} loadError={t("grid.loadFailed")} forbidden={t("grid.forbidden")}>
            {(data) => (
                <div className="mb-5">
                    <h1 className="mb-1">{title}</h1>
                    <p className="text-body-secondary">
                        {t("grid.summary", { count: data.competitions.length, days: days.join(", ") })}
                    </p>
                    {options.data?.can_assign === false && <Alert variant="warning">{t("grid.forbidden")}</Alert>}
                    <AssignmentGrid
                        data={data}
                        referees={referees.data ?? []}
                        groups={options.data?.groups ?? []}
                        added={added}
                        addedGroups={addedGroups}
                        onAddReferee={(id) => setAdded((current) => [...new Set([...current, id])])}
                        onAddGroup={(id) => setAddedGroups((current) => [...new Set([...current, id])])}
                        onRemoveAdded={(id) => setAdded((current) => current.filter((r) => r !== id))}
                        gridKey={queryKeys.assignment(ids, added, addedGroups)}
                    />
                </div>
            )}
        </QueryStatus>
    );
}

export default AssignmentPage;
