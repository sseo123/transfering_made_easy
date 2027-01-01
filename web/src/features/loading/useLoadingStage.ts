"use client";

import { useEffect, useState } from "react";
import { nextStage, type LoadingStage } from "./loading-stage";

export function useLoadingStage(ready: boolean): LoadingStage {
  const [stage, setStage] = useState<LoadingStage>("hidden");

  useEffect(() => {
    const next = nextStage(stage, ready);
    if (!next) return;
    const timer = setTimeout(() => setStage(next.stage), next.after);
    return () => clearTimeout(timer);
  }, [stage, ready]);

  return stage;
}
