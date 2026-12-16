import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import BackButton from "../components/BackButton";
import ErrorDetail from "../features/ErrorLog/components/ErrorDetail";

function ErrorLogDetailPage() {
    const { t } = useTranslation("common");
    const pk = Number(useParams().pk);
    return (
        <>
            <BackButton fallback="/errors" />
            <h1 className="mb-3">{t("titles.error")}</h1>
            {Number.isInteger(pk) ? <ErrorDetail pk={pk} /> : null}
        </>
    );
}

export default ErrorLogDetailPage;
