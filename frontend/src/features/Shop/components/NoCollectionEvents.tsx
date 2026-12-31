import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { MARK_COLLECTION, useHasPermission } from "../../../hooks/usePermissions";

/** Says why there is no event to choose, and how one is marked to those who may. */
function NoCollectionEvents() {
    const { t } = useTranslation("shop");
    const marks = useHasPermission(MARK_COLLECTION) === true;
    return (
        <Alert variant="secondary">
            {t("collection.noneMarked")}
            {marks && (
                <span className="d-block mt-1">
                    {t("collection.howToMark")} <Link to="/events">{t("collection.toEvents")}</Link>
                </span>
            )}
        </Alert>
    );
}

export default NoCollectionEvents;
