import { useState } from "react";
import { Button, Table } from "react-bootstrap";
import { Link } from "react-router-dom";
import { Trans, useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import ConfirmModal from "../../../components/ConfirmModal";
import LoadError from "../../../components/LoadError";
import LoadingIndicator from "../../../components/LoadingIndicator";
import { formatDate } from "../../../lib/helper";
import { useCanApproveAccounts, useCanViewPendingAccounts } from "../../../hooks/usePermissions";
import { useDeleteAccountMutation, usePendingAccountsQuery } from "../hooks/useAccountQueries";
import { PendingAccountType } from "../utils/Accounts";
import { fieldErrors } from "../../../lib/errors";
import ApproveModal from "./ApproveModal";
import RestrictedPage from "../../../components/RestrictedPage";

const fullName = (a: PendingAccountType) => `${a.first_name} ${a.last_name}`.trim() || a.username;

function AccountRow({ account, canApprove }: { account: PendingAccountType; canApprove: boolean }) {
    const { t } = useTranslation(["accounts", "common"]);
    const [approving, setApproving] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const name = fullName(account);
    const mutation = useDeleteAccountMutation(account.id, {
        onSuccess: () => {
            toast.success(t("pending.deleted", { name }));
            setDeleting(false);
        },
        onError: (error) =>
            Object.values(fieldErrors(error))
                .flat()
                .forEach((m) => toast.error(m)),
    });
    return (
        <tr>
            <td>{name}</td>
            <td>{account.username}</td>
            <td>{account.email}</td>
            <td>{formatDate(new Date(account.date_joined))}</td>
            <td>{formatDate(new Date(account.expires))}</td>
            {canApprove && (
                <td className="text-end text-nowrap">
                    <Button
                        size="sm"
                        variant="outline-success"
                        className="me-2"
                        onClick={() => setApproving(true)}
                        aria-label={t("approve.title", { name })}
                    >
                        <i className="bi bi-check-lg me-1" aria-hidden="true" /> {t("approve.submit")}
                    </Button>
                    <Button
                        size="sm"
                        variant="outline-danger"
                        onClick={() => setDeleting(true)}
                        aria-label={t("pending.deleteName", { name })}
                    >
                        <i className="bi bi-trash me-1" aria-hidden="true" /> {t("common:actions.delete")}
                    </Button>
                    <ApproveModal account={account} show={approving} onHide={() => setApproving(false)} />
                    <ConfirmModal
                        show={deleting}
                        title={t("pending.deleteTitle")}
                        body={
                            <span className="text-break">
                                {t("pending.deleteBody", { name, email: account.email })}
                            </span>
                        }
                        confirmLabel={t("common:actions.delete")}
                        busy={mutation.isPending}
                        busyLabel={t("pending.deleting")}
                        onConfirm={() => mutation.mutate()}
                        onCancel={() => setDeleting(false)}
                    />
                </td>
            )}
        </tr>
    );
}

/** Registrations awaiting approval, for staff members. */
function PendingAccounts() {
    const { t } = useTranslation(["accounts", "common"]);
    const canView = useCanViewPendingAccounts();
    const canApprove = useCanApproveAccounts() === true;
    const accounts = usePendingAccountsQuery(canView === true);

    return (
        <RestrictedPage
            allowed={canView}
            title={t("common:titles.pendingAccounts")}
            intro={<Trans t={t} i18nKey="pending.intro" components={{ anchor: <Link to="/profile" /> }} />}
            forbidden={t("pending.forbidden")}
        >
            {accounts.isLoading && <LoadingIndicator />}
            {accounts.isError && <LoadError message={t("pending.loadFailed")} onRetry={() => accounts.refetch()} />}
            {accounts.data?.length === 0 && <p>{t("pending.none")}</p>}
            {accounts.data && accounts.data.length > 0 && (
                <Table responsive hover className="align-middle">
                    <caption className="visually-hidden">{t("common:titles.pendingAccounts")}</caption>
                    <thead>
                        <tr>
                            <th>{t("pending.name")}</th>
                            <th>{t("common:fields.username")}</th>
                            <th>{t("pending.email")}</th>
                            <th>{t("pending.registered")}</th>
                            <th>{t("pending.expires")}</th>
                            {canApprove && (
                                <th>
                                    <span className="visually-hidden">{t("common:actions.actions")}</span>
                                </th>
                            )}
                        </tr>
                    </thead>
                    <tbody>
                        {accounts.data.map((account) => (
                            <AccountRow key={account.id} account={account} canApprove={canApprove} />
                        ))}
                    </tbody>
                </Table>
            )}
        </RestrictedPage>
    );
}

export default PendingAccounts;
