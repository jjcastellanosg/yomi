import { useEffect, useRef, useState } from "react";

// useState that mirrors to localStorage, so values survive a page refresh.
// Every read/write is guarded (private windows, blocked storage, etc.).
export function usePersistentState(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw !== null ? JSON.parse(raw) : initial;
    } catch {
      return initial;
    }
  });

  // Avoid writing on the very first render (nothing changed yet).
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* storage unavailable — stay in-memory */
    }
  }, [key, value]);

  return [value, setValue];
}
