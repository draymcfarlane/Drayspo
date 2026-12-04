const FOLLOW_END_EVENTS = ["wheel", "touchstart", "keydown", "pointerdown"] as const;

type FollowEndOptions = { timeoutMs?: number };

// Re-lands at the page end while late content grows, until the visitor takes over.
export function followEnd(onGrow: () => void, { timeoutMs = 3000 }: FollowEndOptions = {}) {
  let active = true;
  let height = document.documentElement.scrollHeight;
  let timeout: number | undefined;
  const observer = new ResizeObserver(() => {
    if (!active) return;
    const nextHeight = document.documentElement.scrollHeight;
    const grew = nextHeight > height;
    height = nextHeight;
    if (grew) onGrow();
  });
  const stop = () => {
    if (!active) return;
    active = false;
    observer.disconnect();
    window.clearTimeout(timeout);
    for (const event of FOLLOW_END_EVENTS) window.removeEventListener(event, stop);
  };
  for (const event of FOLLOW_END_EVENTS) window.addEventListener(event, stop, { passive: true });
  observer.observe(document.body);
  timeout = window.setTimeout(stop, timeoutMs);
  return stop;
}
