"use client";

interface Option {
  value: string;
  label: string;
  title?: string;
}

interface Props {
  name: string;
  legend: string;
  help?: string;
  options: Option[];
  value: string | undefined;
  onChange: (value: string) => void;
  columns?: number;
}

export function SegmentedControl({ name, legend, help, options, value, onChange, columns }: Props) {
  const cols = columns ?? options.length;
  return (
    <fieldset>
      <legend className="mb-2 text-[13px] font-medium leading-snug">{legend}</legend>
      <div
        className="grid gap-px overflow-hidden rounded-[3px] border border-hairline bg-hairline"
        style={{ gridTemplateColumns: `repeat(${cols}, minmax(0, 1fr))` }}
      >
        {options.map((option) => {
          const checked = value === option.value;
          return (
            <label
              key={option.value}
              title={option.title}
              className={`flex h-9 cursor-pointer items-center justify-center px-2 text-[13px] transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-ink ${
                checked ? "bg-ink text-paper" : "bg-paper text-ink hover:bg-desk"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={option.value}
                checked={checked}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              {option.label}
            </label>
          );
        })}
      </div>
      {help && <p className="mt-1.5 text-[12px] leading-snug text-muted">{help}</p>}
    </fieldset>
  );
}
