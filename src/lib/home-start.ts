/** A shared thought link carries its own destination and scroll position. */
const DEEP_LINK = /^#thoughts\//;

/**
 * A page load never resumes a previous scroll position: the browser's own scroll
 * restore is turned off and the viewport is parked at the top. The hash is left
 * alone because it names the category, section or thought the page should open.
 */
export function resetToHome() {
  if (typeof window === "undefined" || typeof document === "undefined") return;
  try {
    window.history.scrollRestoration = "manual";
  } catch {
    // Older engines without the property: the explicit scroll below still applies.
  }
  if (DEEP_LINK.test(window.location.hash)) return;
  window.scrollTo(0, 0);
}
