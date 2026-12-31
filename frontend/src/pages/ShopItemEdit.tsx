import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";
import BackButton from "../components/BackButton";
import RestrictedPage from "../components/RestrictedPage";
import ItemEditor from "../features/Shop/components/ItemEditor";
import { CHANGE_ITEMS, useHasPermission } from "../hooks/usePermissions";
import { pkParam } from "../hooks/usePkParam";

/** The page of a new item (/shop/manage/items/new) and of changing one. */
function ShopItemEdit() {
    const { t } = useTranslation(["shop", "common"]);
    const param = useParams().pk;
    // A path with something else than a number is no item, not a new one.
    const pk = param === undefined ? undefined : (pkParam(param) ?? -1);
    return (
        <>
            <BackButton fallback="/shop/manage" />
            <RestrictedPage
                allowed={useHasPermission(CHANGE_ITEMS)}
                title={param === undefined ? t("common:titles.newShopItem") : t("common:titles.editShopItem")}
                intro=""
                forbidden={t("manage.forbidden")}
            >
                <ItemEditor pk={pk} />
            </RestrictedPage>
        </>
    );
}

export default ShopItemEdit;
