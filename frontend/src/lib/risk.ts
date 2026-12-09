import type { RiskLevel } from "../api/schema";

/** One risk palette shared by route lines, checkpoints, bars, legend and heatmap. */
export const LEVELS: readonly RiskLevel[] = ["LOW", "MODERATE", "HIGH", "SEVERE", "NO_TRAVEL"];

export const RISK_COLOR: Record<RiskLevel, string> = {
  LOW: "#2f9e5b",
  MODERATE: "#d9a400",
  HIGH: "#ef7d1a",
  SEVERE: "#d7263d",
  NO_TRAVEL: "#5b1a6e",
};
export const NO_DATA_COLOR = "#9aa5ad";

export const RISK_LABEL: Record<RiskLevel, string> = {
  LOW: "Low",
  MODERATE: "Moderate",
  HIGH: "High",
  SEVERE: "Severe",
  NO_TRAVEL: "No Travel",
};

export const levelColor = (l: RiskLevel | null): string => (l ? RISK_COLOR[l] : NO_DATA_COLOR);
export const levelLabel = (l: RiskLevel | null): string => (l ? RISK_LABEL[l] : "No data");

/** Thresholds from the brief, shown in the legend (the backend owns the logic). */
export const RULE_ROWS = [
  { name: "Wind (mph)", bands: ["<25", "25–34", "35–44", "45–54", "≥55"] },
  { name: "Rain (in/hr)", bands: ["<0.10", "0.10–0.25", "0.25–0.50", "0.50–1.00", ">1.00"] },
  { name: "Snow (in/hr)", bands: ["<0.5", "0.5–1.0", "1.0–2.0", "2.0–3.0", ">3.0"] },
] as const;

export const LOAD_RULES = [
  "≥55 mph → No Travel for any load",
  "45–54 mph and >30,000 lb → No Travel",
  "35–44 mph and >40,000 lb → Severe",
] as const;
