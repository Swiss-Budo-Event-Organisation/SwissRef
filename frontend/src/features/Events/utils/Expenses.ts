import api, { getRequest } from "../../../lib/api";

/** The status of a referee's expenses; null on the sheet if nothing was entered yet. */
export type ExpenseStatus = "draft" | "requested" | "referee_changed" | "confirmed";

/** The row of one referee on the sheet; amounts are strings with two decimals, null if empty. */
export type ExpenseRowType = {
    referee: number;
    name: string;
    role: string | null;
    /** False for a referee who dropped off the expense form since the amounts were entered. */
    on_form: boolean;
    /** The competitions (days) the referee is present on. */
    present_days: number[];
    iban_missing: boolean;
    travel: string | null;
    meals: string | null;
    accommodation: string | null;
    /** The amount of each day with one, by competition id. */
    days: Record<string, string | null>;
    status: ExpenseStatus | null;
    /** Fields the referee may not change: "travel", "meals", "accommodation" or "day:<id>". */
    locked_fields: string[];
    iban_requested: boolean;
    total: string | null;
};

export type ExpenseSheetType = {
    event: number;
    competitions: { id: number; start: string }[];
    rows: ExpenseRowType[];
    split: number | null;
    total: string;
    share: string;
    rounding: string;
};

/** The row of the requesting referee, with the competitions of the event. */
export type OwnExpenseType = ExpenseRowType & { event: number; competitions: ExpenseSheetType["competitions"] };

/** What the user typed for one row: the amounts as text, "" for empty. */
export type RowDraft = { travel: string; meals: string; accommodation: string; days: Record<string, string> };
export type SheetDraft = { rows: Record<number, RowDraft>; split: string };

/** The columns that are not days. */
export const COST_FIELDS = ["travel", "meals", "accommodation"] as const;
export type CostField = (typeof COST_FIELDS)[number];

/** The name of a column in `locked_fields`, e.g. "travel" or "day:4". */
export function dayField(competition: number): string {
    return `day:${competition}`;
}

const AMOUNT = /^\d{1,6}([.,]\d{0,2})?$/;

/** Whether the text is empty or an amount in francs with at most two decimals. */
export function isAmount(text: string): boolean {
    return text.trim() === "" || AMOUNT.test(text.trim());
}

/** The amount as the server wants it: a dot as separator, null if empty. */
export function toAmount(text: string): string | null {
    const value = text.trim().replace(",", ".");
    return value === "" ? null : value;
}

/** The text of an amount from the server for an input: no trailing zeros. */
function toText(amount: string | null | undefined): string {
    return amount == null ? "" : amount;
}

export function rowDraft(row: ExpenseRowType): RowDraft {
    return {
        travel: toText(row.travel),
        meals: toText(row.meals),
        accommodation: toText(row.accommodation),
        days: Object.fromEntries(row.present_days.map((id) => [String(id), toText(row.days[String(id)])])),
    };
}

export function sheetDraft(sheet: ExpenseSheetType): SheetDraft {
    return {
        rows: Object.fromEntries(sheet.rows.map((row) => [row.referee, rowDraft(row)])),
        split: sheet.split ? String(sheet.split) : "",
    };
}

/**
 * Sets one column to the same value for everyone. Days are only set for
 * the referees who are present; others stay as they are.
 */
export function setColumn(draft: SheetDraft, column: string, value: string): SheetDraft {
    const rows: SheetDraft["rows"] = {};
    for (const [referee, row] of Object.entries(draft.rows)) {
        if (column.startsWith("day:")) {
            const id = column.slice(4);
            rows[Number(referee)] = id in row.days ? { ...row, days: { ...row.days, [id]: value } } : row;
        } else {
            rows[Number(referee)] = { ...row, [column]: value };
        }
    }
    return { ...draft, rows };
}

/** Whether the draft differs from the saved sheet. */
export function isChanged(sheet: ExpenseSheetType, draft: SheetDraft): boolean {
    if ((sheet.split ? String(sheet.split) : "") !== draft.split.trim()) return true;
    return sheet.rows.some((row) => {
        const saved = rowDraft(row);
        const now = draft.rows[row.referee];
        return (
            COST_FIELDS.some((f) => toAmount(saved[f]) !== toAmount(now[f])) ||
            Object.keys(saved.days).some((id) => toAmount(saved.days[id]) !== toAmount(now.days[id]))
        );
    });
}

