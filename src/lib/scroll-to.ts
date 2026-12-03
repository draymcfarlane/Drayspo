// Scrolls to an element or offset through the smooth-scroll controller when one is active.
export function scrollToTarget(target: HTMLElement | number, smooth: boolean) {
  if (document.documentElement.classList.contains("lenis")) {
    // Two scroll engines must never compete, so the controller owns the movement.
    window.dispatchEvent(new CustomEvent("app:scroll-to-section", { detail: { target, immediate: !smooth } }));
    return;
  }
  const behavior = smooth ? "smooth" : "auto";
  if (typeof target === "number") window.scrollTo({ top: target, behavior });
  else target.scrollIntoView({ behavior, block: "start" });
}
