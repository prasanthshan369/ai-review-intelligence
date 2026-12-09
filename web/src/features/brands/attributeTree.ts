import type { BrandAttributeItem } from '@/shared/api/types'

export interface AttributeTreeNode {
  item: BrandAttributeItem
  depth: number
}

export interface CategoryAttributeGroup {
  category: string
  nodes: AttributeTreeNode[]
}

/** Generate an editable snake_case attribute_id slug from a human-readable attribute name. */
export function slugifyAttributeId(name: string): string {
  return name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
}

/** Normalize category spacing and casing so parent lookups align with backend matching. */
export function normalizeCategoryKey(category: string): string {
  return category
    .trim()
    .split(/\s+/)
    .join(' ')
    .toLowerCase()
    .replace(/\s*\/\s*/g, ' / ')
}

export function extractCategories(items: readonly BrandAttributeItem[]): string[] {
  const categories: string[] = []
  const seen = new Set<string>()
  for (const item of items) {
    if (!seen.has(item.category)) {
      seen.add(item.category)
      categories.push(item.category)
    }
  }
  return categories
}

/**
 * The brand's own category, inferred from its custom attributes. Returns null when the brand
 * has no custom attributes or spans several categories, so the user must pick one.
 */
export function inferBrandCategory(items: readonly BrandAttributeItem[]): string | null {
  const customCategories = extractCategories(items.filter((item) => item.is_custom))
  return customCategories.length === 1 ? customCategories[0] : null
}

function orderCategoryNodes(items: readonly BrandAttributeItem[]): AttributeTreeNode[] {
  const byId = new Set(items.map((item) => item.attribute_id))
  const childrenByParent = new Map<string, BrandAttributeItem[]>()
  const roots: BrandAttributeItem[] = []

  for (const item of items) {
    if (item.parent_id && byId.has(item.parent_id)) {
      const siblings = childrenByParent.get(item.parent_id) ?? []
      siblings.push(item)
      childrenByParent.set(item.parent_id, siblings)
    } else {
      roots.push(item)
    }
  }

  const ordered: AttributeTreeNode[] = []
  const visited = new Set<string>()

  function visit(item: BrandAttributeItem, depth: number) {
    if (visited.has(item.attribute_id)) {
      return
    }
    visited.add(item.attribute_id)
    ordered.push({ item, depth })
    for (const child of childrenByParent.get(item.attribute_id) ?? []) {
      visit(child, depth + 1)
    }
  }

  for (const root of roots) {
    visit(root, 0)
  }
  for (const item of items) {
    if (!visited.has(item.attribute_id)) {
      visit(item, 0)
    }
  }
  return ordered
}

export function buildCategoryGroups(
  items: readonly BrandAttributeItem[],
): CategoryAttributeGroup[] {
  const byCategory = new Map<string, BrandAttributeItem[]>()
  for (const item of items) {
    const group = byCategory.get(item.category) ?? []
    group.push(item)
    byCategory.set(item.category, group)
  }

  const groups: CategoryAttributeGroup[] = []
  for (const [category, groupItems] of byCategory.entries()) {
    groups.push({
      category,
      nodes: orderCategoryNodes(groupItems),
    })
  }
  return groups
}
