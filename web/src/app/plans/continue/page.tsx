"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

const PENDING = "transferly.pending";

export default function ContinuePage() {
  const router = useRouter();
  const [message, setMessage] = useState("Saving your plan…");

  useEffect(() => {
    const raw = sessionStorage.getItem(PENDING);
    if (!raw) {
      router.replace("/plans");
      return;
    }
    fetch("/api/plans", { method: "POST", headers: { "Content-Type": "application/json" }, body: raw })
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) throw new Error(body.message || "Could not save the plan.");
        sessionStorage.removeItem(PENDING);
        router.replace(`/plans/${body.id}`);
      })
      .catch((error: Error) => setMessage(error.message));
  }, [router]);

  return <p className="px-6 py-16 text-sm">{message}</p>;
}
