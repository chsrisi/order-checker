/** Item editing (IMPLEMENTATION_PLAN T22.6; LABEL_PRINTING_DELTA D20): the eight label fields. */
export const EDITABLE_FIELDS = [
  'desc_label',
  'item_name',
  'uom',
  'category',
  'qty_per_pack',
  'qty_per_box',
  'whole_uom',
  'whole_deno',
] as const
export type EditableField = (typeof EDITABLE_FIELDS)[number]

type Values = Partial<Record<EditableField, string | number | null | undefined>>

function normal(value: string | number | null | undefined): string | number | null {
  if (value === undefined || value === null) return null
  if (typeof value === 'string') {
    const trimmed = value.split(/\s+/).filter(Boolean).join(' ')
    return trimmed === '' ? null : trimmed
  }
  return value
}

/** The fields whose value differs from the item's, ready for `PATCH /admin/items/{sku}` (only
 *  these become owned by the console). */
export function changedFields(item: Values, form: Values): Partial<Record<EditableField, string | number | null>> {
  const out: Partial<Record<EditableField, string | number | null>> = {}
  for (const f of EDITABLE_FIELDS) {
    const next = normal(form[f])
    if (next !== normal(item[f])) out[f] = next
  }
  return out
}
