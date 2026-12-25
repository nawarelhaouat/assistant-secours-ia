import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef, useState } from "react";
import { CheckIcon } from "./Icons";

interface Props<T extends string> {
  label: string;
  value: T;
  options: readonly { value: T; label: string }[];
  onChange: (value: T) => void;
  /** Wrapper class: it decides where the list opens (see styles.css). */
  className: string;
  buttonClassName: string;
  children: ReactNode;
}

/** Themed replacement for <select>: same keyboard use (arrows, Home, End, Enter, Escape). */
export function Dropdown<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
  buttonClassName,
  children,
}: Props<T>) {
  const [open, setOpen] = useState(false);
  const listId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  useEffect(() => {
    if (!open) return;
    listRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus();
    const onPointerDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function close() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function choose(next: T) {
    onChange(next);
    close();
  }

  function onListKeyDown(e: KeyboardEvent<HTMLUListElement>) {
    const items = [...e.currentTarget.children] as HTMLElement[];
    const index = items.indexOf(document.activeElement as HTMLElement);
    const targets: Record<string, number> = {
      ArrowDown: Math.min(index + 1, items.length - 1),
      ArrowUp: Math.max(index - 1, 0),
      Home: 0,
      End: items.length - 1,
    };
    if (e.key in targets) items[targets[e.key]].focus();
    else if (e.key === "Enter" || e.key === " ") choose(options[index].value);
    else if (e.key === "Escape") close();
    else {
      if (e.key === "Tab") setOpen(false);
      return;
    }
    e.preventDefault();
  }

  return (
    <div className={`dropdown ${className}`} ref={rootRef}>
      <button
        ref={buttonRef}
        type="button"
        className={buttonClassName}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={`${label} : ${options.find((o) => o.value === value)?.label}`}
        onClick={() => setOpen(!open)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setOpen(true);
          }
        }}
      >
        {children}
      </button>
      {open && (
        <ul id={listId} ref={listRef} className="dropdown-list" role="listbox" aria-label={label} onKeyDown={onListKeyDown}>
          {options.map((o) => (
            <li key={o.value} role="option" tabIndex={-1} aria-selected={o.value === value} onClick={() => choose(o.value)}>
              {o.label}
              {o.value === value && <CheckIcon size={17} />}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
