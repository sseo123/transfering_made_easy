import { Suspense } from "react";
import { SearchScreen } from "@/features/search/SearchScreen";

export default function HomePage() {
  return (
    <Suspense fallback={<p className="px-6 py-16 text-sm text-neutral-600">Loading search…</p>}>
      <SearchScreen />
    </Suspense>
  );
}
