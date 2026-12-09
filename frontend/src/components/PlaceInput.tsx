import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState } from "react";
import { api } from "../api/client";
import type { Place } from "../api/schema";

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

interface Props {
  label: string;
  value: Place | null;
  onChange: (p: Place | null) => void;
  placeholder?: string;
  error?: string;
}

/** Accessible combobox with debounced place search. */
export function PlaceInput({ label, value, onChange, placeholder, error }: Props) {
  const id = useId();
  const [text, setText] = useState(value?.label ?? "");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const query = useDebounced(text.trim(), 250);

  // Keep the text in sync when the value is set from outside (e.g. an example trip).
  const [prevValue, setPrevValue] = useState(value);
  if (value !== prevValue) {
    setPrevValue(value);
    if (value) setText(value.label);
  }

  const enabled = open && query.length >= 2 && query !== value?.label;
  const { data = [], isFetching, isError } = useQuery({
    queryKey: ["suggest", query],
    queryFn: ({ signal }) => api.suggest(query, signal),
    enabled,
    staleTime: 5 * 60_000,
  });

  const choose = (p: Place) => {
    onChange(p);
    setText(p.label);
    setOpen(false);
  };

  const showList = enabled && (data.length > 0 || (!isFetching && query.length >= 2));

  return (
    <div className="relative">
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-invalid={!!error}
        aria-activedescendant={showList && data[active] ? `${id}-opt-${active}` : undefined}
        className="field"
        autoComplete="off"
        placeholder={placeholder}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (!showList) return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, data.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && data[active]) {
            e.preventDefault();
            choose(data[active]);
          } else if (e.key === "Escape") setOpen(false);
        }}
      />
      {error && <p className="field-error">{error}</p>}
      {showList && (
        <ul id={`${id}-list`} role="listbox" className="suggestions">
          {data.map((p, i) => (
            <li
              key={`${p.label}-${p.lat}`}
              id={`${id}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseDown={(e) => e.preventDefault()}
              onMouseEnter={() => setActive(i)}
              onClick={() => choose(p)}
            >
              {p.label}
            </li>
          ))}
          {data.length === 0 && (
            <li className="muted" aria-disabled>
              {isError ? "Place search is unavailable" : "No places found"}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
