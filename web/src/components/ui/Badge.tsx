export function Badge({
  children,
  tone = "solid",
}: {
  children: React.ReactNode;
  tone?: "solid" | "outline";
}) {
  const style =
    tone === "solid"
      ? "bg-black px-1.5 py-0.5 text-[11px] text-white"
      : "border border-neutral-300 px-1.5 text-[11px]";
  return <span className={style}>{children}</span>;
}
