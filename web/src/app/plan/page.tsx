import { Suspense } from "react";
import { PlanScreen } from "@/features/plan/PlanScreen";

export default function PlanPage() {
  return (
    // Nothing shows for the first moment. PlanScreen draws the loading screen if the wait goes on.
    <Suspense>
      <PlanScreen />
    </Suspense>
  );
}
