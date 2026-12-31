import { FormEvent, useId, useRef, useState } from "react";
import { Button, Form, Modal } from "react-bootstrap";
import { useTranslation } from "react-i18next";
import { toast } from "react-toastify";
import ErrorSummary from "../../../components/ErrorSummary";
import FormField from "../../../components/FormField";
import ModalHeader from "../../../components/ModalHeader";
import SubmitButton from "../../../components/SubmitButton";
import { useConfirm } from "../../../hooks/useConfirm";
import { useFocusOnError } from "../../../hooks/useFocusOnError";
import { FieldErrors, fieldErrors } from "../../../lib/errors";
import { useDeleteCategoryMutation, useSaveCategoryMutation } from "../hooks/useShopQueries";
import { Category, localized, withDescendants } from "../utils/Shop";
import CategorySelect from "./CategorySelect";

type CategoryModalProps = {
    /** The category to change; none for a new one. */
    category?: Category;
    categories: Category[];
    onClose: () => void;
};

/** A dialog that adds, changes or deletes a category. */
function CategoryModal({ category, categories, onClose }: CategoryModalProps) {
    const { t } = useTranslation(["shop", "common"]);
    const titleId = useId();
    const save = useSaveCategoryMutation();
    const remove = useDeleteCategoryMutation();
    const { confirm, dialog } = useConfirm();
    const [errors, setErrors] = useState<FieldErrors>({});
    const formRef = useRef<HTMLFormElement>(null);
    useFocusOnError(formRef, errors, Object.keys(errors).length > 0);
    // A category cannot move below itself.
    const own = category && withDescendants(categories, category.id);
    const parents = categories.filter((entry) => !own?.has(entry.id));
    const busy = save.isPending || remove.isPending;

    async function handleSubmit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const text = (name: string) => String(form.get(name) ?? "").trim();
        setErrors({});
        try {
            await save.mutateAsync({
                id: category?.id,
                data: {
                    name: text("name"),
                    name_de: text("name_de"),
                    name_fr: text("name_fr"),
                    parent: Number(text("parent")) || null,
                },
            });
            toast.success(t("categoryForm.saved"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    async function handleDelete() {
        if (!category) return;
        const sure = await confirm({
            title: t("categoryForm.deleteTitle", { name: localized(category, "name") }),
            body: t("categoryForm.deleteBody"),
            confirmLabel: t("common:actions.delete"),
        });
        if (!sure) return;
        setErrors({});
        try {
            await remove.mutateAsync(category.id);
            toast.success(t("categoryForm.deleted"));
            onClose();
        } catch (error) {
            setErrors(fieldErrors(error));
        }
    }

    const names = [
        { field: "name", label: t("form.name"), required: true },
        { field: "name_de", label: t("form.inGerman", { field: t("form.name") }), required: false },
        { field: "name_fr", label: t("form.inFrench", { field: t("form.name") }), required: false },
    ] as const;

    return (
        <>
            <Modal show onHide={onClose} aria-labelledby={titleId}>
                <Form ref={formRef} onSubmit={handleSubmit} noValidate>
                    <ModalHeader closeButton>
                        <Modal.Title id={titleId}>
                            {category ? t("categoryForm.edit") : t("categoryForm.new")}
                        </Modal.Title>
                    </ModalHeader>
                    <Modal.Body>
                        <ErrorSummary messages={errors.general} />
                        {names.map(({ field, label, required }) => (
                            <FormField
                                key={field}
                                id={`category-${field}`}
                                label={label}
                                errors={errors[field]}
                                required={required}
                            >
                                <Form.Control
                                    name={field}
                                    maxLength={50}
                                    defaultValue={category?.[field] ?? ""}
                                    isInvalid={Boolean(errors[field])}
                                    disabled={busy}
                                />
                            </FormField>
                        ))}
                        <FormField id="category-parent" label={t("categoryForm.parent")} errors={errors.parent}>
                            <CategorySelect
                                name="parent"
                                categories={parents}
                                none={t("categoryForm.none")}
                                defaultValue={category?.parent ?? ""}
                                isInvalid={Boolean(errors.parent)}
                                disabled={busy}
                            />
                        </FormField>
                        {category && (
                            <Button variant="outline-danger" size="sm" onClick={handleDelete} disabled={busy}>
                                {t("categoryForm.delete")}
                            </Button>
                        )}
                    </Modal.Body>
                    <Modal.Footer>
                        <Button variant="secondary" onClick={onClose} disabled={busy}>
                            {t("common:actions.cancel")}
                        </Button>
                        <SubmitButton busy={save.isPending} busyLabel={t("common:saving")}>
                            {t("common:actions.save")}
                        </SubmitButton>
                    </Modal.Footer>
                </Form>
            </Modal>
            {dialog}
        </>
    );
}

export default CategoryModal;
