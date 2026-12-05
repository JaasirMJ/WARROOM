/** Browser text-to-speech (Web Speech API). Everything degrades to on-screen text where it is missing. */

export function canSpeak(): boolean {
  return (
    typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined"
  );
}

/** Prefer an English voice; the browser picks a default if none is installed. */
function pickVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices();
  return (
    voices.find((v) => v.lang.startsWith("en") && /Google|Natural|Microsoft/i.test(v.name)) ??
    voices.find((v) => v.lang.startsWith("en")) ??
    null
  );
}

/** Speak `text`. With `interrupt`, anything still being said is dropped first (new stage, new command). */
export function speak(text: string, opts: { interrupt?: boolean; rate?: number } = {}): void {
  if (!canSpeak()) return;
  if (opts.interrupt) window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = pickVoice();
  if (v) u.voice = v;
  u.rate = opts.rate ?? 1.05;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking(): void {
  if (canSpeak()) window.speechSynthesis.cancel();
}
