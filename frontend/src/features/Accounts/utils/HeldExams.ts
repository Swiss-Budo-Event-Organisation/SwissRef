import { isDay } from "../../../lib/helper";
import { HeldExamination } from "./Accounts";

/** An examination being entered; the key tells the rows apart. */
export type ExamRow = HeldExamination & { key: number };

let nextKey = 1;
export const emptyExamRow = (): ExamRow => ({ key: nextKey++, license: 0, date: "" });

/** Whether a row still lacks its license or date. */
export const examsIncomplete = (rows: ExamRow[]) => rows.some((row) => !row.license || !isDay(row.date));

/** The examinations to send, without the keys. */
export const heldExaminations = (rows: ExamRow[]): HeldExamination[] =>
    rows.map(({ license, date }) => ({ license, date }));
