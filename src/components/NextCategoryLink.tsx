import { ArrowDown } from "lucide-react";
import type { Category } from "@/config/schema";
import { neighbour } from "@/lib/category-pull";

// Link at the end of a category view that opens the next one; nothing on the last category.
export function NextCategoryLink({ categories, currentId }: { categories: readonly Category[]; currentId: string | null }) {
  const next = neighbour(categories, currentId, 1);
  if (!next) return null;
  return (
    <p className="next-category">
      <a className="next-category-link" href={`#${next.id}`}>
        Next: {next.label}
        <ArrowDown size={16} aria-hidden="true" />
      </a>
    </p>
  );
}
