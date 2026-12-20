"use client";

import { useEffect, useMemo, useRef, useState } from "react";

export type ComboOption = { id: string; label: string };

export function Combobox({
  label,
  value,
  options,
  placeholder,
  disabled,
  onChange,
}: {
  label: string;
  value: string;
  options: ComboOption[];
  placeholder: string;
  disabled?: boolean;
  onChange: (id: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const selected = options.find((option) => option.id === value);

  useEffect(() => {
    function close(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return options;
    return options.filter((option) => option.label.toLowerCase().includes(needle));
  }, [options, query]);

  return (
    <div ref={root} className="relative">
      <p className="mb-2 text-[11px] font-medium tracking-[0.14em] text-neutral-500">{label}</p>
      <button
        type="button"
        disabled={disabled}
        onClick={() => {
          setOpen((current) => !current);
          setQuery("");
        }}
        className="flex w-full items-center justify-between border border-neutral-300 bg-white px-3 py-2.5 text-left text-sm disabled:bg-neutral-50 disabled:text-neutral-400"
      >
        <span className={selected ? "text-black" : "text-neutral-400"}>{selected?.label || placeholder}</span>
        <span aria-hidden className="text-neutral-400">
          ▾
        </span>
      </button>
      {open && !disabled && (
        <div className="absolute z-20 mt-1 w-full border border-neutral-300 bg-white shadow-sm">
          <input
            autoFocus
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Type to search"
            className="w-full border-b border-neutral-200 px-3 py-2 text-sm outline-none"
          />
          <ul className="max-h-56 overflow-y-auto">
            {filtered.length === 0 && <li className="px-3 py-2 text-sm text-neutral-500">No matches</li>}
            {filtered.map((option) => (
              <li key={option.id}>
                <button
                  type="button"
                  onClick={() => {
                    onChange(option.id);
                    setOpen(false);
                  }}
                  className="flex w-full items-center justify-between px-3 py-2 text-left text-sm hover:bg-neutral-50"
                >
                  <span>{option.label}</span>
                  {option.id === value && <span aria-hidden>✓</span>}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
