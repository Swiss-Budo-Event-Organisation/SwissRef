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

    const debouncedSearchTerm = useDebounce<string>(searchTerm, searchTerm);
    function updateSearch(e: ChangeEvent<HTMLInputElement>) {
        setSearchTerm(e.target.value.trimStart());
    }

    return (
        <>
            <h1 className="mb-4">{t("titles.upcomingEvents")}</h1>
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
                <EventList searchTerm={debouncedSearchTerm} />
            </Suspense>
        </>
    );
}

export default EventOverview;
