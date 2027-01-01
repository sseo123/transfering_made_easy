const STYLES = {
  solid: "bg-black px-1.5 py-0.5 text-white",
  outline: "border border-neutral-300 px-1.5",
  soft: "bg-neutral-100 px-1.5 py-0.5 text-neutral-800 print:border print:border-neutral-300",
};

export function Badge({
  children,
  tone = "solid",
}: {
  children: React.ReactNode;
  tone?: "solid" | "outline" | "soft";
}) {
  return <span className={`text-[11px] ${STYLES[tone]}`}>{children}</span>;
}
