import { useTranslation } from "react-i18next";
import { ChangeEvent, Suspense } from "react";
import { Form, InputGroup } from "react-bootstrap";
import EventList from "../features/Events/components/EventList";
import { useDebounce } from "../hooks/useDebounce";
import { useSearchParam } from "../hooks/useUrlState";

function EventOverview() {
    const { t } = useTranslation(["common", "events"]);
    // Kept in the URL: going back from an event shows the list as it was left.
    const [searchTerm, setSearchTerm] = useSearchParam("q");

    // Kept in the URL: "1" shows every event, otherwise only the user's own.
    const [showAll, setShowAll] = useSearchParam("all");
    const everything = showAll === "1";

    const debouncedSearchTerm = useDebounce<string>(searchTerm, searchTerm);
    function updateSearch(e: ChangeEvent<HTMLInputElement>) {
        setSearchTerm(e.target.value.trimStart());
    }

    return (
        <>
            <div className="d-flex flex-wrap justify-content-between align-items-center column-gap-3 mb-3">
                <h1 className="mb-0">{t("titles.upcomingEvents")}</h1>
                <Form.Check
                    type="switch"
                    id="my-events"
                    className="mb-0"
                    label={t("events:list.mine")}
                    checked={!everything}
                    onChange={(e) => setShowAll(e.target.checked ? "" : "1")}
                />
            </div>
            <Form
                onSubmit={(e) => {
                    e.preventDefault();
                }}
                role="search"
            >
                <InputGroup>
                    <InputGroup.Text>
                        <i className="bi bi-search" aria-hidden="true" />
                    </InputGroup.Text>
                    <Form.Control
                        aria-label={t("events:overview.searchLabel")}
                        type="search"
                        placeholder={t("events:overview.searchPlaceholder")}
                        onChange={updateSearch}
                        value={searchTerm}
                    />
                </InputGroup>
            </Form>
            <Suspense>
                <EventList searchTerm={debouncedSearchTerm} everything={everything} />
            </Suspense>
        </>
    );
}

export default EventOverview;
