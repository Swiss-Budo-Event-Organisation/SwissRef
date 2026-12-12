import { useState } from "react";
import { Button } from "react-bootstrap";
import CollapsibleCard from "../../../../components/CollapsibleCard";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import CopyButton from "../../../../components/CopyButton";
import { Authenticator, errorMessage, getRecoveryCodes, regenerateRecoveryCodes } from "../../../../lib/allauth";
import { Confirm, Reauth } from "./shared";

/** The codes as a text file to download, one per line. */
function codesFile(codes: string[]): string {
    return `data:text/plain;charset=utf-8,${encodeURIComponent(`${codes.join("\n")}\n`)}`;
}

function RecoveryCodes({
    summary,
    withReauth,
    confirm,
}: {
    summary?: Authenticator;
    withReauth: Reauth;
    confirm: Confirm;
}) {
    const { t } = useTranslation(["auth", "common"]);
    const [codes, setCodes] = useState<string[] | null>(null);

    async function show() {
        const res = await withReauth(() => getRecoveryCodes());
        if (res.status === 200) setCodes(res.data?.unused_codes ?? []);
        else toast.error(errorMessage(res));
    }

    async function regenerate() {
        if (
            !(await confirm({
                title: t("security.codes.regenerateTitle"),
                body: t("security.codes.regenerateBody"),
                confirmLabel: t("security.codes.regenerate"),
            }))
        )
            return;
        const res = await withReauth(() => regenerateRecoveryCodes());
        if (res.status === 200) {
            setCodes(res.data?.unused_codes ?? []);
            toast.success(t("security.codes.regenerated"));
        } else {
            toast.error(errorMessage(res));
        }
    }

    return (
        <CollapsibleCard title={t("security.codes.title")} defaultOpen>
            {!summary ? (
                <p className="mb-0">{t("security.codes.none")}</p>
            ) : (
                <>
                    <p>
                        {t("security.codes.intro")}{" "}
                        {t("security.codes.unused", {
                            count: summary.unused_code_count,
                            total: summary.total_code_count,
                        })}
                    </p>
                    {codes && (
                        <>
                            <ul
                                className="list-unstyled font-monospace row row-cols-2 row-cols-sm-5 mb-2"
                                aria-label={t("security.codes.title")}
                            >
                                {codes.map((code) => (
                                    <li key={code} className="col text-break">
                                        {code}
                                    </li>
                                ))}
                            </ul>
                            <div className="d-flex flex-wrap align-items-center gap-2 mb-3">
                                <CopyButton text={codes.join("\n")} what={t("security.codes.what")} />
                                <a
                                    className="btn btn-sm btn-outline-secondary"
                                    href={codesFile(codes)}
                                    download="recovery-codes.txt"
                                >
                                    <i className="bi bi-download" aria-hidden="true" /> {t("security.codes.download")}{" "}
                                    <span className="visually-hidden">{t("security.codes.what")}</span>
                                </a>
                            </div>
                        </>
                    )}
                    <div className="d-flex flex-wrap gap-2">
                        {!codes && (
                            <Button variant="outline-primary" onClick={show}>
                                {t("security.codes.show")}
                            </Button>
                        )}
                        <Button variant="outline-danger" onClick={regenerate}>
                            {t("security.codes.regenerate")}
                        </Button>
                    </div>
                </>
            )}
        </CollapsibleCard>
    );
}

export default RecoveryCodes;
