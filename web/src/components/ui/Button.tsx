import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "secondary" | "dashed" | "ghost";

const STYLES: Record<Variant, string> = {
  primary: "bg-black px-4 py-3 text-sm text-white disabled:bg-neutral-300",
  secondary: "border border-neutral-300 px-3 py-1.5 text-sm",
  dashed: "w-full border border-dashed border-neutral-300 px-3 py-2.5 text-sm",
  ghost: "text-sm text-neutral-500 underline",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return <button type="button" className={`${STYLES[variant]} ${className}`.trim()} {...props} />;
}
