import { useTranslation } from "react-i18next";

/** The result of an exam, in words and with an icon as well as colour. */
function ResultBadge({ passed }: { passed: boolean }) {
    const { t } = useTranslation("exams");
    return passed ? (
        <span className="text-success-emphasis text-nowrap">
            <i className="bi bi-check-circle-fill me-1" aria-hidden="true" />
            {t("passed")}
        </span>
    ) : (
        <span className="text-danger-emphasis text-nowrap">
            <i className="bi bi-x-circle-fill me-1" aria-hidden="true" />
            {t("failed")}
        </span>
    );
}

export default ResultBadge;
