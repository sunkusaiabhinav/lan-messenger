export const THEME_OPTIONS = [
  ["sky", "Sky"],
  ["midnight", "Midnight"],
  ["lavender", "Lavender"],
  ["forest", "Forest"],
  ["sunset", "Sunset"],
];

export const THEME_BACKGROUNDS = {
  sky: "#f3f7fd",
  midnight: "#101827",
  lavender: "#f4f0fb",
  forest: "#eff6f0",
  sunset: "#fff2eb",
};

export const DEFAULT_APPEARANCE = {
  theme: "sky",
  background: "#f3f7fd",
  fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif",
  fontSize: 14,
};

export function getAppearanceStorageKey(userId, conversationId) {
  return `lan-messenger-appearance:${userId}:${conversationId}`;
}
