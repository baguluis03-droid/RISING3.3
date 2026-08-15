// Centralized theme tokens matching design_guidelines.json
export const colors = {
  bg: "#09070F",
  bg2: "#141022",
  bg3: "#201A35",
  border: "#2B254D",
  divider: "#1F1A35",
  text: "#FFFFFF",
  textDim: "#D5CDE8",
  textMute: "#8C84A8",
  cyan: "#00E5FF",
  pink: "#E100FF",
  purple: "#7B3CFF",
  green: "#00FFA3",
  yellow: "#FFD600",
  red: "#FF0055",
  blue: "#00B8FF",
  brandTertiary: "#3D2C5A",
};

export const spacing = {
  xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48,
};

export const radius = { sm: 8, md: 16, lg: 24, pill: 999 };

export const font = {
  display: "Space Grotesk",
  body: "Outfit",
};

export const fmt = {
  money: (n: number) => {
    const v = Number(n || 0);
    if (Math.abs(v) >= 1e6) return `$${(v / 1e6).toFixed(1)}M`;
    if (Math.abs(v) >= 1e3) return `$${(v / 1e3).toFixed(1)}K`;
    return `$${v.toFixed(0)}`;
  },
  num: (n: number) => {
    const v = Number(n || 0);
    if (v >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
    if (v >= 1e6) return `${(v / 1e6).toFixed(1)}M`;
    if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
    return String(Math.floor(v));
  },
};
