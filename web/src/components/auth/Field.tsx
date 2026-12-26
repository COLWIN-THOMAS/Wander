'use client';

import { Eye, EyeOff } from 'lucide-react';
import { useId, useState } from 'react';

interface FieldProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'id'> {
  label: string;
  hint?: string;
  error?: string | null;
}

export function Field({ label, hint, error, type = 'text', className = '', ...rest }: FieldProps) {
  const id = useId();
  const [reveal, setReveal] = useState(false);
  const isPassword = type === 'password';
  const describedBy = error ? `${id}-err` : hint ? `${id}-hint` : undefined;
  return (
    <div className={className}>
      <div
        className={`group relative rounded-2xl bg-surface ring-1 ring-inset transition-[box-shadow] duration-300 focus-within:ring-2 ${
          error ? 'ring-danger/60 focus-within:ring-danger' : 'ring-line focus-within:ring-accent'
        }`}
      >
        <input
          id={id}
          type={isPassword && reveal ? 'text' : type}
          placeholder=" "
          aria-invalid={!!error}
          aria-describedby={describedBy}
          className="peer h-16 w-full rounded-2xl bg-transparent px-5 pb-2 pt-6 text-[16px] text-ink outline-none placeholder:text-transparent"
          {...rest}
        />
        <label
          htmlFor={id}
          className="pointer-events-none absolute left-5 top-1/2 -translate-y-1/2 text-[16px] text-ink-3 transition-all duration-300 ease-out-expo peer-focus:top-[18px] peer-focus:text-xs peer-focus:text-ink-2 peer-[:not(:placeholder-shown)]:top-[18px] peer-[:not(:placeholder-shown)]:text-xs"
        >
          {label}
        </label>
        {isPassword && (
          <button
            type="button"
            onClick={() => setReveal((v) => !v)}
            aria-label={reveal ? 'Hide password' : 'Show password'}
            className="absolute right-3 top-1/2 grid size-10 -translate-y-1/2 place-items-center rounded-full text-ink-3 transition-colors hover:bg-ink/5 hover:text-ink"
          >
            {reveal ? <EyeOff className="size-[18px]" /> : <Eye className="size-[18px]" />}
          </button>
        )}
      </div>
      {error ? (
        <p id={`${id}-err`} className="mt-2 px-1 text-sm text-danger">{error}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-2 px-1 text-sm text-ink-3">{hint}</p>
      ) : null}
    </div>
  );
}
