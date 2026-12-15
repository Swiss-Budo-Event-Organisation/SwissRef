import api, { getRequest } from "./api";
import { AddressType, LicenseType, RefereeOptionType } from "./types";

export async function getAddress(pk: number, signal: AbortSignal): Promise<AddressType> {
    return getRequest(`/api/address/${pk}/`, signal);
}

/** Create the user's personal address, replacing their previous one. */
export async function createPersonalAddress(data: AddressType) {
    return api.post("/api/address/", { ...data, personal: true });
}

export async function updateAddress(pk: number, data: Partial<AddressType>) {
    return api.patch(`/api/address/${pk}/`, data);
}

/** The referees whose name matches the search, only those of an examiner group if `examiners` (the server gives at most a few). */
export async function searchReferees(
    search: string,
    examiners: boolean,
    signal: AbortSignal,
): Promise<RefereeOptionType[]> {
    const params = new URLSearchParams({ search });
    if (examiners) params.set("examiner", "true");
    return getRequest(`/api/referees/?${params}`, signal);
}

export async function getLicenses(signal: AbortSignal): Promise<LicenseType[]> {
    return getRequest("/api/licenses/", signal);
}

export async function getReferees(signal: AbortSignal): Promise<RefereeOptionType[]> {
    return getRequest("/api/referees/", signal);
}
