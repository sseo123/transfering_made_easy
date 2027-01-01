export function Notice({
  children,
  tone = "plain",
}: {
  children: React.ReactNode;
  tone?: "plain" | "strong";
}) {
  return (
    <p
      className={`text-sm leading-6 ${tone === "strong" ? "border border-black px-4 py-3 text-neutral-800" : "text-neutral-600"}`}
    >
      {children}
    </p>
  );
}
