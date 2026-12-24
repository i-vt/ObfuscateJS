import type { Params } from "@/types";

export interface Preset extends Omit<Params, "seed"> {
  seed: string;
}

export const PRESETS: Record<"light" | "medium" | "heavy", Preset> = {
  light: {
    stages: ["base64", "chunks", "varsplit", "strings"],
    seed: "42",
    declarations: 50,
    caves: 10,
    stringRatio: 0.8,
    commentProbability: 0.15,
  },
  medium: {
    stages: null as unknown as Params["stages"], // all stages
    seed: "42",
    declarations: 500,
    caves: 100,
    stringRatio: 0.8,
    commentProbability: 0.15,
  },
  heavy: {
    stages: null as unknown as Params["stages"],
    seed: "42",
    declarations: 1500,
    caves: 420,
    stringRatio: 0.9,
    commentProbability: 0.25,
  },
};

const CUSTOM_KEY = "obfuscatejs:customPreset";

export function loadCustomPreset(): Preset | null {
  try {
    const raw = localStorage.getItem(CUSTOM_KEY);
    return raw ? (JSON.parse(raw) as Preset) : null;
  } catch {
    return null;
  }
}

export function saveCustomPreset(preset: Preset): void {
  try {
    localStorage.setItem(CUSTOM_KEY, JSON.stringify(preset));
  } catch {
    /* private mode: ignore */
  }
}
