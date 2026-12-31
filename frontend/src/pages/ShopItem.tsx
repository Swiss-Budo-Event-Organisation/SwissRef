import { Alert } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import BackButton from "../components/BackButton";
import LoadingIndicator from "../components/LoadingIndicator";
import ItemDetail from "../features/Shop/components/ItemDetail";
import { useHasPermission, VIEW_ITEMS } from "../hooks/usePermissions";
import { usePkParam } from "../hooks/usePkParam";

function ShopItem() {
    const { t } = useTranslation(["shop", "common"]);
    const allowed = useHasPermission(VIEW_ITEMS);
    const pk = usePkParam();
    if (allowed === undefined) return <LoadingIndicator />;
    return (
        <>
            <BackButton fallback="/shop" />
            {allowed ? (
                <ItemDetail pk={pk} />
            ) : (
                <>
                    <h1 className="mb-3">{t("common:titles.shopItem")}</h1>
                    <Alert variant="warning">{t("forbidden")}</Alert>
                </>
            )}
        </>
    );
}

export default ShopItem;
