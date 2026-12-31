import { ComponentProps } from "react";
import { Form } from "react-bootstrap";
import { Category } from "../utils/Shop";
import CategoryOptions from "./CategoryOptions";

type CategorySelectProps = ComponentProps<typeof Form.Select> & {
    categories: Category[];
    /** The text of the option that stands for no category. */
    none: string;
};

function CategorySelect({ categories, none, ...props }: CategorySelectProps) {
    return (
        <Form.Select {...props}>
            <option value="">{none}</option>
            <CategoryOptions categories={categories} />
        </Form.Select>
    );
}

export default CategorySelect;
