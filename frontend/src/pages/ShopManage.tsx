import { useTranslation } from "react-i18next";
import RestrictedPage from "../components/RestrictedPage";
import ManageCatalogue from "../features/Shop/components/ManageCatalogue";
import { CHANGE_ITEMS, useHasPermission } from "../hooks/usePermissions";

function ShopManage() {
    const { t } = useTranslation(["shop", "common"]);
    return (
        <RestrictedPage
            allowed={useHasPermission(CHANGE_ITEMS)}
            title={t("common:titles.shopManage")}
            intro={t("manage.intro")}
            forbidden={t("manage.forbidden")}
        >
            <ManageCatalogue />
        </RestrictedPage>
    );
}

export default ShopManage;
