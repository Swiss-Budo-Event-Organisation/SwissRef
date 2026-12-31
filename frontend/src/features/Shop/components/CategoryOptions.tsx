import { Category, categoryTree, localized } from "../utils/Shop";

/** The options of a category select: the tree, each level indented. */
function CategoryOptions({ categories }: { categories: Category[] }) {
    return categoryTree(categories).map(({ category, depth }) => (
        <option key={category.id} value={category.id}>
            {"\u00a0\u00a0\u00a0".repeat(depth) + localized(category, "name")}
        </option>
    ));
}

export default CategoryOptions;
