import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatTemperature(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(1)}°C`;
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(1)}%`;
}

export function heatCategoryBadgeClasses(category: string | null | undefined): string {
  switch (category) {
    case "Cool":
      return "bg-emerald-50 text-emerald-700 border-emerald-200";
    case "Moderately Warm":
      return "bg-amber-50 text-amber-700 border-amber-200";
    case "Hot":
      return "bg-orange-50 text-orange-700 border-orange-200";
    case "Extremely Hot":
      return "bg-red-50 text-red-700 border-red-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}
