/**
 * Autopilot driver (D-44): operates the real app the way a person would. It moves a visible cursor to a
 * control, types into real inputs, attaches the real file and presses the real buttons, then waits for what
 * the app actually shows (spinners, markers, results). No React internals are touched: only the DOM.
 */

export class AutopilotStopped extends Error {
  constructor() {
    super("Autopilot stopped");
  }
}

export interface PilotControl {
  paused: boolean;
  stopped: boolean;
  /** 1 = normal, 2 = fast */
  speed: number;
}

const norm = (s: string | null | undefined) => (s ?? "").replace(/\s+/g, " ").trim();

export function isVisible(el: Element): boolean {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0;
}

/** First visible element matching `selector` whose text is `text` (or ends with it, to skip icons) / matches the regex. */
export function byText(selector: string, text: string | RegExp, root: ParentNode = document): HTMLElement | null {
  for (const el of Array.from(root.querySelectorAll<HTMLElement>(selector))) {
    const t = norm(el.textContent);
    const ok = typeof text === "string" ? t === text || t.endsWith(` ${text}`) : text.test(t);
    if (ok && isVisible(el)) return el;
  }
  return null;
}

/** A form control by aria-label, or by the text of the <label> that wraps it. */
export function byLabel(label: string, root: ParentNode = document): HTMLElement | null {
  const aria = root.querySelector<HTMLElement>(`[aria-label="${label.replace(/"/g, '\\"')}"]`);
  if (aria && isVisible(aria)) return aria;
  for (const l of Array.from(root.querySelectorAll<HTMLLabelElement>("label"))) {
    const span = l.querySelector("span");
    if (norm(span?.textContent ?? l.textContent) === label) {
      const c = l.querySelector<HTMLElement>("input, select, textarea");
      if (c && isVisible(c)) return c;
    }
  }
  return null;
}

/** Set a controlled input's value the way typing does, so React's onChange fires. */
export function setNativeValue(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string): void {
  const proto =
    el instanceof HTMLTextAreaElement
      ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement
        ? HTMLSelectElement.prototype
        : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")?.set?.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}

export class Pilot {
  constructor(
    private ctl: PilotControl,
    private cursor: () => HTMLElement | null,
  ) {}

  /** Sleep that honours Pause and Stop. */
  async sleep(ms: number): Promise<void> {
    let left = ms / this.ctl.speed;
    while (left > 0 || this.ctl.paused) {
      if (this.ctl.stopped) throw new AutopilotStopped();
      await new Promise((r) => setTimeout(r, 100));
      if (!this.ctl.paused) left -= 100;
    }
    if (this.ctl.stopped) throw new AutopilotStopped();
  }

  /** Poll until `fn` returns something truthy; the timeout is real time (the backend sets the pace). */
  async waitFor<T>(fn: () => T | null | undefined | false, what: string, timeoutMs = 30000): Promise<T> {
    const end = Date.now() + timeoutMs;
    for (;;) {
      if (this.ctl.stopped) throw new AutopilotStopped();
      const v = fn();
      if (v) return v;
      if (Date.now() > end && !this.ctl.paused) throw new Error(`Timed out waiting for ${what}`);
      await new Promise((r) => setTimeout(r, 150));
    }
  }

  async moveTo(el: HTMLElement): Promise<void> {
    el.scrollIntoView({ block: "center", behavior: "smooth" });
    // wait for the smooth scroll to settle, so the cursor lands where the control really is
    let prev = Number.NaN;
    for (let i = 0; i < 40; i++) {
      await this.sleep(60);
      const top = el.getBoundingClientRect().top;
      if (Math.abs(top - prev) < 0.5) break;
      prev = top;
    }
    const c = this.cursor();
    const r = el.getBoundingClientRect();
    if (c) {
      c.style.left = `${r.left + Math.min(r.width / 2, 40)}px`;
      c.style.top = `${r.top + r.height / 2}px`;
    }
    el.classList.add("ap-target");
    await this.sleep(500);
  }

  async click(el: HTMLElement): Promise<void> {
    await this.moveTo(el);
    this.cursor()?.classList.add("ap-press");
    await this.sleep(150);
    el.click();
    this.cursor()?.classList.remove("ap-press");
    el.classList.remove("ap-target");
    await this.sleep(300);
  }

  async clickWhenReady(find: () => HTMLElement | null, what: string, timeoutMs = 30000): Promise<void> {
    const el = await this.waitFor(
      () => {
        const e = find();
        return e && !(e as HTMLButtonElement).disabled ? e : null;
      },
      what,
      timeoutMs,
    );
    await this.click(el);
  }

  async type(el: HTMLInputElement | HTMLTextAreaElement, text: string, perCharMs = 45): Promise<void> {
    await this.moveTo(el);
    el.focus();
    setNativeValue(el, "");
    let v = "";
    for (const ch of text) {
      v += ch;
      setNativeValue(el, v);
      await this.sleep(perCharMs);
    }
    el.classList.remove("ap-target");
  }

  async setValue(el: HTMLInputElement | HTMLSelectElement, value: string): Promise<void> {
    await this.moveTo(el);
    setNativeValue(el, value);
    el.classList.remove("ap-target");
    await this.sleep(300);
  }

  /** Attach a file to a real <input type=file>, exactly as choosing it in the file dialog would. */
  async attachFile(input: HTMLInputElement, file: File, visibleTarget?: HTMLElement): Promise<void> {
    if (visibleTarget) await this.moveTo(visibleTarget);
    const dt = new DataTransfer();
    dt.items.add(file);
    input.files = dt.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
    visibleTarget?.classList.remove("ap-target");
  }
}
