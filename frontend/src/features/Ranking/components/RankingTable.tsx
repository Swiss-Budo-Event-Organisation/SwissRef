import { Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { formatDate } from "../../../lib/helper";
import { categoryColour, RankedCategory, RankedEvent, RankedReferee } from "../utils/Ranking";

type RankingTableProps = {
    referees: RankedReferee[];
    /** Adds a column for each event with the grade of each referee. */
    events?: RankedEvent[];
};

/** The categories the events are coloured by, by name. */
function colouredCategories(events: RankedEvent[]): RankedCategory[] {
    const found = new Map(events.flatMap((e) => (e.category ? [[e.category.id, e.category] as const] : [])));
    return [...found.values()].sort((a, b) => a.name.localeCompare(b.name));
}

/**
 * The ranking as a table. With events the names of the columns run upwards,
 * position, referee, average and number of events stay in sight while the
 * events are scrolled sideways, and the events with one category have its colour.
 */
function RankingTable({ referees, events }: RankingTableProps) {
    const { t, i18n } = useTranslation("ranking");
    const number = (value: string, digits: number) =>
        new Intl.NumberFormat(i18n.language, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(
            Number(value),
        );
    const matrix = events !== undefined;
    const categories = colouredCategories(events ?? []);
    /** The heading of a column of numbers, upwards beside the events. */
    const heading = (text: string) => (matrix ? <div className="ranking-upwards">{text}</div> : text);
    const colour = (event: RankedEvent) => (event.category ? categoryColour(event.category) : "");
    return (
        <>
            {categories.length > 0 && (
                <ul className="list-inline small mb-2" aria-label={t("legend")}>
                    {categories.map((category) => (
                        <li key={category.id} className="list-inline-item me-3">
                            <span className={`category-swatch ${categoryColour(category)}`} aria-hidden="true" />
                            {category.name}
                        </li>
                    ))}
                </ul>
            )}
            <Table responsive hover size="sm" className={`align-middle${matrix ? " ranking-matrix" : ""}`}>
                <thead>
                    <tr>
                        <th scope="col" className="ranking-position">
                            <div>
                                <abbr title={t("columns.position")}>{t("columns.positionShort")}</abbr>
                            </div>
                        </th>
                        <th scope="col" className="ranking-name">
                            <div>{t("columns.referee")}</div>
                        </th>
                        <th scope="col" className="ranking-average text-end">
                            {heading(t("columns.average"))}
                        </th>
                        <th scope="col" className="ranking-events text-end">
                            {heading(t("columns.events"))}
                        </th>
                        {events?.map((event) => (
                            <th key={event.id} scope="col" className={`ranking-event ${colour(event)}`}>
                                <div className="ranking-upwards" title={event.name}>
                                    <Link to={`/events/${event.id}`} className="ranking-event-name">
                                        {event.name}
                                    </Link>
                                    <div className="fw-normal text-body-secondary text-nowrap">
                                        {formatDate(new Date(event.start))}
                                    </div>
                                </div>
                                {event.category && <span className="visually-hidden">{event.category.name}</span>}
                            </th>
                        ))}
                    </tr>
                </thead>
                <tbody>
                    {referees.map((referee) => (
                        <tr key={referee.referee}>
                            <td className="ranking-position">
                                <div>{referee.position}</div>
                            </td>
                            <th scope="row" className="ranking-name fw-normal">
                                <div>{referee.name}</div>
                            </th>
                            <td className="ranking-average text-end fw-semibold">
                                <div>{referee.average != null ? number(referee.average, 1) : "–"}</div>
                            </td>
                            <td className="ranking-events text-end">
                                <div>{referee.events}</div>
                            </td>
                            {events?.map((event) => {
                                const grade = referee.grades?.[event.id];
                                return (
                                    <td key={event.id} className={`text-end ${colour(event)}`}>
                                        {grade != null ? number(grade, 2) : "–"}
                                    </td>
                                );
                            })}
                        </tr>
                    ))}
                </tbody>
            </Table>
        </>
    );
}

export default RankingTable;
