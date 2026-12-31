import { Suspense } from "react";
import { PlanScreen } from "@/features/plan/PlanScreen";

export default function PlanPage() {
  return (
    <Suspense fallback={<p className="px-6 py-16 text-sm text-neutral-600">Loading your plan…</p>}>
      <PlanScreen />
    </Suspense>
  );
}
