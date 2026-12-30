import { QueryClient } from "@tanstack/react-query";
import api from "./api";

/**
 * After a write the server accepted, marks everything loaded as outdated, so
 * that a page shown next loads it again. One change often shows in more than
 * one place, e.g. an application on the event's page, in the list of events
 * and in the user's applications.
 *
 * Nothing is loaded right away: what the page shows is refreshed by the save
 * itself (see the mutations), and the data shown until the answer arrives is
 * what was loaded before.
 *
 * Returns a function that stops this again.
 */
export function staleAfterWrite(queryClient: QueryClient): () => void {
    const id = api.interceptors.response.use((response) => {
        if (response.config.method !== "get") void queryClient.invalidateQueries({ refetchType: "none" });
        return response;
    });
    return () => api.interceptors.response.eject(id);
}
