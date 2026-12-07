import { useMemo, useState } from "react";
import { Search, X } from "lucide-react";

import { Input } from "@/components/ui/input";
import type { WardSummaryOut } from "@/types/api";

interface WardMultiSelectProps {
  wards: WardSummaryOut[];
  selectedIds: number[];
  onToggle: (wardId: number) => void;
  maxSelected?: number;
  accent?: "emerald" | "sky";
  placeholder?: string;
}

export function WardMultiSelect({
  wards,
  selectedIds,
  onToggle,
  maxSelected,
  accent = "emerald",
  placeholder = "Search wards by name or code...",
}: WardMultiSelectProps) {
  const [query, setQuery] = useState("");
  const showSearch = wards.length > 16;

  const filteredWards = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return wards;
    return wards.filter(
      (w) =>
        w.ward_name.toLowerCase().includes(q) ||
        (w.ward_code && w.ward_code.toLowerCase().includes(q))
    );
  }, [wards, query]);

  const selectedWards = useMemo(
    () => wards.filter((w) => selectedIds.includes(w.ward_id)),
    [wards, selectedIds]
  );

  const activeClasses =
    accent === "sky"
      ? "border-sky-600 bg-sky-600 text-white"
      : "border-emerald-600 bg-emerald-600 text-white";

  return (
    <div className="space-y-2.5">
      {showSearch && selectedWards.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-slate-500">Selected:</span>
          {selectedWards.map((w) => (
            <button
              key={`sel-${w.ward_id}`}
              type="button"
              onClick={() => onToggle(w.ward_id)}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${activeClasses}`}
              title="Click to remove"
            >
              {w.ward_name}
              <X className="h-3 w-3 opacity-85" />
            </button>
          ))}
        </div>
      )}

      {showSearch && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="relative flex-1 min-w-[210px] max-w-sm">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
            <Input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={placeholder}
              className="h-8 pl-8 pr-7 text-xs"
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery("")}
                className="absolute right-2 top-2 text-slate-400 hover:text-slate-600"
                aria-label="Clear ward search"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          <span className="text-[11px] text-slate-500">
            Showing {filteredWards.length} of {wards.length} wards &middot; {selectedIds.length}
            {maxSelected ? `/${maxSelected}` : ""} selected
          </span>
        </div>
      )}

      <div
        className={`flex flex-wrap gap-2 ${
          showSearch
            ? "max-h-44 overflow-y-auto rounded-lg border border-slate-100 bg-slate-50/60 p-2.5"
            : ""
        }`}
      >
        {filteredWards.length === 0 ? (
          <p className="text-xs text-slate-500">No wards match &ldquo;{query}&rdquo;.</p>
        ) : (
          filteredWards.map((w) => {
            const active = selectedIds.includes(w.ward_id);
            return (
              <button
                key={w.ward_id}
                type="button"
                onClick={() => onToggle(w.ward_id)}
                className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                  active
                    ? activeClasses
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                {w.ward_name}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
