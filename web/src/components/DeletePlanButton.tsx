"use client";

import { useRouter } from "next/navigation";

export function DeletePlanButton({ id }: { id: string }) {
  const router = useRouter();
  return (
    <button
      type="button"
      className="text-xs text-neutral-500 underline"
      onClick={async () => {
        await fetch(`/api/plans/${id}`, { method: "DELETE" });
        router.refresh();
      }}
    >
      Delete
    </button>
  );
}
