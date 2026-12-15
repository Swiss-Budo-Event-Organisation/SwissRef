import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router-dom";

/** A filter whose fields are text or lists of numbers, as the filters of the event lists are. */
export type FilterValues = Record<string, string | number[]>;

/**
 * A text kept in the search parameters of the URL (`?key=text`), empty
 * when it is missing. Changing it replaces the current history entry, so
 * going back from a page opened from the list shows the list as it was left.
 */
export function useSearchParam(key: string): [string, (value: string) => void] {
    const [params, setParams] = useSearchParams();
    const value = params.get(key) ?? "";
    const set = useCallback(
        (next: string) =>
            setParams(
                (current) => {
                    const updated = new URLSearchParams(current);
                    if (next) updated.set(key, next);
                    else updated.delete(key);
                    return updated;
                },
                { replace: true, preventScrollReset: true },
            ),
        [key, setParams],
    );
    return [value, set];
}

/**
 * A filter kept in the search parameters of the URL, one parameter for each
 * field, named like the field. Lists of numbers are joined by commas.
 * Fields missing in the URL have the value in `none`; changing the filter
 * replaces the current history entry.
 */
export function useFilterParams<T extends FilterValues>(none: T): [T, (filter: T) => void] {
    const [params, setParams] = useSearchParams();
    const text = params.toString();
    // `none` is a constant of the caller; the filter only changes with the URL.
    const filter = useMemo(() => {
        const read = new URLSearchParams(text);
        const result: FilterValues = {};
        for (const [name, empty] of Object.entries(none)) {
            const raw = read.get(name) ?? "";
            result[name] = Array.isArray(empty)
                ? raw
                      .split(",")
                      .map(Number)
                      .filter((number) => raw !== "" && Number.isInteger(number))
                : raw;
        }
        return result as T;
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [text]);
    const set = useCallback(
        (next: T) =>
            setParams(
                (current) => {
                    const updated = new URLSearchParams(current);
                    for (const [name, value] of Object.entries(next)) {
                        const joined = Array.isArray(value) ? value.join(",") : value;
                        if (joined) updated.set(name, joined);
                        else updated.delete(name);
                    }
                    return updated;
                },
                { replace: true, preventScrollReset: true },
            ),
        [setParams],
    );
    return [filter, set];
}
