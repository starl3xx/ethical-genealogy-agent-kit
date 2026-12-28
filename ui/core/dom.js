// Small helpers that every module shares. No dependencies, no network requests.

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
/** Make text safe inside HTML and inside a quoted attribute. */
export const esc = text => String(text ?? '').replace(/[&<>"']/g, c => ENTITIES[c]);

/** True when the reader asked the system for less motion. */
export const calm = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Only `confirmed` counts as proved. A missing or unknown status is never shown as proof. */
export const isConfirmed = trait => trait?.status === 'confirmed';

/** True when the link to the child is only a lead. A missing or unknown grade counts as a lead too. */
export const isLead = person => !['record', 'reported', 'family'].includes(person?.evidence);

/** Read JSON that sits beside the page. */
export async function load(url) {
  const answer = await fetch(url);
  if (!answer.ok) throw new Error(`${url}: HTTP ${answer.status}`);
  return answer.json();
}
