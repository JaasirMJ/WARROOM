"""Lightweight accessibility audit run in the page (no external packages).

Checks: every button/link has an accessible name; every form control has a label; images have alt;
exactly one h1; a main landmark; no positive tabindex; no interactive content inside role=img.
It is not a full WCAG audit (use axe or Lighthouse for that); colour contrast is unit-tested in
frontend/src/lib/contrast.test.ts.
"""

AUDIT_JS = r"""
() => {
  const problems = [];
  const name = (el) => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') ||
                        el.getAttribute('title') || el.textContent || '').trim();
  document.querySelectorAll('button, a[href], [role=button]').forEach((el) => {
    if (!name(el) && !el.querySelector('img[alt]')) problems.push('unnamed ' + el.tagName.toLowerCase() + ': ' + el.outerHTML.slice(0, 60));
  });
  document.querySelectorAll('input:not([type=hidden]):not(.visually-hidden), select, textarea').forEach((el) => {
    const labelled = el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.closest('label') ||
                     (el.id && document.querySelector('label[for="' + el.id + '"]'));
    if (!labelled) problems.push('unlabelled ' + el.tagName.toLowerCase() + ': ' + el.outerHTML.slice(0, 70));
  });
  document.querySelectorAll('img').forEach((el) => { if (!el.hasAttribute('alt')) problems.push('img without alt'); });
  const h1 = document.querySelectorAll('h1').length;
  if (h1 !== 1) problems.push('expected one h1, found ' + h1);
  if (!document.querySelector('main')) problems.push('no main landmark');
  document.querySelectorAll('[tabindex]').forEach((el) => { if (+el.getAttribute('tabindex') > 0) problems.push('positive tabindex'); });
  document.querySelectorAll('[role=img]').forEach((el) => {
    if (el.querySelector('button, a, input, select, textarea')) problems.push('interactive content inside role=img');
  });
  return problems;
}
"""


def audit(page) -> list[str]:
    return page.evaluate(AUDIT_JS)
