import api from "./api";

/** Saves a file response as a download, named as the server names it. */
export async function downloadFile(url: string, fallback: string, params?: Record<string, string>) {
    const response = await api.get<Blob>(url, { responseType: "blob", params });
    const disposition = String(response.headers["content-disposition"] ?? "");
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallback;
    const objectUrl = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(objectUrl);
}
