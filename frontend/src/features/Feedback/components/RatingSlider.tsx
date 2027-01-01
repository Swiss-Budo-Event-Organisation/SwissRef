import { KeyboardEvent, PointerEvent, useId } from "react";
import { Button, Card, Form } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import type { Criterion } from "../utils/Feedback";

/** The width of the slider's handle, $rating-thumb-size in the styles. */
const THUMB = 28;

type Props = {
    criterion: Criterion;
    value: number | undefined;
    onChange: (value: number | undefined) => void;
};

/**
 * A criterion as a slider with a half step between two named positions. It
 * starts unrated, without a handle; a tap or drag anywhere on the track
 * rates it, and "Clear" removes the rating. A mark shows the best position.
 */
function RatingSlider({ criterion, value, onChange }: Props) {
    const { t } = useTranslation("feedback");
    const id = useId();
    const max = (criterion.positions.length - 1) * 2;
    const middle = Math.floor(max / 2);
    const names = criterion.positions.map((position) => t(`positions.${position}`));
    const title = t(`criteria.${criterion.name}`);
    const rated = value !== undefined;
    let text = t("notRated");
    if (rated) {
        text =
            value % 2
                ? t("between", { first: names[(value - 1) / 2], second: names[(value + 1) / 2] })
                : names[value / 2];
    }

    /** Safari moves the handle only when it is dragged, so a tap sets the value here. */
    function tap(event: PointerEvent<HTMLInputElement>) {
        const { left, width } = event.currentTarget.getBoundingClientRect();
        if (width <= THUMB) return;
        const ratio = (event.clientX - left - THUMB / 2) / (width - THUMB);
        onChange(Math.min(max, Math.max(0, Math.round(ratio * max))));
    }

    /** The value shown while unrated would otherwise not be chosen by keyboard. */
    function choose(event: KeyboardEvent<HTMLInputElement>) {
        if (!rated && (event.key === "Enter" || event.key === " ")) {
            event.preventDefault();
            onChange(middle);
        }
    }

    return (
        <Card className={rated ? "border-primary" : "bg-body-tertiary rating-unrated"}>
            <Card.Body className="py-2">
                <div className="d-flex justify-content-between align-items-center gap-2">
                    <Form.Label htmlFor={id} className="h6 mb-0">
                        {title}
                    </Form.Label>
                    {rated ? (
                        <Button variant="link" className="p-1" onClick={() => onChange(undefined)}>
                            {t("clear")}
                            <span className="visually-hidden"> {title}</span>
                        </Button>
                    ) : (
                        <span className="small text-body-secondary p-1">{t("notRated")}</span>
                    )}
                </div>
                <Form.Range
                    id={id}
                    className="rating-range"
                    min={0}
                    max={max}
                    step={1}
                    value={value ?? middle}
                    aria-valuetext={text}
                    onChange={(event) => onChange(Number(event.target.value))}
                    onPointerUp={tap}
                    onKeyDown={choose}
                />
                <div className="d-flex justify-content-between rating-stops" aria-hidden="true">
                    {Array.from({ length: max + 1 }, (_, step) => (
                        <span key={step} className="rating-stop">
                            {step === criterion.ideal * 2 ? "▲" : "·"}
                        </span>
                    ))}
                </div>
                <div className="d-flex justify-content-between gap-1 small lh-sm" aria-hidden="true">
                    {names.map((name, index) => {
                        const near = rated && Math.abs(value - index * 2) < 2;
                        const align =
                            index === 0 ? "text-start" : index === names.length - 1 ? "text-end" : "text-center";
                        return (
                            <span
                                key={name}
                                className={`flex-fill ${align} ${near ? "fw-bold text-primary-emphasis" : ""}`}
                            >
                                {name}
                            </span>
                        );
                    })}
                </div>
            </Card.Body>
        </Card>
    );
}

export default RatingSlider;
