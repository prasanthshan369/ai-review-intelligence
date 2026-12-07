import { describe, expect, it } from 'vitest'
import { buildCategoryGroups, slugifyAttributeId } from '@/features/brands/attributeTree'
import type { BrandAttributeItem } from '@/shared/api/types'

describe('slugifyAttributeId', () => {
  it('generates lowercase snake_case attribute_id slugs', () => {
    expect(slugifyAttributeId('  Valet Parking & VIP! ')).toBe('valet_parking_vip')
    expect(slugifyAttributeId('Wi-Fi Speed 5G')).toBe('wi_fi_speed_5g')
  })
})

describe('buildCategoryGroups', () => {
  it('groups by category, indents children under parent_id, and keeps orphans at depth 0', () => {
    const items: BrandAttributeItem[] = [
      {
        attribute_id: 'ambience',
        name: 'Ambience',
        category: 'Restaurant / Hotel',
        parent_id: null,
        is_custom: false,
      },
      {
        attribute_id: 'food_quality',
        name: 'Food Quality',
        category: 'Restaurant / Hotel',
        parent_id: null,
        is_custom: false,
      },
      {
        attribute_id: 'valet_parking',
        name: 'Valet Parking',
        category: 'Restaurant / Hotel',
        parent_id: 'ambience',
        is_custom: true,
      },
      {
        attribute_id: 'orphan_attr',
        name: 'Orphan Attr',
        category: 'Coffee Shop',
        parent_id: 'missing_parent',
        is_custom: true,
      },
    ]

    const groups = buildCategoryGroups(items)
    expect(groups.map((g) => g.category)).toEqual(['Restaurant / Hotel', 'Coffee Shop'])
    expect(
      groups[0].nodes.map((n) => ({
        id: n.item.attribute_id,
        depth: n.depth,
        isCustom: n.item.is_custom,
      })),
    ).toEqual([
      { id: 'ambience', depth: 0, isCustom: false },
      { id: 'valet_parking', depth: 1, isCustom: true },
      { id: 'food_quality', depth: 0, isCustom: false },
    ])
    expect(groups[1].nodes.map((n) => ({ id: n.item.attribute_id, depth: n.depth }))).toEqual([
      { id: 'orphan_attr', depth: 0 },
    ])
  })
})
