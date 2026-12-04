// Timings and liquid geometry of the phone menu, kept free of the DOM so they can be tested.
import { FLOOD_COVER_MS, FLOOD_DRAIN_MS, easeInOutCubic, type Band } from "./category-pull";

// The liquid covers the screen, the content fades out before it leaves, then it drains off the bottom.
export const MENU_COVER_MS = FLOOD_COVER_MS;
export const MENU_FADE_MS = 120;
export const MENU_DRAIN_MS = FLOOD_DRAIN_MS;
// Top edge of the liquid once it covers the screen; far enough up for the edge to be drawn flat.
export const MENU_COVERED_TOP = -260;

// Top edge of the liquid while it rests below the screen, clear of its own waves.
export function menuRestTop(viewportHeight: number) {
  return viewportHeight + 60;
}

// Band whose top edge travels between two heights; droplets ride the edge only while it rises.
export function menuBand(from: number, to: number, k: number, viewportHeight: number): Band {
  const eased = easeInOutCubic(Math.min(1, Math.max(0, k)));
  return { top: from + (to - from) * eased, bottom: viewportHeight + 200, dir: 1, drops: to < from ? 1 - eased : 0, textOpacity: 0, textScale: 1 };
}

// End points of a CSS linear-gradient line at the given angle, so an SVG fill matches the CSS one.
export function gradientLine(width: number, height: number, degrees: number) {
  const a = (degrees * Math.PI) / 180;
  const dx = Math.sin(a), dy = -Math.cos(a);
  const half = (Math.abs(width * dx) + Math.abs(height * dy)) / 2;
  return { x1: width / 2 - dx * half, y1: height / 2 - dy * half, x2: width / 2 + dx * half, y2: height / 2 + dy * half };
}
