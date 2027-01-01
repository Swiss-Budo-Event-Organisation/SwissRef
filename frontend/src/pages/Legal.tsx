import { useQuery } from "@tanstack/react-query";
import { Fragment, ReactNode } from "react";
import { useTranslation } from "react-i18next";
import LoadError from "../components/LoadError";
import LoadingIndicator from "../components/LoadingIndicator";
import { getRequest } from "../lib/api";
import { queryKeys } from "../lib/queryKeys";
import { LegalNoticeType } from "../lib/types";

/** What is processed, who sees it, what leaves the app: a heading and the paragraphs or points under it. */
const PRIVACY_SECTIONS = [
    { name: "data", list: true, texts: ["account", "activity", "technical"] },
    { name: "purpose", list: false, texts: ["text"] },
    { name: "visible", list: true, texts: ["everyone", "ranking", "organisers", "notes", "feedback"] },
    {
        name: "sent",
        list: true,
        texts: ["email", "invitations", "accommodation", "documents", "push", "calendar"],
        after: ["abroad", "processors", "none"],
    },
    { name: "stored", list: false, texts: ["text"] },
    { name: "kept", list: true, texts: ["registrations", "accounts", "deleted", "sessions", "logs"] },
    { name: "rights", list: false, texts: ["text"] },
] as const;

/** The value the operator set, or that it is missing. */
function Given({ value, children = value }: { value: string; children?: ReactNode }) {
    const { t } = useTranslation("legal");
    return value ? children : <span className="text-body-secondary fst-italic">{t("notProvided")}</span>;
}

/** Who runs this installation and where its data is, as configured on the server. */
function Operator({ notice }: { notice: LegalNoticeType }) {
    const { t } = useTranslation("legal");
    const { name, address, email } = notice.organisation;
    return (
        <dl>
            <dt>{t("imprint.operator")}</dt>
            <dd>
                <Given value={name} />
            </dd>
            <dt>{t("imprint.address")}</dt>
            <dd>
                <Given value={address}>
                    {address.split("\n").map((line, index) => (
                        <span key={index} className="d-block">
                            {line}
                        </span>
                    ))}
                </Given>
            </dd>
            <dt>{t("imprint.email")}</dt>
            <dd>
                <Given value={email}>
                    <a href={`mailto:${email}`}>{email}</a>
                </Given>
            </dd>
            <dt>{t("imprint.location")}</dt>
            <dd>
                <Given value={notice.data_location} />
            </dd>
        </dl>
    );
}

/** The organisation running the shop, if it has its own details; only those set are listed. */
function ShopOperator({ shop }: { shop: NonNullable<LegalNoticeType["shop_organisation"]> }) {
    const { t } = useTranslation("legal");
    const { name, address, email, phone, website, uid } = shop;
    const url = /^https?:\/\//.test(website) ? website : `https://${website}`;
    const rows: [string, ReactNode][] = [
        [t("imprint.operator"), name],
        [
            t("imprint.address"),
            address &&
                address.split("\n").map((line, index) => (
                    <span key={index} className="d-block">
                        {line}
                    </span>
                )),
        ],
        [t("imprint.email"), email && <a href={`mailto:${email}`}>{email}</a>],
        [t("imprint.phone"), phone],
        [
            t("imprint.website"),
            website && (
                <a href={url} target="_blank">
                    {website}
                </a>
            ),
        ],
        [t("imprint.uid"), uid],
    ];
    return (
        <>
            <h3 className="h5 mt-4">{t("imprint.shop")}</h3>
            <dl>
                {rows
                    .filter(([, value]) => value)
                    .map(([label, value]) => (
                        <Fragment key={label}>
                            <dt>{label}</dt>
                            <dd>{value}</dd>
                        </Fragment>
                    ))}
            </dl>
        </>
    );
}

/** Imprint, source code and privacy notice; public, so it can be read before registering. */
function Legal() {
    const { t } = useTranslation(["legal", "common"]);
    const query = useQuery({
        queryKey: queryKeys.legal(),
        queryFn: ({ signal }) => getRequest<LegalNoticeType>("/api/legal/", signal),
    });
    return (
        <div className="row">
            <div className="col-lg-9 col-xl-8">
                <h1>{t("common:titles.legal")}</h1>
                <p className="text-body-secondary">{t("intro")}</p>

                <h2 className="mt-4">{t("imprint.title")}</h2>
                {query.data ? (
                    <>
                        <Operator notice={query.data} />
                        {query.data.shop_organisation && <ShopOperator shop={query.data.shop_organisation} />}
                    </>
                ) : query.isError ? (
                    <LoadError message={t("loadError")} onRetry={() => query.refetch()} />
                ) : (
                    <LoadingIndicator />
                )}

                <h2 className="mt-4">{t("source.title")}</h2>
                <p>{t("source.text")}</p>
                {query.data && (
                    <p>
                        <a href={query.data.source_code_url} target="_blank">
                            {t("source.link")}
                        </a>
                    </p>
                )}

                <h2 className="mt-4">{t("privacy.title")}</h2>
                <p>{t("privacy.controller")}</p>
                {query.data?.shop_organisation && <p>{t("privacy.shop")}</p>}
                {PRIVACY_SECTIONS.map((section) => (
                    <section key={section.name}>
                        <h3 className="h5 mt-4">{t(`privacy.${section.name}.title`)}</h3>
                        {section.list ? (
                            <ul>
                                {section.texts.map((text) => (
                                    <li key={text} className="mb-1">
                                        {t(`privacy.${section.name}.${text}` as "privacy.purpose.text")}
                                    </li>
                                ))}
                            </ul>
                        ) : (
                            <p>{t(`privacy.${section.name}.text`)}</p>
                        )}
                        {"after" in section &&
                            section.after.map((text) => <p key={text}>{t(`privacy.sent.${text}`)}</p>)}
                    </section>
                ))}
            </div>
        </div>
    );
}

export default Legal;
