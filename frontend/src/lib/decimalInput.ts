/** Read a number typed with Latin, Persian or Arabic digits. "" → null, unreadable → NaN. */
export function parseDecimal(raw: string): number | null {
  const s = raw
    .trim()
    .replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(/[٫,،]/g, ".");
  if (!s) return null;
  return /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN;
}
