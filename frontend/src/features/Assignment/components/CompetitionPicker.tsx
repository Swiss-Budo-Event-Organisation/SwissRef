import { useState } from "react";
import { Alert, Button, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import QueryStatus from "../../../components/QueryStatus";
import { extractDay, formatTimeRange } from "../../../lib/helper";
import { useAssignmentCompetitionsQuery } from "../hooks/useAssignmentQueries";
import { AssignmentChoice, dayOf, groupBy, MAX_GRID_COMPETITIONS } from "../utils/Assignment";

/** The competitions of the days from today on, by day and event, to tick the ones to plan together. */
function CompetitionPicker() {
    const { t } = useTranslation(["assignment", "common"]);
    const navigate = useNavigate();
    const [day, setDay] = useState("");
    const [category, setCategory] = useState("");
    const [selected, setSelected] = useState<ReadonlySet<number>>(new Set());
    const [start, setStart] = useState("");
    const [end, setEnd] = useState("");
    const query = useAssignmentCompetitionsQuery({ start, end });
    const title = t("common:titles.assignment");

    return (
        <QueryStatus query={query} title={title} loadError={t("picker.loadFailed")}>
            {(competitions) => {
                const categories = [...new Set(competitions.flatMap((c) => c.categories))].sort((a, b) =>
                    a.localeCompare(b),
                );
                const inCategory = competitions.filter((c) => !category || c.categories.includes(category));
                const days = [...new Set(inCategory.map((c) => dayOf(c.start)))];
                const shown = inCategory.filter((c) => !day || dayOf(c.start) === day);
                const byDay = groupBy(shown, (c) => dayOf(c.start));
                const toggle = (id: number) =>
                    setSelected((current) => {
                        const next = new Set(current);
                        if (!next.delete(id)) next.add(id);
                        return next;
                    });
                const chosen = competitions.filter((c) => selected.has(c.id));
                const full = chosen.length >= MAX_GRID_COMPETITIONS;
                return (
                    <>
                        <h1 className="mb-1">{title}</h1>
                        <p className="text-body-secondary">{t("picker.intro")}</p>
                        <div className="d-flex flex-wrap gap-3 mb-3">
                            <Form.Group>
                                <Form.Label htmlFor="assignment-start">{t("picker.start")}</Form.Label>
                                <Form.Control
                                    id="assignment-start"
                                    type="date"
                                    value={start}
                                    max={end || undefined}
                                    onChange={(e) => setStart(e.target.value)}
                                />
                            </Form.Group>
                            <Form.Group>
                                <Form.Label htmlFor="assignment-end">{t("picker.end")}</Form.Label>
                                <Form.Control
                                    id="assignment-end"
                                    type="date"
                                    value={end}
                                    min={start || undefined}
                                    onChange={(e) => setEnd(e.target.value)}
                                />
                            </Form.Group>
                        </div>
                        <p className="text-body-secondary small">{t("picker.range")}</p>
                        {competitions.length === 0 ? (
                            <Alert variant="info">{t("picker.none")}</Alert>
                        ) : (
                            <>
                                <div className="d-flex flex-wrap gap-3 mb-3">
                                    <Form.Group style={{ minWidth: "14rem" }}>
                                        <Form.Label htmlFor="assignment-category">{t("picker.category")}</Form.Label>
                                        <Form.Select
                                            id="assignment-category"
                                            value={category}
                                            onChange={(e) => {
                                                setCategory(e.target.value);
                                                setDay("");
                                            }}
                                        >
                                            <option value="">{t("picker.allCategories")}</option>
                                            {categories.map((name) => (
                                                <option key={name} value={name}>
                                                    {name}
                                                </option>
                                            ))}
                                        </Form.Select>
                                    </Form.Group>
                                    <Form.Group style={{ minWidth: "14rem" }}>
                                        <Form.Label htmlFor="assignment-day">{t("picker.day")}</Form.Label>
                                        <Form.Select
                                            id="assignment-day"
                                            value={day}
                                            onChange={(e) => setDay(e.target.value)}
                                        >
                                            <option value="">{t("picker.allDays")}</option>
                                            {days.map((d) => (
                                                <option key={d} value={d}>
                                                    {extractDay(d)}
                                                </option>
                                            ))}
                                        </Form.Select>
                                    </Form.Group>
                                </div>
                                {shown.length === 0 && <Alert variant="info">{t("picker.noneInCategory")}</Alert>}
                                {[...byDay].map(([date, list]) => (
                                    <DayGroup
                                        key={date}
                                        date={date}
                                        competitions={list}
                                        selected={selected}
                                        onToggle={toggle}
                                        full={full}
                                        onSelectAll={() =>
                                            setSelected((current) => {
                                                const next = new Set(current);
                                                for (const c of list) {
                                                    if (next.size >= MAX_GRID_COMPETITIONS) break;
                                                    next.add(c.id);
                                                }
                                                return next;
                                            })
                                        }
                                    />
                                ))}
                                <div className="d-flex align-items-center gap-3 my-3">
                                    <Button
                                        variant="primary"
                                        disabled={chosen.length === 0}
                                        onClick={() =>
                                            navigate(
                                                `/assignment/grid?competitions=${chosen.map((c) => c.id).join(",")}`,
                                            )
                                        }
                                    >
                                        {t("picker.continue", { count: chosen.length })}
                                    </Button>
                                    <span className="text-body-secondary" aria-live="polite">
                                        {chosen.length === 0
                                            ? t("picker.choose")
                                            : full
                                              ? t("picker.limit", { count: MAX_GRID_COMPETITIONS })
                                              : ""}
                                    </span>
                                </div>
                            </>
                        )}
                    </>
                );
            }}
        </QueryStatus>
    );
}

function DayGroup({
    date,
    competitions,
    selected,
    full,
    onToggle,
    onSelectAll,
}: {
    date: string;
    competitions: AssignmentChoice[];
    selected: ReadonlySet<number>;
    /** No more competitions can be chosen. */
    full: boolean;
    onToggle: (id: number) => void;
    onSelectAll: () => void;
}) {
    const { t } = useTranslation("assignment");
    const byEvent = groupBy(competitions, (c) => c.event);
    return (
        <fieldset className="border rounded p-3 mb-3">
            <legend className="float-none w-auto h6 px-2 mb-0">{extractDay(date)}</legend>
            <Button variant="link" size="sm" className="p-0 mb-2" onClick={onSelectAll}>
                {t("picker.selectDay")}
            </Button>
            {[...byEvent].map(([event, list]) => (
                <div key={event} className="mb-2">
                    <div className="fw-semibold">{list[0].event_name}</div>
                    {list.map((c) => (
                        <Form.Check
                            key={c.id}
                            id={`assignment-competition-${c.id}`}
                            type="checkbox"
                            checked={selected.has(c.id)}
                            disabled={full && !selected.has(c.id)}
                            onChange={() => onToggle(c.id)}
                            label={
                                <>
                                    <strong>{c.categories.join(", ") || c.event_name}</strong>
                                    <span className="text-body-secondary">
                                        {" · "}
                                        {c.location}, {formatTimeRange(c.start, c.end)}
                                        {" · "}
                                        {c.needed !== null && `${t("picker.needed", { count: c.needed })} · `}
                                        {c.sent ? t("picker.sent", { date: extractDay(c.sent) }) : t("picker.notSent")}
                                    </span>
                                </>
                            }
                        />
                    ))}
                </div>
            ))}
        </fieldset>
    );
}

export default CompetitionPicker;
