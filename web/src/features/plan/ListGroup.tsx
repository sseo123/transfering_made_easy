/** One headed box of rows. Every part of the plan page is built from it. */
export function ListGroup({
  id, title, aside, intro, children,
}: {
  id?: string;
  title: string;
  aside?: string;
  intro?: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className="mt-6 scroll-mt-32 border border-neutral-200 print:mt-4">
      <header className="flex items-baseline justify-between gap-4 border-b border-neutral-200 bg-neutral-50 px-4 py-2.5 sm:px-5 print:break-after-avoid">
        <h2 className="text-xs font-medium uppercase tracking-[0.12em] text-neutral-700">{title}</h2>
        {aside && <p className="shrink-0 text-xs text-neutral-600">{aside}</p>}
      </header>
      {intro && <p className="border-b border-neutral-200 px-4 py-2.5 text-sm text-neutral-600 sm:px-5">{intro}</p>}
      <ul className="divide-y divide-neutral-200">{children}</ul>
    </section>
  );
}