/** What PUT takes: all rows, the days only of those present. */
export function toPayload(sheet: ExpenseSheetType, draft: SheetDraft) {
    return {
        split: draft.split.trim() === "" ? null : Number(draft.split),
        rows: sheet.rows.map((row) => {
            const now = draft.rows[row.referee];
            return {
                referee: row.referee,
                travel: toAmount(now.travel),
                meals: toAmount(now.meals),
                accommodation: toAmount(now.accommodation),
                days: Object.entries(now.days).map(([id, amount]) => ({
                    competition: Number(id),
                    amount: toAmount(amount),
                })),
            };
        }),
    };
}

export async function getExpenseSheet(event: number, signal: AbortSignal): Promise<ExpenseSheetType> {
    return getRequest(`/api/events/${event}/expenses/`, signal);
}

export async function saveExpenseSheet(
    event: number,
    sheet: ExpenseSheetType,
    draft: SheetDraft,
): Promise<ExpenseSheetType> {
    return (await api.put<ExpenseSheetType>(`/api/events/${event}/expenses/`, toPayload(sheet, draft))).data;
}

export type ConfirmationRequest = { all: boolean; referees?: number[]; locked_fields: string[]; ask_iban: boolean };

export async function requestConfirmation(event: number, request: ConfirmationRequest): Promise<ExpenseSheetType> {
    return (await api.post<ExpenseSheetType>(`/api/events/${event}/expenses/request/`, request)).data;
}

/**
 * The head referee confirms a change of a referee, or reopens a confirmed row.
 * A confirmation sends the amounts of the row as shown.
 */
export async function expenseRowStep(
    event: number,
    row: ExpenseRowType,
    step: "confirm" | "reopen",
): Promise<ExpenseSheetType> {
    const url = `/api/events/${event}/expenses/${row.referee}/${step}/`;
    const body = step === "confirm" ? seenAmounts(row) : undefined;
    return (await api.post<ExpenseSheetType>(url, body)).data;
}

export type ExpenseLogEntry = {
    id: number;
    created: string;
    action: string;
    action_display: string;
    target: { type: string; label: string; repr: string };
    actor: { id: number | null; repr: string } | null;
    changes: { field: string; label?: string; old?: unknown; new?: unknown }[];
};

export async function getExpenseLog(event: number, signal: AbortSignal): Promise<ExpenseLogEntry[]> {
    return (await getRequest<{ results: ExpenseLogEntry[] }>(`/api/events/${event}/expenses/log/?limit=50`, signal))
        .results;
}

export async function getOwnExpenses(event: number, signal: AbortSignal): Promise<OwnExpenseType> {
    return getRequest(`/api/events/${event}/expenses/mine/`, signal);
}

/**
 * The amounts of the row as shown. They are sent along when
 * confirming: the server refuses with 409 if any of them is out of date.
 */
export function seenAmounts(row: ExpenseRowType) {
    return {
        travel: row.travel,
        meals: row.meals,
        accommodation: row.accommodation,
        days: Object.entries(row.days).map(([id, amount]) => ({ competition: Number(id), amount })),
    };
}

/**
 * Saves what the referee changed of their own row; fields that are locked are
 * not sent. `row` is the row they changed, as shown to them.
 */
export async function saveOwnExpenses(
    event: number,
    row: OwnExpenseType,
    draft: RowDraft,
    iban?: string,
): Promise<OwnExpenseType> {
    const locked = new Set(row.locked_fields);
    const body: Record<string, unknown> = { seen: seenAmounts(row) };
    for (const field of COST_FIELDS) {
        if (!locked.has(field)) body[field] = toAmount(draft[field]);
    }
    body.days = Object.entries(draft.days)
        .filter(([id]) => !locked.has(dayField(Number(id))))
        .map(([id, amount]) => ({ competition: Number(id), amount: toAmount(amount) }));
    if (iban !== undefined) body.iban = iban;
    return (await api.patch<OwnExpenseType>(`/api/events/${event}/expenses/mine/`, body)).data;
}

export async function confirmOwnExpenses(event: number, row: OwnExpenseType): Promise<OwnExpenseType> {
    return (await api.post<OwnExpenseType>(`/api/events/${event}/expenses/mine/confirm/`, seenAmounts(row))).data;
}
