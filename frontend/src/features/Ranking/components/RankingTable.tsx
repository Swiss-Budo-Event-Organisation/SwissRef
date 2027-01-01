import { Table } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { formatDate } from "../../../lib/helper";
import { RankedEvent, RankedReferee } from "../utils/Ranking";

/** The name stays in sight while the events are scrolled sideways. */
const STICKY_NAME = { position: "sticky", left: 0, zIndex: 1 } as const;

/** Long names wrap, so the other columns keep their room on a phone. */
const NAME_WIDTH = { width: "max-content", maxWidth: "min(34vw, 20rem)", overflowWrap: "anywhere" } as const;

type RankingTableProps = {
    referees: RankedReferee[];
    /** Adds a column for each event with the grade of each referee. */
    events?: RankedEvent[];
};

function RankingTable({ referees, events }: RankingTableProps) {
    const { t, i18n } = useTranslation("ranking");
    const number = (value: string, digits: number) =>
        new Intl.NumberFormat(i18n.language, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(
            Number(value),
        );
    return (
        <Table responsive hover size="sm" className="align-middle">
            <thead>
                <tr>
                    <th scope="col">
                        <abbr title={t("columns.position")}>{t("columns.positionShort")}</abbr>
                    </th>
                    <th scope="col" style={STICKY_NAME}>
                        {t("columns.referee")}
                    </th>
                    <th scope="col" className="text-end">
                        {t("columns.average")}
                    </th>
                    <th scope="col" className="text-end">
                        {t("columns.events")}
                    </th>
                    {events?.map((event) => (
                        <th key={event.id} scope="col" className="text-end" style={{ minWidth: "8rem" }}>
                            <Link to={`/events/${event.id}`}>{event.name}</Link>
                            <div className="small fw-normal text-body-secondary">
                                {formatDate(new Date(event.start))}
                            </div>
                        </th>
                    ))}
                </tr>
            </thead>
            <tbody>
                {referees.map((referee) => (
                    <tr key={referee.referee}>
                        <td>{referee.position}</td>
                        <th scope="row" className="fw-normal" style={STICKY_NAME}>
                            <div style={NAME_WIDTH}>{referee.name}</div>
                        </th>
                        <td className="text-end fw-semibold">
                            {referee.average != null ? number(referee.average, 1) : "–"}
                        </td>
                        <td className="text-end">{referee.events}</td>
                        {events?.map((event) => {
                            const grade = referee.grades?.[event.id];
                            return (
                                <td key={event.id} className="text-end">
                                    {grade != null ? number(grade, 2) : "–"}
                                </td>
                            );
                        })}
                    </tr>
                ))}
            </tbody>
        </Table>
    );
}

export default RankingTable;
