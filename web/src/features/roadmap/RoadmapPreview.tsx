import { ListGroup } from "@/features/plan/ListGroup";

/** One real chain, checked by hand against this catalog. It is never built from the student's courses. */
const EXAMPLE = {
  catalog: "2026\u20132027 DVC catalog",
  url: "https://dvc.elumenapp.com/catalog/DVC2026-2027Catalog/course/",
  courses: ["MATH 192", "MATH 193", "MATH 292", "MATH 294"],
};

const catalogUrl = (code: string) => EXAMPLE.url + code.replace(" ", "").toLowerCase();

export function RoadmapPreview() {
  return (
    <ListGroup title="Coming next: your DVC roadmap">
      <li className="px-4 py-3 text-sm sm:px-5">
        <p className="text-neutral-600">
          We&apos;re working on showing the order to take your courses in. Here is an example, not advice for your plan:
        </p>
        <ol aria-label="Example course order" className="mt-3 flex max-w-lg">
          {EXAMPLE.courses.map((code, index) => (
            <li key={code} className="relative flex-1 text-center">
              {index > 0 && <span aria-hidden className="absolute right-[calc(50%+4px)] top-1 h-px w-[calc(100%-8px)] bg-neutral-400" />}
              <a
                href={catalogUrl(code)}
                target="_blank"
                rel="noreferrer"
                className="relative flex min-h-11 flex-col items-center gap-1.5 text-xs font-semibold underline underline-offset-2 sm:text-sm"
              >
                <span aria-hidden className="size-2 rounded-full bg-black" />
                {code}
              </a>
            </li>
          ))}
        </ol>
        <p className="text-xs text-neutral-600">Order from the {EXAMPLE.catalog}. Each course links to its page.</p>
      </li>
    </ListGroup>
  );
}
