import { useState } from "react";
import { useSearchParam } from "../../../hooks/useUrlState";

export const PAGE_SIZES = [10, 20, 50, 100];
const DEFAULT_SIZE = 20;

/**
 * A list in pages of a size the user chooses, kept in the address under `key`.
 * Call `toFirst` when the filter changes.
 */
export function usePaging<T>(entries: T[], key = "size") {
    const [chosenSize, setSize] = useSearchParam(key);
    const [chosenPage, setPage] = useState(1);
    const size = PAGE_SIZES.find((entry) => String(entry) === chosenSize) ?? DEFAULT_SIZE;
    const pages = Math.max(Math.ceil(entries.length / size), 1);
    const page = Math.min(chosenPage, pages);
    return {
        shown: entries.slice((page - 1) * size, page * size),
        toFirst: () => setPage(1),
        controls: {
            size,
            page,
            pages,
            onPage: setPage,
            onSize: (next: string) => {
                setPage(1);
                setSize(next);
            },
        },
    };
}
