import { Button } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";

type BackButtonProps = {
    /** Where to go when there is no page to go back to, e.g. after opening a link directly. */
    fallback: string;
    className?: string;
};

/**
 * Goes back to the page the user came from, which shows itself as it was
 * left (filters are kept in the URL, the scroll position is restored). If
 * this page was opened directly, there is no such page and it goes to the
 * fallback.
 */
function BackButton({ fallback, className }: BackButtonProps) {
    const { t } = useTranslation("common");
    const navigate = useNavigate();
    // "default" is the key of the first entry of this visit.
    const hasHistory = useLocation().key !== "default";
    return (
        <Button
            variant="outline-secondary"
            size="sm"
            className={className}
            onClick={() => (hasHistory ? navigate(-1) : navigate(fallback))}
        >
            <i className="bi bi-arrow-left" aria-hidden="true" /> {t("actions.back")}
        </Button>
    );
}

export default BackButton;
