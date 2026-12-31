import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import ItemList from "../features/Shop/components/ItemList";
import { useHasPermission, VIEW_ITEMS } from "../hooks/usePermissions";

function Shop() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(VIEW_ITEMS)}
            title={t("common:titles.shop")}
            intro={t("intro")}
            forbidden={t("forbidden")}
        >
            <ItemList />
        </RestrictedPage>
    );
}

export default Shop;
